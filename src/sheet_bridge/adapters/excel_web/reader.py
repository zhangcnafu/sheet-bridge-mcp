import csv
import io
import re
import time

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


# Excel renders only a window of Find All results. Read visible grid cells, scrolling
# the result list (not the sheet) until every reported index is accounted for.
_RESULTS = """async (dialog, [count, budget]) => {
    const until = performance.now() + budget;
    const entries = new Map();
    let next = 0, gap = -1;
    while (performance.now() < until) {
        const rows = dialog.querySelectorAll('[role="row"][data-item-index]');
        for (const row of rows) {
            const i = Number(row.dataset.itemIndex);
            const cells = Array.from(row.querySelectorAll('[role="gridcell"]'));
            if (cells.length !== 3 || i < 0 || i >= count) return null;
            const values = cells.map(c => (c.querySelector('span') || c).innerText);
            if (entries.has(i) && JSON.stringify(entries.get(i)) !== JSON.stringify(values))
                return null;
            entries.set(i, values);
        }
        while (entries.has(next)) next++;
        if (next === count) return Array.from({length:count}, (_,i)=>entries.get(i));
        if (rows.length) {
            let panel = rows[0].parentElement;
            while (panel && panel !== dialog && (panel.scrollHeight <= panel.clientHeight ||
                !['scroll','auto'].includes(getComputedStyle(panel).overflowY)))
                panel = panel.parentElement;
            if (!panel || panel === dialog) return null;
            // Advance past prefetched rows. If a viewport skips an index, move
            // straight back to the gap and retain the conservative stride there.
            const first = Number(rows[0].dataset.itemIndex);
            if (first > next) gap = next;
            const skip = gap === next ? 0 : Math.min(20, Math.floor(rows.length / 2));
            panel.scrollTop = (next + skip) * rows[0].offsetHeight;
        }
        await new Promise(resolve => setTimeout(resolve, 16));
    }
    return null;
}"""


def range_grid(entries, count, sheet, top, left, bottom, right):
    if entries is None or len(entries) != count:
        raise BridgeError("FIND_INCOMPLETE", "Could not verify all Find All rows")
    grid = [[""] * (right - left + 1) for _ in range(bottom - top + 1)]
    cols = {column_name(i): i for i in range(left, right + 1)}
    seen = set()
    for name, address, value in entries:
        match = re.fullmatch(r"\$?([A-Z]{1,3})\$?([1-9]\d*)", address)
        if name != sheet or not match or match[1] not in cols:
            raise BridgeError(
                "FIND_INCOMPLETE", "Excel Find returned an unexpected sheet or column"
            )
        row, col = int(match[2]), cols[match[1]]
        if not top <= row <= bottom or (row, col) in seen:
            raise BridgeError("FIND_INCOMPLETE", "Excel Find returned duplicate or misplaced cells")
        seen.add((row, col))
        grid[row - top][col - left] = value.replace("\r\n", "\n")
    return grid


