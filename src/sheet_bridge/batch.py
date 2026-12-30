"""One key scan and one save barrier per batch. No whole-row overwrites."""

from __future__ import annotations

from collections import defaultdict
from typing import TYPE_CHECKING

from sheet_bridge.errors import BridgeError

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
    for row, cells in service._blocks(
        session, profile.data_start_row, profile.scan_end_row, left, max(positions)
    ):
        identity = tuple(cells[c - left] for c in positions)
        if identity in plans and len(hits[identity]) < 2:
            hits[identity].append(row)
    return hits


def run_batch(
    service: SheetBridge,
    workbook_id: str,
    sheet_id: str,
    updates: list[dict],
    request_id: str,
    dry_run: bool,
) -> dict:
    if not isinstance(updates, list) or not 1 <= len(updates) <= 100:
        raise BridgeError("INVALID_BATCH", "Provide 1 to 100 updates")
    if not isinstance(dry_run, bool):
        raise BridgeError("INVALID_BATCH", "dry_run must be a boolean")
    payload = service._request_payload(request_id, "batch", workbook_id, sheet_id, updates)
    journal = service.journal
    if not dry_run and (replay := journal.existing(request_id, payload)):
        return replay

    def execute(session, profile, columns):
        if not dry_run and (replay := journal.existing(request_id, payload)):
            return replay
        plans = _prepare(service, profile, updates)
        hits = _locate(service, session, profile, columns, plans)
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
                "updates": updates,
            }
            journal.save(request_id, payload, "writing", pending)

        def conflict(match, code):
            result["failed" if code == "NOT_FOUND" else "conflicts"] += 1
            result["details"].append({"match": match, "code": code})

        written = {}
        width = service.settings.workbooks[workbook_id].max_columns

        def check_headers():
            headers = session.read_range(profile.header_row, 1, profile.header_row, width)[0]
            if any(headers[c - 1].strip() != profile.columns[k] for k, c in columns.items()):
                raise BridgeError("HEADER_MISMATCH", "Columns changed during the batch")

        try:
            for identity, (match, changes, expected) in plans.items():
                rows = hits[identity]
                if len(rows) != 1:
                    conflict(match, "MATCH_NOT_UNIQUE" if rows else "NOT_FOUND")
                    continue
                result["matched"] += 1
                row = rows[0]
                check_headers()
                before = service._row(session, columns, row)
                if any(before[k] != v for k, v in match.items()):
                    conflict(match, "ROW_CHANGED")
                    continue
                if any(before[k] != v for k, v in expected.items()):
                    conflict(match, "VALUE_CONFLICT")
                    continue
                delta = {k: v for k, v in changes.items() if before[k] != v}
                if not delta:
                    result["unchanged"] += 1
                elif dry_run:
                    result["would_update"] += 1
                else:
                    written[row] = before | delta
                    service._apply_changes(session, columns, row, before, delta)
            if written:
                session.flush()
                check_headers()
                for row, after in written.items():
                    if service._row(session, columns, row) != after:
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
        result["ok"] = not (result["conflicts"] or result["failed"])
        if not dry_run:
            result["verified"] = result["ok"]
            journal.save(request_id, payload, "verified" if result["ok"] else "completed", result)
        return result

    return service._with_sheet(workbook_id, sheet_id, execute)
