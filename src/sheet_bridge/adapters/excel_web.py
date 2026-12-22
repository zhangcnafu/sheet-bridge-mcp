from __future__ import annotations

import time
from contextlib import contextmanager
from urllib.parse import urlsplit

from sheet_bridge.adapters.base import column_name
from sheet_bridge.config import WorkbookProfile
from sheet_bridge.errors import BridgeError


class ExcelWebSession:
    """Use visible Excel controls, without undocumented workbook APIs or generated scripts."""

    def __init__(self, page, workbook: WorkbookProfile, title: str):
        self.page = page
        self.workbook = workbook
        self.cache: dict[tuple[int, int], str] = {}
        page.set_default_timeout(workbook.timeout_ms)
        self.frame = (
            page.frame_locator(workbook.frame_selector) if workbook.frame_selector else page
        )
        self.name_box = self.frame.locator('[id="FormulaBar-NameBox-input"]')
        self.formula_bar = self.frame.locator('[id="formulaBarTextDivId_textElement"]')
        try:
            self.frame.get_by_role(
                "tab", name=workbook.sheet_tab_template.format(sheet=title), exact=True
            ).click()
            self.name_box.wait_for(state="visible")
        except Exception as exc:
            raise BridgeError(
                "LOGIN_OR_LAYOUT_REQUIRED",
                "Sign in to Excel in the dedicated browser, "
                "or check frame/tab selectors in the profile",
            ) from exc

    def _select(self, row: int, column: int) -> None:
        address = f"{column_name(column)}{row}"
        self.name_box.fill(address)
        self.name_box.press("Enter")
        deadline = time.monotonic() + self.workbook.timeout_ms / 1000
        while self.name_box.input_value().replace("$", "").upper() != address:
            if time.monotonic() > deadline:
                raise BridgeError("CELL_SELECTION_FAILED", f"Cannot select {address}")
            time.sleep(0.05)

    def read_cell(self, row: int, column: int) -> str:
        key = (row, column)
        if key not in self.cache:
            self._select(row, column)
            self.cache[key] = self.formula_bar.inner_text().replace("\r\n", "\n").rstrip("\n")
        return self.cache[key]

    def write_cell(self, row: int, column: int, value: str) -> None:
        self._select(row, column)
        self.formula_bar.click()
        self.formula_bar.fill(value)
        self.formula_bar.press("Enter")
        self.cache.clear()

    def flush(self) -> None:
        status = self.frame.locator('[id="SaveStatusButton"]')
        deadline = time.monotonic() + self.workbook.timeout_ms / 1000
        stable = 0
        while time.monotonic() < deadline:
            label = (status.get_attribute("aria-label") or status.inner_text()).lower()
            saving = any(word in label for word in ("正在保存", "saving", "保存中"))
            saved = any(word in label for word in ("已保存", "上次保存时间", "saved"))
            stable = stable + 1 if saved and not saving else 0
            if stable >= 2:
                self.cache.clear()
                return
            time.sleep(0.25)
        raise BridgeError("SAVE_NOT_CONFIRMED", "Excel has not confirmed the workbook was saved")


@contextmanager
def open_excel_sheet(workbook: WorkbookProfile, title: str):
    # Imported only for browser work. Offline tools do not start or connect to a browser.
    from scrapling.fetchers import RemoteSession

    options = {
        "cdp_url": workbook.cdp_url,
        "new_context": False,
        "retries": 1,
        "timeout": workbook.timeout_ms,
        "google_search": False,
        "solve_cloudflare": False,
    }
    try:
        with RemoteSession(**options) as browser:
            # context and new_page are public Scrapling/Patchright APIs. Keeping a page for
            # the whole tool call avoids a new fetch and navigation for every cell.
            page = browser.context.new_page()
            try:
                page.goto(workbook.url, wait_until="domcontentloaded", timeout=workbook.timeout_ms)
                if urlsplit(page.url).hostname != urlsplit(workbook.url).hostname:
                    raise BridgeError("LOGIN_REQUIRED", "Sign in manually in the dedicated browser")
                yield ExcelWebSession(page, workbook, title)
            finally:
                page.close()
    except BridgeError:
        raise
    except Exception as exc:
        raise BridgeError(
            "BROWSER_UNAVAILABLE",
            "Cannot complete the Excel operation; check the local CDP browser and workbook access",
        ) from exc
