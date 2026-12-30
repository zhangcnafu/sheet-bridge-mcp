import logging
import time
from concurrent.futures import Future
from contextlib import suppress
from pathlib import Path
from queue import Empty, Queue
from threading import Lock, Thread
from urllib.parse import urlsplit

from sheet_bridge.errors import BridgeError

from .session import ExcelWebSession
from .timing import timed


class BrowserManager:
    """One serialized worker per service; sync Playwright objects have thread affinity."""

    def __init__(self, settings, state_dir):
        self.options = settings
        self.profile = Path(settings.profile_dir) if settings.profile_dir else state_dir / "browser"
        self._jobs = Queue()
        self._lock = Lock()
        self._worker = None
        self._driver = None
        self._contexts = {}
        self._pages = {}
        self._loaded_urls = {}
        self._headers = {}
        self._indexes = {}

    def run(self, workbook, title, operation):
        return self._submit(workbook, title, operation).result()

    def prewarm(self, workbook, title=None, operation=None):
        """Queue an optional sheet preload without blocking MCP startup."""

        def completed(future):
            if error := future.exception():
                logging.getLogger(__name__).warning(
                    "Prewarm failed: %s", getattr(error, "code", type(error).__name__)
                )

        future = self._submit(workbook, title, operation)
        future.add_done_callback(completed)
        return future

    def _submit(self, workbook, title, operation):
        future = Future()
        with self._lock:
            if self._worker is None:
                self._worker = Thread(target=self._serve, daemon=True, name="sheet-bridge-web")
                self._worker.start()
            self._jobs.put((future, workbook, title, operation))
        return future

    def close(self):
        with self._lock:
            if self._worker:
                self._jobs.put(None)
                self._worker.join()
                self._worker = None

    def _serve(self):
        while True:
            try:
                job = self._jobs.get(timeout=self.options.idle_timeout)
            except Empty:
                self._release()
                continue
            if job is None:
                self._release()
                return
            self._execute(*job)
            del job

    def _execute(self, future, workbook, title, operation):
        key = workbook.cdp_url, workbook.url
        stage = "open"
        page = None
        trace = self.options.log_timings
        try:
            with timed(trace, "page"):
                page = self._page(workbook)
            if operation is None:
                frame = (
                    page.frame_locator(workbook.frame_selector) if workbook.frame_selector else page
                )
                frame.locator("#FormulaBar-NameBox-input").wait_for(
                    state="visible", timeout=workbook.timeout("open")
                )
                future.set_result(None)
                return
            stage = "sheet"
            with timed(trace, stage):
                session = ExcelWebSession(page, workbook, title, trace=trace)
                session.header_cache = self._headers.setdefault(key, {})
                session.key_indexes = self._indexes.setdefault(key, {})
            stage = "operation"
            with timed(trace, stage):
                result = operation(session)
        except Exception as exc:
            if isinstance(exc, BridgeError):
                error = exc
            else:
                error = BridgeError("BROWSER_UNAVAILABLE", f"{stage} failed ({type(exc).__name__})")
                error.__cause__ = exc
            self._headers.pop(key, None)
            self._indexes.pop(key, None)
            if (
                page is None
                or page.is_closed()
                or error.code
                in {
                    "BROWSER_UNAVAILABLE",
                    "NAVIGATION_TIMEOUT",
                    "WORKBOOK_UNAVAILABLE",
                    "LOGIN_REQUIRED",
                    "OPERATION_UNCERTAIN",
                }
            ):
                self._discard(key)
            elif error.code in {
                "CELL_SELECTION_FAILED",
                "RANGE_UNAVAILABLE",
                "RANGE_TIMEOUT",
                "ROW_CHANGED",
                "FIND_INCOMPLETE",
                "SHEET_NOT_READY",
            }:
                with suppress(Exception):
                    page.keyboard.press("Escape")
            future.set_exception(error)
        else:
            future.set_result(result)
        finally:
            if not self.options.keep_alive:
                self._release()

    def _context(self, book):
        from playwright.sync_api import sync_playwright

        endpoint = book.cdp_url
        if self._driver is None:
            self._driver = sync_playwright().start()
        chromium = self._driver.chromium
        context = self._contexts.get(endpoint)
        if context is not None and (context.browser is None or context.browser.is_connected()):
            return context
        if endpoint:
            browser = chromium.connect_over_cdp(endpoint, timeout=book.timeout("open"))
            context = browser.contexts[0]
        else:
            path = self.options.executable_path
            context = chromium.launch_persistent_context(
                self.profile,
                channel=None if path else "chrome",
                executable_path=path,
                headless=self.options.headless,
                timeout=book.timeout("open"),
                args=["--no-first-run", "--disable-background-networking"],
            )
        context.on("close", lambda _: self._contexts.pop(endpoint, None))
        self._contexts[endpoint] = context
        return context

    def _page(self, book):
        key = book.cdp_url, book.url
        page = self._pages.get(key)
        if page and key in self._loaded_urls and not page.is_closed():
            # Local is_closed/url can lag while the sync driver is idle. A read-only
            # round trip drains CDP notifications before we reuse an external tab.
            with suppress(Exception):
                page.locator("html").wait_for(state="attached", timeout=book.timeout("sheet"))
                if not page.is_closed() and page.url == self._loaded_urls.get(key):
                    return page
        self._discard(key)
        with timed(self.options.log_timings, "connect"):
            page = self._context(book).new_page()
        self._pages[key] = page
        if self.options.log_timings:
            started = time.monotonic()

            def navigation(event, status):
                if event.is_navigation_request() and event.frame == page.main_frame:
                    target = (
                        "workbook"
                        if urlsplit(event.url).hostname == urlsplit(book.url).hostname
                        else "redirect"
                    )
                    logging.getLogger(__name__).warning(
                        "stage=navigation target=%s status=%s elapsed_ms=%.1f",
                        target,
                        status,
                        (time.monotonic() - started) * 1000,
                    )

            page.on("request", lambda req: navigation(req, "start"))
            page.on("response", lambda res: navigation(res.request, res.status))
            page.on("requestfailed", lambda req: navigation(req, "failed"))
        from playwright.sync_api import TimeoutError as BrowserTimeout

        try:
            with timed(self.options.log_timings, "navigate"):
                response = page.goto(book.url, wait_until="commit", timeout=book.timeout("open"))
        except BrowserTimeout as exc:
            raise BridgeError(
                "NAVIGATION_TIMEOUT", "Workbook did not respond before open timeout"
            ) from exc
        if response and response.status >= 400:
            raise BridgeError("WORKBOOK_UNAVAILABLE", f"Workbook returned HTTP {response.status}")
        page.on("crash", lambda _: self._loaded_urls.pop(key, None))

        def invalidate(frame):
            if self._pages.get(key) is page and (
                frame == page.main_frame or frame.parent_frame == page.main_frame
            ):
                self._headers.pop(key, None)
                self._indexes.pop(key, None)

        page.on("framenavigated", invalidate)
        if urlsplit(page.url).hostname != urlsplit(book.url).hostname:
            raise BridgeError("LOGIN_REQUIRED", "Check Microsoft sign-in in the dedicated profile")
        self._loaded_urls[key] = page.url
        return page

    def _discard(self, key):
        self._headers.pop(key, None)
        self._indexes.pop(key, None)
        self._loaded_urls.pop(key, None)
        page = self._pages.pop(key, None)
        if page:
            with suppress(Exception):
                page.close()

    def _release(self):
        for key in list(self._pages):
            self._discard(key)
        # External CDP sessions and their existing tabs belong to the user.
        if self._contexts.get(None):
            with suppress(Exception):
                self._contexts[None].close()
        self._contexts.clear()
        if self._driver:
            with suppress(Exception):
                self._driver.stop()
            self._driver = None