def selected_grid(session, top, left, bottom, right, deadline, pattern="*"):
    from playwright.sync_api import expect

    from .session import remaining

    session.ensure_sheet()
    dialog = session.frame.locator(':is([role="dialog"],dialog):has(#findTextId)')
    session.page.keyboard.press("Control+f")
    try:
        query = dialog.locator("#findTextId")
        query.wait_for(timeout=remaining(deadline))
        scope = dialog.get_by_text(re.compile(r"^(所选内容|Selection|Selected range)$", re.I))
        if not scope.count() or not scope.first.is_visible():
            dialog.get_by_text(
                re.compile(r"^(搜索选项|Search options|Options)$", re.I)
            ).first.click(timeout=remaining(deadline))
        scope.first.wait_for(timeout=remaining(deadline))
        # Clear any previous query and wait for stale results to leave the dialog.
        query.fill("", timeout=remaining(deadline))
        query.fill(pattern, timeout=remaining(deadline))
        expect(query).to_have_value(pattern, timeout=remaining(deadline))
        count_pattern = re.compile(
            r"(?:找到的结果|Results found|Results)\s*[(（]([\d,]+)[)）]", re.I
        )
        message = re.compile(r"找不到您正在搜索的数据|couldn.t find|no results", re.I)
        status = dialog.get_by_text(count_pattern).or_(
            dialog.get_by_role("alert").filter(has_text=message)
        )
        expect(status).to_have_count(0, timeout=remaining(deadline))
        find_all = dialog.get_by_role("button", name=re.compile("^(查找全部|Find All)$", re.I))
        # A just-opened Excel dialog can ignore its first click. Retry the read only,
        # sharing the original deadline and checking the scope again before searching.
        from playwright.sync_api import TimeoutError as BrowserTimeout

        for attempt in range(2):
            session.ensure_sheet()
            scope.first.wait_for(timeout=remaining(deadline))
            expect(query).to_have_value(pattern, timeout=remaining(deadline))
            find_all.click(timeout=remaining(deadline))
            try:
                budget = remaining(deadline)
                label = status.first.inner_text(timeout=budget if attempt else max(1, budget // 2))
                break
            except BrowserTimeout:
                if attempt:
                    raise
        found = count_pattern.search(label)
        if found is None:
            if not message.search(label):
                raise BridgeError("FIND_INCOMPLETE", "Cannot confirm empty selection")
            return range_grid([], 0, session.title, top, left, bottom, right)
        count = int(found[1].replace(",", ""))
        if count > (bottom - top + 1) * (right - left + 1):
            raise BridgeError("FIND_INCOMPLETE", "Too many cells in Find All")
        data = dialog.evaluate(_RESULTS, [count, remaining(deadline)], timeout=remaining(deadline))
        if status.first.inner_text(timeout=remaining(deadline)) != label:
            raise BridgeError("FIND_INCOMPLETE", "Result count changed while reading")
        return range_grid(data, count, session.title, top, left, bottom, right)
    except BridgeError:
        raise
    except Exception as exc:
        raise BridgeError(
            "FIND_INCOMPLETE", f"Cannot read selection ({type(exc).__name__})"
        ) from exc
    finally:
        session.page.keyboard.press("Escape")
        if dialog.count():
            dialog.first.wait_for(state="hidden", timeout=session.workbook.timeout("select"))


def read_range(session, top, left, bottom, right):
    if top == bottom and left == right:
        return [[session.read_cell(top, left)]]
    # Bound the number of virtualized results per Find All request.
    rows_per_block = max(1, 256 // (right - left + 1))
    if session.is_excel and bottom - top + 1 > rows_per_block:
        rows = []
        for start in range(top, bottom + 1, rows_per_block):
            rows.extend(
                session.read_range(start, left, min(start + rows_per_block - 1, bottom), right)
            )
        return rows
    address = f"{column_name(left)}{top}:{column_name(right)}{bottom}"
    session.select(address)
    deadline = time.monotonic() + session.workbook.timeout("read") / 1000
    if not session.is_excel and (session.bulk or top == bottom):
        try:
            text = session.name_box.evaluate(_COPY, timeout=session.workbook.timeout("read"))
        finally:
            session.page.keyboard.press("Escape")
        session.ensure_sheet()
        if text is not None:
            return parse_range(text, bottom - top + 1, right - left + 1)
        session.bulk = False
    if session.is_excel:
        grid = selected_grid(session, top, left, bottom, right, deadline)
        session.ensure_sheet()
        return grid
    raise BridgeError("RANGE_UNAVAILABLE", "Bulk copy is unavailable; use an exact key filter")


def find(session, column, value, start, end):
    if (
        session.is_excel
        and start != end
        and value
        and len(value) < 200
        and not any(char in value for char in "*?~\r\n\t")
    ):
        col = column_name(column)
        session.select(f"{col}{start}:{col}{end}")
        deadline = time.monotonic() + session.workbook.timeout("read") / 1000
        grid = selected_grid(session, start, column, end, column, deadline, value)
        session.ensure_sheet()
        return [r for r, cell in enumerate(grid, start) if cell[0] == value]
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
    from .session import remaining

    # Search from one cell so the previous selected range does not constrain Excel Find.
    session.select("A1")
    session.page.keyboard.press("Control+f")
    deadline = time.monotonic() + session.workbook.timeout("read") / 1000
    dialog = session.frame.get_by_role("dialog")
    try:
        query = dialog.get_by_role("textbox", name=re.compile("^(查找|Find|Find what)$", re.I))
        query.fill(value, timeout=remaining(deadline))
        dialog.get_by_role("button", name=re.compile("^(查找全部|Find All)$", re.I)).click(
            timeout=remaining(deadline)
        )
        dialog.get_by_text(
            re.compile(r"(找到的结果|Results found|Results)\s*[(（]\d+", re.I)
        ).first.wait_for(timeout=remaining(deadline))
        return result_rows(
            dialog.inner_text(timeout=remaining(deadline)), session.title, column, value, start, end
        )
    except BridgeError:
        raise
    except Exception as exc:
        raise BridgeError("FIND_INCOMPLETE", "Cannot verify Excel Find results") from exc
    finally:
        session.page.keyboard.press("Escape")
