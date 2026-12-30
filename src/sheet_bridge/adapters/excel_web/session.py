import re
import time

from sheet_bridge.adapters.base import column_name
from sheet_bridge.errors import BridgeError

from . import reader, writer
from .timing import timed


def remaining(deadline):
    budget = int((deadline - time.monotonic()) * 1000)
    if budget <= 0:
        raise TimeoutError("Stage deadline exceeded")
    return budget


class ExcelWebSession:
    """Fresh selection and data per operation; only the underlying page is reused."""

    def __init__(self, page, workbook, title, *, trace=False):
        self.trace = trace
        self.header_cache = {}
        self.key_indexes = {}
        self.reused_headers = False
        self.page = page
        self.workbook = workbook
        self.title = title
        self.bulk = True
        self.dropdown_columns = set()
        page.set_default_timeout(workbook.timeout("select"))
        self.frame = (
            page.frame_locator(workbook.frame_selector) if workbook.frame_selector else page
        )
        self.name_box = self.frame.locator('[id="FormulaBar-NameBox-input"]')
        self.formula_bar = self.frame.locator('[id="formulaBarTextDivId_textElement"]')
        self.tab = self.frame.get_by_role(
            "tab", name=workbook.sheet_tab_template.format(sheet=title), exact=True
        )
        from playwright.sync_api import expect

        stage = "workbook tabs"
        try:
            # First visit includes Excel boot. Once tabs exist, switching has its own budget.
            self.frame.get_by_role("tab").first.wait_for(
                state="attached", timeout=workbook.timeout("open")
            )
            stage = "editor"
            self.name_box.wait_for(state="visible", timeout=workbook.timeout("open"))
            stage = "target tab"
            deadline = time.monotonic() + workbook.timeout("sheet") / 1000
            if self.tab.get_attribute("aria-selected", timeout=remaining(deadline)) != "true":
                self.tab.click(timeout=remaining(deadline))
            stage = "selection"
            expect(self.tab).to_have_attribute("aria-selected", "true", timeout=remaining(deadline))
            self.is_excel = (
                self.frame.locator("#gridKeyboardContentEditable_textElement").count() > 0
            )
            if self.is_excel:
                # A tab may be selected before the grid has restored its address.
                expect(self.name_box).to_have_value(re.compile(r"\S"), timeout=remaining(deadline))
        except Exception as exc:
            raise BridgeError(
                "SHEET_NOT_READY", f"Cannot confirm {stage} ({type(exc).__name__})"
            ) from exc

    def ensure_sheet(self):
        if self.tab.get_attribute("aria-selected") != "true":
            raise BridgeError("ROW_CHANGED", "Worksheet selection changed")

    def select(self, address):
        with timed(self.trace, "select"):
            deadline = time.monotonic() + self.workbook.timeout("select") / 1000
            try:
                self.ensure_sheet()
                for attempt in range(2):
                    # Excel may still be restoring the previous selection just after a dialog.
                    # Retry only the address, before any cell edit, within the same deadline.
                    attempt_end = (
                        deadline
                        if attempt
                        else time.monotonic() + (deadline - time.monotonic()) * 0.55
                    )
                    if attempt:
                        self.page.keyboard.press("Escape")
                        self.ensure_sheet()
                    self.name_box.click(timeout=remaining(deadline))
                    if self.is_excel:
                        self.name_box.press("Control+a", timeout=remaining(deadline))
                        if attempt:
                            self.name_box.press_sequentially(
                                address, delay=3, timeout=remaining(deadline)
                            )
                        else:
                            self.page.keyboard.insert_text(address)
                    else:
                        self.name_box.fill(address, timeout=remaining(deadline))
                    if self.name_box.input_value(timeout=remaining(deadline)).upper() != address:
                        if not attempt:
                            continue
                        raise BridgeError("CELL_SELECTION_FAILED", "Address input was not accepted")
                    self.name_box.press("Enter", timeout=remaining(deadline))
                    stable = None
                    while time.monotonic() < attempt_end:
                        self.page.wait_for_timeout(25)
                        current = self.name_box.evaluate(
                            "el => el === el.ownerDocument.activeElement ? '' : el.value",
                            timeout=remaining(deadline),
                        )
                        if current.replace("$", "").upper() in (address, address.split(":")[0]):
                            if stable is None:
                                stable = time.monotonic()
                            # The formula bar lags single-cell selection. Range reads
                            # independently check the Find scope and every returned address.
                            settle = 0.07 if ":" in address else 0.14
                            if not self.is_excel or time.monotonic() - stable >= settle:
                                self.ensure_sheet()
                                return
                        else:
                            stable = None
            except BridgeError:
                raise
            except Exception as exc:
                raise BridgeError(
                    "CELL_SELECTION_FAILED", f"Cannot select {address} ({type(exc).__name__})"
                ) from exc
            raise BridgeError("CELL_SELECTION_FAILED", f"Cannot confirm selection {address}")

    def read_range(self, top, left, bottom, right):
        with timed(self.trace, "read"):
            return reader.read_range(self, top, left, bottom, right)

    def find(self, column, value, start, end):
        return reader.find(self, column, value, start, end)

    def write_cell(self, row, column, value):
        with timed(self.trace, "write"):
            writer.write_cell(self, row, column, value)

    def fill_column(self, top, bottom, column, previous, value):
        with timed(self.trace, "fill"):
            writer.fill_column(self, top, bottom, column, previous, value)

    def read_cell(self, row, column):
        self.select(f"{column_name(column)}{row}")
        return self.formula_bar.inner_text().replace("\r\n", "\n").rstrip("\n")

    def flush(self):
        with timed(self.trace, "save"):
            self._wait_saved()

    def _wait_saved(self):
        status = self.frame.locator('[id="SaveStatusButton"]')
        deadline = time.monotonic() + self.workbook.timeout("save") / 1000
        stable = 0
        while time.monotonic() < deadline:
            try:
                label = (
                    (
                        status.get_attribute("aria-label", timeout=remaining(deadline))
                        or status.inner_text(timeout=remaining(deadline))
                    )
                    .strip()
                    .lower()
                )
            except Exception:
                break
            saving = any(word in label for word in ("正在保存", "saving", "保存中"))
            saved = label.startswith(("已保存", "上次保存时间", "saved", "last saved"))
            stable = stable + 1 if saved and not saving else 0
            if stable >= 2:
                return
            time.sleep(0.25)
        raise BridgeError("SAVE_NOT_CONFIRMED", "Excel has not confirmed the workbook was saved")
