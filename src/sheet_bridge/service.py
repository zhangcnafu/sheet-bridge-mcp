from __future__ import annotations

import json
import math
import re
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

from sheet_bridge.adapters.local_json import open_json_sheet
from sheet_bridge.config import Settings, SheetProfile
from sheet_bridge.errors import BridgeError
from sheet_bridge.journal import Journal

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

    @contextmanager
    def _open(self, workbook_id: str, sheet_id: str):
        try:
            workbook = self.settings.workbooks[workbook_id]
            profile = workbook.sheets[sheet_id]
        except KeyError as exc:
            raise BridgeError("PROFILE_NOT_FOUND", "Unknown workbook_id or sheet_id") from exc
        lock = FileLock(str(self.state_dir / f"{workbook_id}.lock"), timeout=10)
        try:
            with lock:
                if workbook.provider == "local_json":
                    adapter = open_json_sheet
                else:
                    from sheet_bridge.adapters.excel_web import open_excel_sheet

                    adapter = open_excel_sheet
                with adapter(workbook, profile.title) as session:
                    headers = [
                        session.read_cell(profile.header_row, i)
                        for i in range(1, workbook.max_columns + 1)
                    ]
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
                    session.table_width = workbook.max_columns
                    yield session, profile, columns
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
        return {key: session.read_cell(row, column) for key, column in columns.items()}

    def inspect_workbook(self, workbook_id: str, sheet_id: str) -> dict:
        with self._open(workbook_id, sheet_id) as (_, profile, columns):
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

    def read_rows(
        self,
        workbook_id: str,
        sheet_id: str,
        filters: dict | None = None,
        limit: int = 20,
        start_row: int | None = None,
    ) -> dict:
        if not 1 <= limit <= 100:
            raise BridgeError("INVALID_LIMIT", "limit must be between 1 and 100")
        with self._open(workbook_id, sheet_id) as (session, profile, columns):
            where = self._validate_values(profile, filters) if filters else {}
            start = profile.data_start_row if start_row is None else start_row
            if not profile.data_start_row <= start <= profile.scan_end_row:
                raise BridgeError("OUTSIDE_SCAN_RANGE", "start_row is outside the configured table")
            rows = []
            next_row = None
            for row in range(start, profile.scan_end_row + 1):
                values = self._row(session, columns, row)
                if any(values.values()) and all(
                    values[key] == value for key, value in where.items()
                ):
                    rows.append({"row": row, "values": values})
                    if len(rows) >= limit:
                        next_row = row + 1 if row < profile.scan_end_row else None
                        break
            return {
                "ok": True,
                "rows": rows,
                "next_row": next_row,
                "scope_end_row": profile.scan_end_row,
            }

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

    def _write(
        self, action, workbook_id, sheet_id, values, request_id, dry_run, match=None, expected=None
    ):
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}", request_id):
            raise BridgeError(
                "INVALID_REQUEST_ID", "Use a stable request_id of 1 to 128 simple characters"
            )
        payload = json.dumps(
            [action, workbook_id, sheet_id, values, match, expected],
            ensure_ascii=False,
            sort_keys=True,
            allow_nan=False,
        )
        with self._open(workbook_id, sheet_id) as (session, profile, columns):
            replay = self.journal.existing(request_id, payload)
            if replay:
                return replay
            normalized = self._validate_values(profile, values, append=action == "append")
            where = (
                self._validate_values(profile, match)
                if match
                else {key: normalized[key] for key in profile.key_columns}
            )
            if not set(profile.key_columns) <= where.keys():
                raise BridgeError("KEY_REQUIRED", "match must include every configured key column")
            expected_values = self._validate_values(profile, expected) if expected else {}
            matches = []
            scanned_rows = {}
            last_used = profile.data_start_row - 1
            for row in range(profile.data_start_row, profile.scan_end_row + 1):
                row_values = self._row(session, columns, row)
                occupied = any(row_values.values()) or any(
                    session.read_cell(row, column)
                    for column in range(1, session.table_width + 1)
                    if column not in columns.values()
                )
                if occupied:
                    scanned_rows[row] = row_values
                    last_used = row
                    if all(row_values[key] == value for key, value in where.items()):
                        matches.append(row)
            if action == "append":
                if matches:
                    raise BridgeError(
                        "DUPLICATE_RECORD", f"Matching record already exists at rows {matches}"
                    )
                target_row = last_used + 1
                if target_row > profile.scan_end_row:
                    raise BridgeError("SCAN_RANGE_FULL", "Expand scan_end_row before appending")
            else:
                if len(matches) != 1:
                    raise BridgeError(
                        "MATCH_NOT_UNIQUE", f"Expected one record; found {len(matches)}"
                    )
                target_row = matches[0]
            # Clear cached reads before the last check against edits from other users.
            if hasattr(session, "cache"):
                session.cache.clear()
            before = self._row(session, columns, target_row)
            if action == "append" and any(
                session.read_cell(target_row, column)
                for column in range(1, session.table_width + 1)
            ):
                raise BridgeError("ROW_CHANGED", "The append row is no longer empty")
            if action == "update" and not all(before[key] == value for key, value in where.items()):
                raise BridgeError("ROW_CHANGED", "The target record changed during this operation")
            if any(before[key] != value for key, value in expected_values.items()):
                raise BridgeError(
                    "VALUE_CONFLICT", "Current values differ from expected; nothing was written"
                )
            after = {**before, **normalized}
            if any(not after[key].strip() for key in profile.key_columns):
                raise BridgeError("KEY_REQUIRED", "Unique key fields cannot be empty")
            if action == "update" and any(
                row != target_row
                and all(candidate[key] == after[key] for key in profile.key_columns)
                for row, candidate in scanned_rows.items()
            ):
                raise BridgeError("DUPLICATE_RECORD", "Updated unique key already exists")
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
                for key in result["changed_columns"]:
                    session.write_cell(target_row, columns[key], normalized[key])
                session.flush()
                actual = self._row(session, columns, target_row)
                if actual != after:
                    raise BridgeError(
                        "READBACK_FAILED", "Saved values do not match the requested record"
                    )
            except Exception as exc:
                self.journal.save(request_id, payload, "uncertain", pending)
                raise BridgeError(
                    "OPERATION_UNCERTAIN",
                    f"Write may be partial at row {target_row}; "
                    "inspect get_operation before retrying",
                ) from exc
            result["verified"] = True
            self.journal.save(request_id, payload, "verified", result)
            return result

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
