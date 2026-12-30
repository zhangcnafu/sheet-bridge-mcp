import csv
import io
import re

from sheet_bridge.adapters.base import column_name
from sheet_bridge.errors import BridgeError

# Only ask the editor for text in a private DataTransfer. Never read/write the OS clipboard.
_COPY = """box => {
    const doc = box.ownerDocument;
    const data = new DataTransfer();
    const event = new ClipboardEvent('copy', {
        clipboardData: data, bubbles: true, cancelable: true
    });
    doc.activeElement.dispatchEvent(event);
    return data.types.includes('text/plain') ? data.getData('text/plain') : null;
}"""


def parse_range(text, height, width):
    if text is None:
        raise BridgeError("RANGE_UNAVAILABLE", "The editor did not supply a private copy")
    try:
        grid = list(csv.reader(io.StringIO(text, newline=""), delimiter="\t", strict=True))
    except csv.Error as exc:
        raise BridgeError("RANGE_UNAVAILABLE", "Invalid tabular text") from exc
    if len(grid) != height or any(
        len(row) != width and not (width == 1 and not row) for row in grid
    ):
        raise BridgeError("RANGE_UNAVAILABLE", "Copied rectangle has unexpected dimensions")
    return [[value.replace("\r\n", "\n") for value in row or [""]] for row in grid]


def read_range(session, top, left, bottom, right):
    if top == bottom and left == right:
        return [[session.read_cell(top, left)]]
    address = f"{column_name(left)}{top}:{column_name(right)}{bottom}"
    if session.bulk:
        session.select(address)
        text = session.name_box.evaluate(_COPY)
        session.page.keyboard.press("Escape")
        if text is not None:
            return parse_range(text, bottom - top + 1, right - left + 1)
        session.bulk = False
    if top == bottom:
        # Narrow fallback for headers and a single verified target row only.
        return [[session.read_cell(top, c) for c in range(left, right + 1)]]
    raise BridgeError("RANGE_UNAVAILABLE", "Bulk copy is unavailable; use an exact key filter")


def find(session, column, value, start, end):
    matches = []
    # Copy two columns where possible so a blank last key still has an explicit TSV field.
    left = max(1, column - 1)
    right = min(session.workbook.max_columns, max(column, 2))
    try:
        for top in range(start, end + 1, 256):
            grid = session.read_range(top, left, min(top + 255, end), right)
            matches.extend(i for i, row in enumerate(grid, top) if row[column - left] == value)
        return matches
    except BridgeError as exc:
        if exc.code != "RANGE_UNAVAILABLE" or session.bulk:
            raise
    return native_find(session, column, value, start, end)


def result_rows(text, sheet, column, value, start, end):
    """Require a complete result list before inferring uniqueness or absence."""
    count = re.search(r"(?:找到的结果|Results found|Results)\s*[(（](\d+)[)）]", text, re.I)
    if not count:
        raise BridgeError("FIND_INCOMPLETE", "Cannot verify Excel Find result count")
    lines = text.replace("\r\n", "\n").split("\n")
    hits = []
    for i in range(1, len(lines) - 1):
        addr = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9]\d*)", lines[i].strip())
        if lines[i - 1].strip() == sheet and addr:
            hits.append((addr[1], int(addr[2]), lines[i + 1]))
    if len(hits) != int(count[1]) or len({(c, r) for c, r, _ in hits}) != len(hits):
        raise BridgeError("FIND_INCOMPLETE", "Search results are incomplete or ambiguous")
    return sorted(
        row
        for col, row, content in hits
        if col == column_name(column) and start <= row <= end and content == value
    )


def native_find(session, column, value, start, end):
    # Search from one cell so the previous selected range does not constrain Excel Find.
    session.select("A1")
    session.page.keyboard.press("Control+f")
    dialog = session.frame.get_by_role("dialog")
    try:
        query = dialog.get_by_role("textbox", name=re.compile("^(查找|Find|Find what)$", re.I))
        query.fill(value, timeout=3000)
        dialog.get_by_role("button", name=re.compile("^(查找全部|Find All)$", re.I)).click()
        dialog.get_by_text(
            re.compile(r"(找到的结果|Results found|Results)\s*[(（]\d+", re.I)
        ).first.wait_for(timeout=4000)
        return result_rows(dialog.inner_text(), session.title, column, value, start, end)
    except BridgeError:
        raise
    except Exception as exc:
        raise BridgeError("FIND_INCOMPLETE", "Cannot verify Excel Find results") from exc
    finally:
        session.page.keyboard.press("Escape")
