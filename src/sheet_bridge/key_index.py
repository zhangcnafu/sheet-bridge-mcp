"""Page-local key positions. A cached hit alone never authorizes a write."""

import time
from dataclasses import dataclass

from .adapters.excel_web.timing import timed


@dataclass
class KeyIndex:
    expires: float
    keys: tuple
    positions: dict


def locate_keys(service, session, profile, columns, plans=None):
    """Warm or validate the full key projection without caching mutable fields."""
    first, last = profile.data_start_row, profile.scan_end_row
    coords = tuple(columns[k] for k in profile.key_columns)
    left, right = min(coords), max(coords)
    signature = (profile.title, first, last, tuple(profile.key_columns), coords)
    cache = session.key_indexes
    cached = cache.get(signature)
    trace = session.trace
    ttl = session.workbook.index_cache_seconds
    if cached and (not ttl or time.monotonic() >= cached.expires):
        cached = None
        cache.pop(signature, None)

    # Excel Online does not expose a trustworthy revision through this UI.
    # Checking only the old positions would miss duplicates added elsewhere.
    with timed(trace, "index_validate" if cached else "index_scan"):
        current = tuple(
            tuple(cells[c - left] for c in coords)
            for _, cells in service._blocks(session, first, last, left, right)
        )
    if cached and current == cached.keys:
        with timed(trace, "index_hit"):
            positions = cached.positions
    else:
        with timed(trace, "index_rebuild"):
            positions = {}
            for number, key in enumerate(current, first):
                if all(key):
                    # Two matches suffice to reject an ambiguous key.
                    rows = positions.setdefault(key, [])
                    if len(rows) < 2:
                        rows.append(number)
            if ttl:
                cache[signature] = KeyIndex(time.monotonic() + ttl, current, positions)
    if plans is not None:
        return {key: list(positions.get(key, ())) for key in plans}
