"""One key scan and one save barrier per batch. No whole-row overwrites."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from sheet_bridge.adapters.excel_web.timing import timed
from sheet_bridge.errors import BridgeError
from sheet_bridge.key_index import locate_keys

if TYPE_CHECKING:
    from sheet_bridge.service import SheetBridge


def _prepare(service, profile, updates):
    keys = set(profile.key_columns)
    plans = {}
    for item in updates:
        if (
            not isinstance(item, dict)
            or item.keys() != {"match", "values", "expected"}
            or not all(isinstance(v, dict) and v for v in item.values())
        ):
            raise BridgeError("INVALID_BATCH", "Each update needs match, values and expected")
        match = service._validate_values(profile, item["match"])
        changes = service._validate_values(profile, item["values"])
        expected = service._validate_values(profile, item["expected"])
        if (
            match.keys() != keys
            or not all(v.strip() for v in match.values())
            or keys.intersection(changes)
        ):
            raise BridgeError("INVALID_BATCH", "Match exact nonblank keys; cannot change keys")
        if not changes.keys() <= expected.keys():
            raise BridgeError("INVALID_BATCH", "Include expected values for every written field")
        identity = tuple(match[k] for k in profile.key_columns)
        if identity in plans:
            raise BridgeError("DUPLICATE_RECORD", "Duplicate key in batch")
        plans[identity] = (match, changes, expected)
    return plans


def _locate(service, session, profile, columns, plans):
    positions = [columns[k] for k in profile.key_columns]
    left = min(positions)
    hits = defaultdict(list)
    if len(plans) == 1 and len(positions) == 1 and getattr(session, "is_excel", False):
        identity = next(iter(plans))
        hits[identity] = session.find(
            left, identity[0], profile.data_start_row, profile.scan_end_row
        )
        return hits
    if (
        getattr(session, "key_indexes", None) is not None
        and session.workbook.index_cache_seconds
        and profile.scan_end_row - profile.data_start_row < 10000
    ):
        return locate_keys(service, session, profile, columns, plans)
    for row, cells in service._blocks(
        session, profile.data_start_row, profile.scan_end_row, left, max(positions)
    ):
        identity = tuple(cells[c - left] for c in positions)
        if identity in plans and len(hits[identity]) < 2:
            hits[identity].append(row)
    return hits


def _from_filters(service, session, profile, columns, filters, values, limit):
    where = service._validate_values(profile, filters)
    changes = service._validate_values(profile, values)
    if not all(v.strip() for v in where.values()) or set(profile.key_columns).intersection(changes):
        raise BridgeError("INVALID_BATCH", "Use nonblank filters and do not change keys")
    fields = list(dict.fromkeys([*profile.key_columns, *where, *changes]))
    plans = {}
    count = 0
    # A small projection fits in one verified rectangle. Build the key index
    # from the same snapshot, including duplicates outside the predicate.
    positions = [columns[k] for k in fields]
    left, right = min(positions), max(positions)
    start, end = profile.data_start_row, profile.scan_end_row
    if (end - start + 1) * (right - left + 1) <= 256:
        index = defaultdict(list)
        matches = []
        for position, cells in service._blocks(session, start, end, left, right):
            row = {k: cells[columns[k] - left] for k in fields}
            identity = tuple(row[k] for k in profile.key_columns)
            index[identity].append(position)
            if all(row[k] == value for k, value in where.items()):
                matches.append((position, row))
    else:
        index = None
        matches = service._matching(
            session,
            columns,
            start,
            end,
            where,
            by_key=set(profile.key_columns) <= where.keys(),
            fields=fields,
        )
    for _, row in matches:
        count += 1
        if count > limit:
            raise BridgeError("BATCH_LIMIT_EXCEEDED", "Narrow filters or raise max_records")
        match = {k: row[k] for k in profile.key_columns}
        if not all(v.strip() for v in match.values()):
            raise BridgeError("KEY_REQUIRED", "A matching record lacks a complete key")
        expected = {k: row[k] for k in (*where, *changes)}
        # Keep one plan per key. _locate detects duplicates across the whole table.
        plans[tuple(match.values())] = (match, changes, expected)
    if index is not None:
        return plans, {key: index[key] for key in plans}
    return plans, None


def _spans(rows):
    start = 0
    for i in range(1, len(rows)):
        if rows[i][0] != rows[i - 1][0] + 1:
            yield rows[start:i]
            start = i
    yield rows[start:]


def _groups(hits, plans):
    """Contiguous rows only. A gap, different update or conflict breaks a run."""
    group = []
    for row, identity in sorted((rows[0], key) for key, rows in hits.items() if len(rows) == 1):
        if group and (
            row != group[-1][0] + 1
            or len(group) >= 100
            or plans[identity][1] != plans[group[-1][1]][1]
        ):
            yield group
            group = []
        group.append((row, identity))
    if group:
        yield group


def _fillable(session, changes):
    if not getattr(session, "is_excel", False) or not session.workbook.range_fill:
        return False
    return all(
        value.strip() and len(value) <= 255 and not any(c in value for c in "\r\n\t")
        for value in changes.values()
    )


def _fill_group(service, session, columns, live, changes, written, check_headers):
    """Submit each column separately and recheck the prior column before the next."""
    rows = sorted(live)
    first = rows[0]
    for field, value in changes.items():
        old = live[first][field]
        if all(record[field] == value for record in live.values()):
            continue
        # Never rewrite cells already at the desired value as part of a rectangle.
        if (
            not old.strip()
            or any(c in old for c in "\r\n\t")
            or any(record[field] == value for record in live.values())
        ):
            return False
    submitted = False
    for field, value in changes.items():
        if live[first][field] == value:
            continue
        if submitted:
            check_headers()
            actual = dict(service._candidate_rows(session, columns, rows))
            if actual != live:
                raise BridgeError("ROW_CHANGED", "Records changed between column fills")
        old = live[first][field]
        for row in rows:
            written[row] = live[row] = {**live[row], field: value}
        session.fill_column(first, rows[-1], columns[field], old, value)
        submitted = True
    return True


def run_batch(
    service: SheetBridge,
    workbook_id: str,
    sheet_id: str,
    updates: list[dict] | None,
    request_id: str,
    dry_run: bool,
    *,
    filters=None,
    values=None,
    max_records=100,
) -> dict:
    conditional = updates is None
    if type(max_records) is not int or not 1 <= max_records <= 500 or type(dry_run) is not bool:
        raise BridgeError("INVALID_BATCH", "max_records must be 1-500 and dry_run boolean")
    if conditional:
        if (
            not isinstance(filters, dict)
            or not filters
            or not isinstance(values, dict)
            or not values
        ):
            raise BridgeError("INVALID_BATCH", "Provide nonempty filters and values")
        payload = service._request_payload(
            request_id, "filtered", workbook_id, sheet_id, filters, values, max_records
        )
    else:
        if (
            not isinstance(updates, list)
            or not 1 <= len(updates) <= 100
            or filters is not None
            or values is not None
            or max_records != 100
        ):
            raise BridgeError("INVALID_BATCH", "Use 1-100 updates or filters and values")
        payload = service._request_payload(request_id, "batch", workbook_id, sheet_id, updates)
    journal = service.journal
    if not dry_run and (replay := journal.existing(request_id, payload)):
        return replay

    def execute(session, profile, columns):
        if not dry_run and (replay := journal.existing(request_id, payload)):
            return replay
        hits = None
        if conditional:
            plans, hits = _from_filters(
                service, session, profile, columns, filters, values, max_records
            )
        else:
            plans = _prepare(service, profile, updates)
        if hits is None:
            hits = (
                _locate(service, session, profile, columns, plans) if plans else defaultdict(list)
            )
        result = {
            "ok": False,
            "request_id": request_id,
            "requested": len(plans),
            "matched": 0,
            "updated": 0,
            "unchanged": 0,
            "conflicts": 0,
            "failed": 0,
            "details": [],
        }
        if dry_run:
            result.update(dry_run=True, would_update=0)
        else:
            # Reserve the whole request before any edit, including the recovery plan.
            pending = {
                "ok": False,
                "workbook_id": workbook_id,
                "sheet_id": sheet_id,
                "updates": [{"match": m, "values": v, "expected": e} for m, v, e in plans.values()],
            }
            journal.save(request_id, payload, "writing", pending)

        def conflict(match, code):
            result["failed" if code == "NOT_FOUND" else "conflicts"] += 1
            result["details"].append({"match": match, "code": code})

        written = {}
        width = service.settings.workbooks[workbook_id].max_columns

        trace = service.settings.browser.log_timings
        cached = getattr(session, "reused_headers", False)
        groups = 0

        def check_headers():
            with timed(trace, "header_guard"):
                headers = [
                    h.strip()
                    for h in session.read_range(profile.header_row, 1, profile.header_row, width)[0]
                ]
            if any(
                headers[c - 1] != profile.columns[k] or headers.count(profile.columns[k]) != 1
                for k, c in columns.items()
            ):
                raise BridgeError("HEADER_MISMATCH", "Columns changed during the batch")

        try:
            # Never accept even a negative lookup from a stale column mapping.
            if cached and not any(len(rows) == 1 for rows in hits.values()) and not dry_run:
                check_headers()
            if dry_run:
                # A preview never writes. Group its reads, then verify headers again.
                # A later real request always does its own lookup and per-row checks.
                targets = sorted(rows[0] for rows in hits.values() if len(rows) == 1)
                fields = set(profile.key_columns)
                for _, _, expected_values in plans.values():
                    fields.update(expected_values)
                needed = {key: columns[key] for key in fields}
                preview = dict(service._candidate_rows(session, needed, targets))
                check_headers()
            for identity, (match, _, _) in plans.items():
                rows = hits[identity]
                if len(rows) != 1:
                    conflict(match, "MATCH_NOT_UNIQUE" if rows else "NOT_FOUND")
                else:
                    result["matched"] += 1

            def apply(group):
                nonlocal groups
                changes = plans[group[0][1]][1]
                fast = len(group) > 1 and _fillable(session, changes)
                if not dry_run:
                    groups += 1
                    check_headers()
                    active = columns
                    if fast:
                        needed_fields = set(profile.key_columns)
                        for _, key in group:
                            needed_fields.update(plans[key][2])
                        active = {k: columns[k] for k in needed_fields}
                    with timed(trace, "precheck"):
                        live = dict(service._candidate_rows(session, active, [r for r, _ in group]))
                else:
                    live = preview
                ready = []
                for row, identity in group:
                    match, changes, expected = plans[identity]
                    before = live[row]
                    if any(before[k] != v for k, v in match.items()):
                        conflict(match, "ROW_CHANGED")
                    elif any(before[k] != v for k, v in expected.items()):
                        conflict(match, "VALUE_CONFLICT")
                    elif all(before[k] == v for k, v in changes.items()):
                        result["unchanged"] += 1
                    elif dry_run:
                        result["would_update"] += 1
                    else:
                        ready.append((row, identity))

                if not ready:
                    return
                if len(ready) != len(group):
                    # Re-read each surviving span before filling it. Never bridge a gap.
                    for span in _spans(ready):
                        apply(span)
                    return
                first = ready[0][0]
                if fast:
                    if not _fill_group(
                        service, session, active, live, changes, written, check_headers
                    ):
                        for item in ready:
                            apply([item])
                else:
                    before = live[first]
                    delta = {k: v for k, v in changes.items() if before[k] != v}
                    written[first] = before | delta
                    service._apply_changes(session, columns, first, before, delta)

            for group in _groups(hits, plans):
                if dry_run or _fillable(session, plans[group[0][1]][1]):
                    apply(group)
                else:
                    for item in group:
                        apply([item])
            if written:
                session.flush()
                # For one short, contiguous fill, verify keys and changed values
                # directly. Retain a post-save header check on multi-step paths.
                compact = (
                    getattr(session, "is_excel", False)
                    and groups == 1
                    and len(written) == len(plans)
                    and len(written) <= 100
                    and len(next(iter(plans.values()))[1]) == 1
                )
                if not compact:
                    service._readback(session, check_headers)
                verify_keys = set().union(*(row.keys() for row in written.values()))
                verify_columns = {k: columns[k] for k in verify_keys}
                with timed(trace, "verify"):
                    actuals = service._readback(
                        session,
                        lambda: list(
                            service._candidate_rows(session, verify_columns, sorted(written))
                        ),
                    )
                    if len(actuals) != len(written):
                        raise BridgeError("READBACK_FAILED", "Incomplete batch after save")
                    for row, actual in actuals:
                        if any(actual[k] != v for k, v in written[row].items()):
                            if compact:
                                check_headers()
                            raise BridgeError("READBACK_FAILED", "Unexpected record after save")
                        result["updated"] += 1
        except Exception as exc:
            if dry_run:
                raise
            pending["summary"] = result
            pending["cause"] = exc.code if isinstance(exc, BridgeError) else "INTERNAL_ERROR"
            pending["attempted_rows"] = list(written)
            journal.save(request_id, payload, "uncertain", pending)
            raise BridgeError(
                "OPERATION_UNCERTAIN",
                f"Batch {request_id} interrupted. Check get_operation and reread by key",
            ) from exc
        order = {key: i for i, key in enumerate(plans)}
        result["details"].sort(
            key=lambda d: order[tuple(d["match"][k] for k in profile.key_columns)]
        )
        result["ok"] = not (result["conflicts"] or result["failed"])
        if not dry_run:
            result["verified"] = result["ok"]
            journal.save(request_id, payload, "verified" if result["ok"] else "completed", result)
        return result

    return service._with_sheet(workbook_id, sheet_id, execute, allow_cache=not conditional)
