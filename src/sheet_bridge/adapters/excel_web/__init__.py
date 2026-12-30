"""Excel Online via a dedicated browser. Only the owning thread touches Playwright."""

from .browser import BrowserManager

__all__ = ["BrowserManager"]
