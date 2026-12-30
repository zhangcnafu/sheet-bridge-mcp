from concurrent.futures import Future
from contextlib import suppress
from queue import Empty, Queue
from threading import Lock, Thread
from urllib.parse import urlsplit

from sheet_bridge.errors import BridgeError

from .session import ExcelWebSession


class BrowserManager:
    """One serialized worker per service; sync Playwright objects have thread affinity."""

    def __init__(self, settings, state_dir):
        self.options = settings
        self.profile = state_dir / "browser"
        self._jobs = Queue()
        self._lock = Lock()
        self._worker = None
        self._driver = None
        self._contexts = {}
        self._pages = {}
        self._loaded_urls = {}

    def run(self, workbook, title, operation):
        future = Future()
        with self._lock:
            if self._worker is None:
                self._worker = Thread(target=self._serve, daemon=True, name="sheet-bridge-web")
                self._worker.start()
            self._jobs.put((future, workbook, title, operation))
        return future.result()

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
        try:
            page = self._page(workbook)
            session = ExcelWebSession(page, workbook, title)
            result = operation(session)
        except Exception as exc:
            if isinstance(exc, BridgeError):
                error = exc
            else:
                error = BridgeError("BROWSER_UNAVAILABLE", "Check browser and workbook access")
            if error.code in {
                "BROWSER_UNAVAILABLE",
                "LOGIN_REQUIRED",
                "LOGIN_OR_LAYOUT_REQUIRED",
                "OPERATION_UNCERTAIN",
                "CELL_SELECTION_FAILED",
                "RANGE_UNAVAILABLE",
            }:
                self._discard((workbook.cdp_url, workbook.url))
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
            browser = chromium.connect_over_cdp(endpoint, timeout=book.timeout_ms)
            context = browser.contexts[0]
        else:
            path = self.options.executable_path
            context = chromium.launch_persistent_context(
                self.profile,
                channel=None if path else "chrome",
                executable_path=path,
                headless=self.options.headless,
                timeout=book.timeout_ms,
                args=["--no-first-run", "--disable-background-networking"],
            )
        context.on("close", lambda _: self._contexts.pop(endpoint, None))
        self._contexts[endpoint] = context
        return context

    def _page(self, book):
        key = book.cdp_url, book.url
        page = self._pages.get(key)
        if page and not page.is_closed():
            # Local is_closed/url can lag while the sync driver is idle. A read-only
            # round trip drains CDP notifications before we reuse an external tab.
            with suppress(Exception):
                page.title()
                if not page.is_closed() and page.url == self._loaded_urls.get(key):
                    return page
        self._discard(key)
        page = self._context(book).new_page()
        self._pages[key] = page
        page.goto(book.url, wait_until="domcontentloaded", timeout=book.timeout_ms)
        if urlsplit(page.url).hostname != urlsplit(book.url).hostname:
            raise BridgeError("LOGIN_REQUIRED", "Check Microsoft sign-in in the dedicated profile")
        self._loaded_urls[key] = page.url
        return page

    def _discard(self, key):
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
