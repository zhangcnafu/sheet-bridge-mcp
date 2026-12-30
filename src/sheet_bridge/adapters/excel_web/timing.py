"""Only log stage names and durations. Never include URLs, sheet contents or selectors."""

import logging
import time
from contextlib import contextmanager

from sheet_bridge.errors import BridgeError

log = logging.getLogger(__name__)


@contextmanager
def timed(enabled, stage):
    if not enabled:
        yield
        return
    start = time.monotonic()
    status = "ok"
    try:
        yield
    except Exception as exc:
        status = exc.code if isinstance(exc, BridgeError) else type(exc).__name__
        raise
    finally:
        log.warning(
            "stage=%s elapsed_ms=%.1f status=%s", stage, (time.monotonic() - start) * 1000, status
        )
