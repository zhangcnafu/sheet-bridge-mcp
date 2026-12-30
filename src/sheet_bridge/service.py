from __future__ import annotations

import json
import math
import re
import time
from collections.abc import Iterator
from pathlib import Path

from filelock import FileLock, Timeout

from sheet_bridge.adapters.base import SheetSession
from sheet_bridge.adapters.excel_web import BrowserManager
from sheet_bridge.adapters.excel_web.timing import timed
from sheet_bridge.adapters.local_json import open_json_sheet
from sheet_bridge.batch import run_batch
from sheet_bridge.config import Settings, SheetProfile
from sheet_bridge.errors import BridgeError
from sheet_bridge.journal import Journal
from sheet_bridge.key_index import locate_keys

Scalar = str | int | float | bool | None


def cell_text(value: Scalar) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and not math.isfinite(value):
        raise BridgeError("INVALID_VALUE", "Non-finite numbers are not supported")
    if not isinstance(value, (str, int, float)):
        raise BridgeError(
            "INVALID_VALUE", "Cell values must be strings, numbers, booleans, or null"
        )
    text = str(value).replace("\r\n", "\n")
    if len(text) > 10000 or "\x00" in text:
        raise BridgeError("INVALID_VALUE", "A cell exceeds 10000 characters or contains NUL")
    if isinstance(value, str) and text.lstrip().startswith(("=", "+", "-", "@")):
        raise BridgeError(
            "FORMULA_NOT_SUPPORTED", "This version accepts literal data, not formulas"
        )
    return text


