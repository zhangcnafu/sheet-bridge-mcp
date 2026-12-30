from sheet_bridge.adapters.base import column_name
from sheet_bridge.errors import BridgeError


def write_cell(session, row, column, value):
    address = f"{column_name(column)}{row}"
    session.select(address)
    session.ensure_sheet()
    if session.name_box.input_value().replace("$", "").upper() != address:
        raise BridgeError("CELL_SELECTION_FAILED", "Cell address changed before write")
    # A validation list may reject direct formula-bar edits. Select only a unique option.
    if column in session.dropdown_columns and value:
        session.page.keyboard.press("Alt+ArrowDown")
        if session.is_excel:
            option = session.frame.locator("button.list-item-button").and_(
                session.frame.get_by_text(value, exact=True)
            )
        else:
            option = session.frame.get_by_role("option", name=value, exact=True)
            if not option.count():
                option = session.frame.get_by_role("listbox").get_by_text(value, exact=True)
        try:
            option.wait_for(state="visible", timeout=session.workbook.timeout("select"))
            session.ensure_sheet()
            if session.name_box.input_value().replace("$", "").upper() != address:
                raise BridgeError("ROW_CHANGED", "Target cell changed")
            option.click(timeout=session.workbook.timeout("select"))
        except Exception as exc:
            session.page.keyboard.press("Escape")
            raise BridgeError("OPTION_UNAVAILABLE", "Cannot select a unique dropdown item") from exc
    else:
        session.formula_bar.click()
        if session.name_box.input_value().replace("$", "").upper() != address:
            session.page.keyboard.press("Escape")
            raise BridgeError("ROW_CHANGED", "Target cell changed")
        session.formula_bar.fill(value)
        session.ensure_sheet()
        session.formula_bar.press("Enter")


def fill_column(session, top, bottom, column, previous, value):
    """Excel's native Fill Selection. Only one contiguous run with one literal value."""
    from playwright.sync_api import expect

    col = column_name(column)
    address = f"{col}{top}"
    session.select(f"{address}:{col}{bottom}")
    session.ensure_sheet()
    editor = session.frame.locator("#gridKeyboardContentEditable_textElement")
    kb = session.page.keyboard
    timeout = session.workbook.timeout("select")

    def confirm_address():
        session.ensure_sheet()
        if session.name_box.input_value().replace("$", "").upper() != address:
            raise BridgeError("ROW_CHANGED", "Selection moved before fill")

    confirm_address()
    try:
        kb.press("F2")
        expect(editor).to_be_focused(timeout=timeout)
        expect(editor).to_have_text(previous, timeout=timeout)
        if editor.inner_text() != previous:
            raise BridgeError("VALUE_CONFLICT", "First cell changed before fill")
        kb.press("End")
        kb.press("Shift+Home")
        kb.insert_text(value)
        kb.press("End")
        expect(editor).to_have_text(value, timeout=timeout)
        expect(editor).to_be_focused(timeout=timeout)
        if editor.inner_text() != value:
            raise BridgeError("VALUE_CONFLICT", "Editor text does not match fill value")
        confirm_address()
    except Exception:
        kb.press("Escape")
        raise
    # No speculative fallback after submission: the cloud may have saved the change.
    kb.press("Control+Enter")
    session.page.wait_for_timeout(250)
