import time

from sheet_bridge.adapters.base import column_name
from sheet_bridge.errors import BridgeError

from . import reader, writer


class ExcelWebSession:
    """Fresh selection and data per operation; only the underlying page is reused."""

    def __init__(self, page, workbook, title):
        self.page = page
        self.workbook = workbook
        self.title = title
        self.bulk = True
        self.dropdown_columns = set()
        page.set_default_timeout(workbook.timeout_ms)
        self.frame = (
            page.frame_locator(workbook.frame_selector) if workbook.frame_selector else page
        )
        self.name_box = self.frame.locator('[id="FormulaBar-NameBox-input"]')
        self.formula_bar = self.frame.locator('[id="formulaBarTextDivId_textElement"]')
        try:
            tab = self.frame.get_by_role(
                "tab", name=workbook.sheet_tab_template.format(sheet=title), exact=True
            )
            if tab.get_attribute("aria-selected") != "true":
                tab.click()
            self.name_box.wait_for(state="visible")
            self.tab = tab
            self.ensure_sheet()
        except Exception as exc:
            raise BridgeError(
                "LOGIN_OR_LAYOUT_REQUIRED", "Check sign-in, permissions and sheet selectors"
            ) from exc

    def ensure_sheet(self):
        if self.tab.get_attribute("aria-selected") == "false":
            raise BridgeError("ROW_CHANGED", "Worksheet selection changed")

    def select(self, address):
        self.ensure_sheet()
        self.name_box.fill(address)
        self.name_box.press("Enter")
        # The input echoes the address before Excel commits a selection. Require
        # focus to leave the name box and the selected address to be acknowledged.
        deadline = time.monotonic() + self.workbook.timeout_ms / 1000
        while time.monotonic() < deadline:
            self.page.wait_for_timeout(60)
            current = self.name_box.evaluate(
                "el => el === el.ownerDocument.activeElement ? '' : el.value"
            )
            if current.replace("$", "").upper() in (address, address.split(":")[0]):
                return
        raise BridgeError("CELL_SELECTION_FAILED", f"Cannot select {address}")

    def read_range(self, top, left, bottom, right):
        return reader.read_range(self, top, left, bottom, right)

    def find(self, column, value, start, end):
        return reader.find(self, column, value, start, end)

    def write_cell(self, row, column, value):
        writer.write_cell(self, row, column, value)

    def read_cell(self, row, column):
        self.select(f"{column_name(column)}{row}")
        return self.formula_bar.inner_text().replace("\r\n", "\n").rstrip("\n")

    def flush(self):
        status = self.frame.locator('[id="SaveStatusButton"]')
        deadline = time.monotonic() + self.workbook.timeout_ms / 1000
        stable = 0
        while time.monotonic() < deadline:
            label = (status.get_attribute("aria-label") or status.inner_text()).lower()
            saving = any(word in label for word in ("正在保存", "saving", "保存中"))
            saved = label.startswith(("已保存", "上次保存时间", "saved"))
            stable = stable + 1 if saved and not saving else 0
            if stable >= 2:
                return
            time.sleep(0.25)
        raise BridgeError("SAVE_NOT_CONFIRMED", "Excel has not confirmed the workbook was saved")
