from sheet_bridge.adapters.base import column_name
from sheet_bridge.errors import BridgeError


def write_cell(session, row, column, value):
    session.select(f"{column_name(column)}{row}")
    # A validation list may reject direct formula-bar edits. Select only a unique option.
    if column in session.dropdown_columns and value:
        session.page.keyboard.press("Alt+ArrowDown")
        option = session.frame.get_by_role("option", name=value, exact=True)
        if not option.count():
            option = session.frame.get_by_role("listbox").get_by_text(value, exact=True)
        try:
            option.wait_for(state="visible", timeout=1500)
            option.click(timeout=1500)
        except Exception as exc:
            session.page.keyboard.press("Escape")
            raise BridgeError("OPTION_UNAVAILABLE", "Cannot select a unique dropdown item") from exc
    else:
        session.formula_bar.click()
        session.formula_bar.fill(value)
        session.formula_bar.press("Enter")