class SheetBridge:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.state_dir = Path(settings.state_dir)
        self.journal = Journal(self.state_dir)
        self.browser = BrowserManager(settings.browser, self.state_dir)

    def close(self):
        self.browser.close()

    def list_workbooks(self) -> dict:
        return {
            "ok": True,
            "workbooks": [
                {
                    "id": key,
                    "title": value.title,
                    "provider": value.provider,
                    "sheets": [
                        {"id": sid, "title": sheet.title} for sid, sheet in value.sheets.items()
                    ],
                }
                for key, value in self.settings.workbooks.items()
            ],
        }

    def prewarm(self):
        """Return futures for callers that want to measure or wait for warmup."""
        jobs = []
        if not self.settings.browser.keep_alive:
            return jobs
        for workbook_id, book in self.settings.workbooks.items():
            if book.provider != "excel_web" or not book.prewarm:
                continue
            if not book.prewarm_sheets:
                jobs.append(self.browser.prewarm(book))
            for sheet_id in book.prewarm_sheets:
                jobs.append(self._with_sheet(workbook_id, sheet_id, self._prime, preload=True))
        return jobs

    def _prime(self, session, profile, columns):
        if (
            session.workbook.index_cache_seconds
            and profile.scan_end_row - profile.data_start_row < 10000
        ):
            locate_keys(self, session, profile, columns)

    def _with_sheet(
        self, workbook_id: str, sheet_id: str, operation, *, allow_cache=False, preload=False
    ):
        try:
            workbook = self.settings.workbooks[workbook_id]
            profile = workbook.sheets[sheet_id]
        except KeyError as exc:
            raise BridgeError("PROFILE_NOT_FOUND", "Unknown workbook_id or sheet_id") from exc

        def run(session):
            cache = getattr(session, "header_cache", None)
            signature = (
                profile.title,
                profile.header_row,
                workbook.max_columns,
                tuple(profile.columns.items()),
            )
            cached = cache.get(signature) if cache is not None and allow_cache else None
            if cached and workbook.header_cache_seconds and time.monotonic() < cached[0]:
                with timed(self.settings.browser.log_timings, "header_hit"):
                    columns = cached[1].copy()
                    session.reused_headers = True
            else:
                with timed(self.settings.browser.log_timings, "headers"):
                    headers = session.read_range(
                        profile.header_row, 1, profile.header_row, workbook.max_columns
                    )[0]
                    columns = {}
                    for key, label in profile.columns.items():
                        matches = [
                            i + 1 for i, header in enumerate(headers) if header.strip() == label
                        ]
                        if len(matches) != 1:
                            raise BridgeError(
                                "HEADER_MISMATCH", f"Expected exactly one column labelled {label!r}"
                            )
                        columns[key] = matches[0]
                    if cache is not None and workbook.header_cache_seconds:
                        cache[signature] = (
                            time.monotonic() + workbook.header_cache_seconds,
                            columns.copy(),
                        )
            if workbook.provider == "excel_web":
                session.dropdown_columns = {columns[k] for k in profile.dropdown_columns}
            result = operation(session, profile, columns)
            if workbook.provider == "excel_web" and isinstance(result, dict):
                if result.get("action") == "append" or set(result.get("changed_columns", ())) & set(
                    profile.key_columns
                ):
                    session.key_indexes.clear()
            return result

        if preload:
            return self.browser.prewarm(workbook, profile.title, run)
        try:
            with FileLock(str(self.state_dir / f"{workbook_id}.lock"), timeout=10):
                if workbook.provider == "excel_web":
                    return self.browser.run(workbook, profile.title, run)
                with open_json_sheet(workbook, profile.title) as session:
                    return run(session)
        except Timeout as exc:
            raise BridgeError(
                "WORKBOOK_BUSY", "Another local operation is using this workbook"
            ) from exc

    @staticmethod
    def _validate_values(profile: SheetProfile, values: dict, *, append: bool = False) -> dict:
        if not values or not values.keys() <= profile.columns.keys():
            raise BridgeError(
                "INVALID_COLUMNS", "Provide values using configured semantic column names"
            )
        normalized = {key: cell_text(value) for key, value in values.items()}
        if append:
            for key in set(profile.key_columns + profile.required_columns):
                if not normalized.get(key, "").strip():
                    raise BridgeError("REQUIRED_VALUE", f"Provide a nonempty {key!r}")
        for key, value in normalized.items():
            if key in profile.allowed_values and value not in profile.allowed_values[key]:
                raise BridgeError("INVALID_OPTION", f"Unsupported value for {key!r}")
        return normalized

    @staticmethod
    def _row(session, columns: dict[str, int], row: int) -> dict:
        left = min(columns.values())
        cells = session.read_range(row, left, row, max(columns.values()))[0]
        return {key: cells[col - left] for key, col in columns.items()}

    @staticmethod
    def _blocks(session: SheetSession, start: int, end: int, left: int, right: int) -> Iterator:
        # Bound memory and stop requesting blocks as soon as a result page is full.
        for top in range(start, end + 1, 256):
            cells = session.read_range(top, left, min(top + 255, end), right)
            yield from enumerate(cells, top)

    @staticmethod
    def _candidate_rows(session, columns, hits):
        """Coalesce sorted positions, bounding both row span and virtual result count."""
        left, right = min(columns.values()), max(columns.values())
        i = 0
        while i < len(hits):
            j = i + 1
            while (
                j < len(hits)
                and hits[j] - hits[i] < 100
                and (hits[j] - hits[i] + 1) * (right - left + 1) <= 256
            ):
                j += 1
            block = session.read_range(hits[i], left, hits[j - 1], right)
            for row in hits[i:j]:
                cells = block[row - hits[i]]
                values = {k: cells[c - left] for k, c in columns.items()}
                yield row, values
            i = j

    def _matching(self, session, columns, start, end, where, *, by_key=True, fields=None):
        key = next((k for k, value in where.items() if value), None)
        if not key:
            # Empty filters need every mapped column to distinguish blank rows.
            left = min(columns.values())
            for row, cells in self._blocks(session, start, end, left, max(columns.values())):
                values = {k: cells[col - left] for k, col in columns.items()}
                if any(values.values()) and all(values[k] == v for k, v in where.items()):
                    yield row, values
            return

        needed = {k: columns[k] for k in dict.fromkeys([*(fields or columns), *where])}
        if by_key or getattr(session, "is_excel", False):
            hits = session.find(columns[key], where[key], start, end)
            for row, values in self._candidate_rows(session, needed, hits):
                if all(values[k] == v for k, v in where.items()):
                    yield row, values
            return

        # First pass reads only the filter column. Stop at a page boundary.
        col = columns[key]
        for top in range(start, end + 1, 256):
            bottom = min(top + 255, end)
            try:
                grid = session.read_range(top, col, bottom, col)
            except BridgeError as exc:
                if exc.code != "RANGE_UNAVAILABLE" or getattr(session, "bulk", True):
                    raise
                yield from self._matching(session, columns, top, end, where, fields=fields)
                return
            hits = [r for r, cell in enumerate(grid, top) if cell[0] == where[key]]
            if len(needed) == 1:
                for row in hits:
                    yield row, {key: where[key]}
                continue
            # Coalesce nearby hits. Recheck filters because collaborators may sort or edit.
            left, right = min(needed.values()), max(needed.values())
            # Many scattered hits would otherwise cost one browser trip per row.
            # Bound the second pass to at most two spans per 256-row block.
            gaps = [i for i in range(1, len(hits)) if hits[i] - hits[i - 1] > 4]
            i = 0
            while i < len(hits):
                j = gaps[0] if i == 0 and len(gaps) == 1 else len(hits)
                block = session.read_range(hits[i], left, hits[j - 1], right)
                for row in hits[i:j]:
                    cells = block[row - hits[i]]
                    values = {k: cells[c - left] for k, c in needed.items()}
                    if all(values[k] == v for k, v in where.items()):
                        yield row, values
                i = j

    def inspect_workbook(self, workbook_id: str, sheet_id: str) -> dict:
        def inspect(_, profile, columns):
            return {
                "ok": True,
                "workbook_id": workbook_id,
                "sheet_id": sheet_id,
                "title": profile.title,
                "columns": profile.columns,
                "column_positions": columns,
                "key_columns": profile.key_columns,
                "required_columns": profile.required_columns,
                "allowed_values": profile.allowed_values,
                "scan_range": [profile.data_start_row, profile.scan_end_row],
            }

        return self._with_sheet(workbook_id, sheet_id, inspect)

    def read_rows(
        self,
        workbook_id: str,
        sheet_id: str,
        filters: dict | None = None,
        limit: int = 20,
        start_row: int | None = None,
        fields: list[str] | None = None,
    ) -> dict:
        if not 1 <= limit <= 100:
            raise BridgeError("INVALID_LIMIT", "limit must be between 1 and 100")

        def read(session, profile, columns):
            if fields is not None and (
                not isinstance(fields, list)
                or not fields
                or any(not isinstance(k, str) or k not in columns for k in fields)
                or len(set(fields)) != len(fields)
            ):
                raise BridgeError("INVALID_COLUMNS", "fields must be distinct configured keys")
            where = self._validate_values(profile, filters) if filters else {}
            start = profile.data_start_row if start_row is None else start_row
            if not profile.data_start_row <= start <= profile.scan_end_row:
                raise BridgeError("OUTSIDE_SCAN_RANGE", "start_row is outside the configured table")
            rows = []
            next_row = None
            end = profile.scan_end_row
            by_key = set(profile.key_columns) <= where.keys()
            if by_key:
                # Prefer a discriminating key over broad filters such as status.
                where = {k: where[k] for k in profile.key_columns} | where
            for row, values in self._matching(
                session, columns, start, end, where, by_key=by_key, fields=fields
            ):
                if fields:
                    values = {key: values[key] for key in fields}
                rows.append({"row": row, "values": values})
                if len(rows) >= limit:
                    next_row = row + 1 if row < end else None
                    break
            return {
                "ok": True,
                "rows": rows,
                "next_row": next_row,
                "scope_end_row": profile.scan_end_row,
            }

        return self._with_sheet(workbook_id, sheet_id, read, allow_cache=True)

    def append_record(
        self, workbook_id: str, sheet_id: str, values: dict, request_id: str, dry_run: bool = False
    ) -> dict:
        return self._write("append", workbook_id, sheet_id, values, request_id, dry_run)

    def update_record(
        self,
        workbook_id: str,
        sheet_id: str,
        match: dict,
        values: dict,
        request_id: str,
        expected: dict | None = None,
        dry_run: bool = False,
    ) -> dict:
        if not match:
            raise BridgeError("MATCH_REQUIRED", "An update requires a unique record match")
        return self._write(
            "update",
            workbook_id,
            sheet_id,
            values,
            request_id,
            dry_run,
            match=match,
            expected=expected,
        )

    def batch_update_records(
        self,
        workbook_id: str,
        sheet_id: str,
        updates: list[dict] | None = None,
        request_id: str = "",
        dry_run: bool = False,
        *,
        filters: dict | None = None,
        values: dict | None = None,
        max_records: int = 100,
    ) -> dict:
        return run_batch(
            self,
            workbook_id,
            sheet_id,
            updates,
            request_id,
            dry_run,
            filters=filters,
            values=values,
            max_records=max_records,
        )

    @staticmethod
    def _request_payload(request_id, *parts):
        if not isinstance(request_id, str) or not re.fullmatch(
            r"[A-Za-z0-9_.:-]{1,128}", request_id
        ):
            raise BridgeError(
                "INVALID_REQUEST_ID", "Use a stable request_id of 1 to 128 simple characters"
            )
        return json.dumps(parts, ensure_ascii=False, sort_keys=True, allow_nan=False)

    @staticmethod
    def _readback(session, read):
        # Retry only a failed read, never a write or a mismatching value.
        try:
            return read()
        except BridgeError as exc:
            if not getattr(session, "is_excel", False) or exc.code not in {
                "CELL_SELECTION_FAILED",
                "FIND_INCOMPLETE",
            }:
                raise
            session.ensure_sheet()
            return read()

    def _apply_changes(self, session, columns, row, before, changes):
        current = before.copy()
        for index, (key, value) in enumerate(changes.items()):
            if index and self._row(session, columns, row) != current:
                raise BridgeError("ROW_CHANGED", "The record changed before a cell write")
            session.write_cell(row, columns[key], value)
            current[key] = value

    def _write(
        self, action, workbook_id, sheet_id, values, request_id, dry_run, match=None, expected=None
    ):
        payload = self._request_payload(
            request_id, action, workbook_id, sheet_id, values, match, expected
        )
        replay = self.journal.existing(request_id, payload)
        if replay:
            return replay

        def write(session, profile, columns):
            # Another process may have committed the same request while we waited for the lock.
            if replay := self.journal.existing(request_id, payload):
                return replay
            width = self.settings.workbooks[workbook_id].max_columns
            normalized = self._validate_values(profile, values, append=action == "append")
            where = (
                self._validate_values(profile, match)
                if match
                else {key: normalized[key] for key in profile.key_columns}
            )
            if not set(profile.key_columns) <= where.keys():
                raise BridgeError("KEY_REQUIRED", "match must include every configured key column")
            expected_values = self._validate_values(profile, expected) if expected else {}
            start, end = profile.data_start_row, profile.scan_end_row
            if action == "append":
                # Include unmapped columns to avoid overwriting partially populated rows.
                target_row = start
                for row, cells in self._blocks(session, start, end, 1, width):
                    if any(cells):
                        target_row = row + 1
                        if all(cells[columns[k] - 1] == v for k, v in where.items()):
                            raise BridgeError(
                                "DUPLICATE_RECORD", f"Matching record already exists at row {row}"
                            )
                if target_row > end:
                    raise BridgeError("SCAN_RANGE_FULL", "Expand scan_end_row before appending")
                if any(session.read_range(target_row, 1, target_row, width)[0]):
                    raise BridgeError("ROW_CHANGED", "The append row is no longer empty")
                before = dict.fromkeys(columns, "")
            else:
                keys = {k: where[k] for k in profile.key_columns}
                targets = list(self._matching(session, columns, start, end, keys))
                if len(targets) != 1:
                    raise BridgeError(
                        "MATCH_NOT_UNIQUE", f"Expected one record; found {len(targets)}"
                    )
                target_row, before = targets[0]
                new_keys = {k: normalized.get(k, v) for k, v in keys.items()}
                if not all(new_keys.values()):
                    raise BridgeError("KEY_REQUIRED", "Unique key fields cannot be empty")
                if new_keys != keys and any(
                    r != target_row
                    for r, _ in self._matching(session, columns, start, end, new_keys)
                ):
                    raise BridgeError("DUPLICATE_RECORD", "Updated unique key already exists")
                # _matching just re-read the complete candidate. Only a key change
                # performed another search in between.
                if new_keys != keys:
                    before = self._row(session, columns, target_row)
                if not all(before[k] == v for k, v in where.items()):
                    raise BridgeError(
                        "ROW_CHANGED", "The target record changed during this operation"
                    )
            if any(before[key] != value for key, value in expected_values.items()):
                raise BridgeError(
                    "VALUE_CONFLICT", "Current values differ from expected; nothing was written"
                )
            after = {**before, **normalized}
            if any(not after[key].strip() for key in profile.key_columns):
                raise BridgeError("KEY_REQUIRED", "Unique key fields cannot be empty")
            result = {
                "ok": True,
                "action": action,
                "workbook_id": workbook_id,
                "sheet_id": sheet_id,
                "row": target_row,
                "request_id": request_id,
                "changed_columns": [key for key in normalized if before[key] != normalized[key]],
            }
            if dry_run:
                return {**result, "dry_run": True, "before": before, "after": after}
            pending = {**result, "ok": False, "before": before, "after": after}
            self.journal.save(request_id, payload, "writing", pending)
            try:
                changes = {k: normalized[k] for k in result["changed_columns"]}
                actual = before
                if changes:
                    self._apply_changes(session, columns, target_row, before, changes)
                    session.flush()
                    actual = self._readback(
                        session, lambda: self._row(session, columns, target_row)
                    )
                if actual != after:
                    raise BridgeError(
                        "READBACK_FAILED", "Saved values do not match the requested record"
                    )
            except Exception as exc:
                pending["cause"] = exc.code if isinstance(exc, BridgeError) else "INTERNAL_ERROR"
                self.journal.save(request_id, payload, "uncertain", pending)
                raise BridgeError(
                    "OPERATION_UNCERTAIN",
                    f"Write may be partial at row {target_row}; "
                    "inspect get_operation before retrying",
                ) from exc
            result["verified"] = True
            self.journal.save(request_id, payload, "verified", result)
            return result

        return self._with_sheet(workbook_id, sheet_id, write)

    def get_operation(self, request_id: str) -> dict:
        operation = self.journal.get(request_id)
        if operation is None:
            raise BridgeError("OPERATION_NOT_FOUND", "Unknown request_id")
        return {
            "ok": True,
            "request_id": request_id,
            "status": operation["status"],
            "result": operation["result"],
        }
