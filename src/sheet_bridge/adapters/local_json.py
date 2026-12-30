import json
from contextlib import contextmanager
from pathlib import Path

from sheet_bridge.config import WorkbookProfile
from sheet_bridge.errors import BridgeError


class JsonSheetSession:
    def __init__(self, path: Path, data: dict, sheet: str):
        self.path = path
        self.snapshot = None
        self.data = data
        try:
            self.rows = data["sheets"][sheet]
        except KeyError as exc:
            raise BridgeError(
                "SHEET_NOT_FOUND", f"Sheet {sheet!r} is absent from JSON data"
            ) from exc

    def read_cell(self, row: int, column: int) -> str:
        if row > len(self.rows) or column > len(self.rows[row - 1]):
            return ""
        value = self.rows[row - 1][column - 1]
        return "" if value is None else str(value)

    def read_range(self, top, left, bottom, right):
        return [
            [self.read_cell(row, col) for col in range(left, right + 1)]
            for row in range(top, bottom + 1)
        ]

    def find(self, column, value, start, end):
        return [r for r in range(start, end + 1) if self.read_cell(r, column) == value]

    def write_cell(self, row: int, column: int, value: str) -> None:
        while len(self.rows) < row:
            self.rows.append([])
        while len(self.rows[row - 1]) < column:
            self.rows[row - 1].append("")
        self.rows[row - 1][column - 1] = value

    def flush(self) -> None:
        # Do not replace an externally edited local copy with a stale in-memory image.
        current = self.path.read_bytes() if self.path.exists() else None
        if current != self.snapshot:
            raise BridgeError("ROW_CHANGED", "Local workbook changed since open")
        temporary = self.path.with_suffix(".pending")
        temporary.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)
        self.snapshot = self.path.read_bytes()


@contextmanager
def open_json_sheet(workbook: WorkbookProfile, title: str):
    path = Path(workbook.data_file)
    source = path if path.exists() else Path(workbook.seed_file)
    try:
        raw = source.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise BridgeError("INVALID_DATA", "Cannot read local example workbook") from exc
    path.parent.mkdir(parents=True, exist_ok=True)
    session = JsonSheetSession(path, data, title)
    session.snapshot = raw if source == path else None
    yield session
