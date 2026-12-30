"""Exercise the Excel cache lifecycle without launching or contacting a browser."""

from concurrent.futures import Future

import pytest
from pydantic import ValidationError

from sheet_bridge.config import Settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.service import SheetBridge


class TestGrid:
    __test__ = False
    is_excel = True
    trace = False

    def __init__(self, workbook):
        self.workbook = workbook
        self.header_cache = {}
        self.key_indexes = {}
        self.rows = [["Key", "Status"], ["a", "old"], ["b", "old"], ["c", "old"], ["d", "old"]]
        self.writes = []
        self.header_reads = 0

    def run(self, book, title, fn):
        assert book is self.workbook and title == "Grid"
        self.reused_headers = False
        return fn(self)

    def prewarm(self, *args):
        future = Future()
        future.set_result(self.run(*args))
        return future

    def read_range(self, top, left, bottom, right):
        if top == 1:
            self.header_reads += 1
        return [row[left - 1 : right] for row in self.rows[top - 1 : bottom]]

    def write_cell(self, row, column, value):
        self.writes.append(row)
        self.rows[row - 1][column - 1] = value

    def fill_column(self, top, bottom, column, previous, value):
        assert self.rows[top - 1][column - 1] == previous
        for row in range(top, bottom + 1):
            self.write_cell(row, column, value)

    def flush(self):
        pass


@pytest.fixture
def warm(tmp_path):
    settings = Settings.model_validate(
        {
            "state_dir": str(tmp_path),
            "workbooks": {
                "w": {
                    "title": "Test",
                    "provider": "excel_web",
                    "url": "https://example.invalid",
                    "max_columns": 2,
                    "prewarm": True,
                    "prewarm_sheets": ["s"],
                    "sheets": {
                        "s": {
                            "title": "Grid",
                            "scan_end_row": 5,
                            "columns": {"key": "Key", "status": "Status"},
                            "key_columns": ["key"],
                        }
                    },
                }
            },
        }
    )
    svc = SheetBridge(settings)
    grid = TestGrid(settings.workbooks["w"])
    svc.browser = grid
    svc.prewarm()[0].result()
    assert grid.key_indexes and grid.header_reads == 1
    return svc, grid


def execute(svc, keys="ab", request="test"):
    updates = [
        {"match": {"key": k}, "expected": {"status": "old"}, "values": {"status": "new"}}
        for k in keys
    ]
    return svc.batch_update_records("w", "s", updates, request)


def test_warm_batch_reuses_index_and_one_live_header(warm):
    svc, grid = warm
    initial = next(iter(grid.key_indexes.values()))
    assert execute(svc)["verified"]
    assert next(iter(grid.key_indexes.values())) is initial
    assert grid.header_reads == 2
    assert grid.writes == [2, 3]
    assert execute(svc)["replayed"] and grid.header_reads == 2


def test_sort_and_insert_rebuild_cached_positions(warm):
    svc, grid = warm
    grid.rows[1:] = [["added", "old"], ["c", "old"], ["b", "old"], ["a", "old"]]
    assert execute(svc)["updated"] == 2
    assert grid.writes == [4, 5]
    assert next(iter(grid.key_indexes.values())).positions[("a",)] == [5]


def test_duplicate_at_new_position_skipped_even_if_old_position_matches(warm):
    svc, grid = warm
    grid.rows[4] = ["a", "new"]
    result = execute(svc)
    assert result["details"] == [{"match": {"key": "a"}, "code": "MATCH_NOT_UNIQUE"}]
    assert grid.writes == [3]


def test_missing_key_and_stale_status(warm):
    svc, grid = warm
    grid.rows[1] = ["", ""]
    grid.rows[2][1] = "other"
    result = execute(svc)
    assert [d["code"] for d in result["details"]] == ["NOT_FOUND", "VALUE_CONFLICT"]
    assert not grid.writes


def test_other_editor_changes_middle_row_after_lookup(warm, monkeypatch):
    svc, grid = warm
    read = grid.read_range

    def change(*args):
        values = read(*args)
        if args == (2, 1, 5, 1):
            grid.rows[2][1] = "other"
        return values

    monkeypatch.setattr(grid, "read_range", change)
    result = execute(svc, "abcd")
    assert result["updated"] == 3 and result["conflicts"] == 1
    assert grid.writes == [2, 4, 5] and grid.rows[2][1] == "other"


def test_live_guard_blocks_moved_header(warm):
    svc, grid = warm
    grid.rows[0].reverse()
    with pytest.raises(BridgeError) as exc:
        execute(svc)
    assert exc.value.code == "OPERATION_UNCERTAIN"
    assert svc.get_operation("test")["result"]["cause"] == "HEADER_MISMATCH"
    assert not grid.writes


def test_sort_after_fill_detected_without_resubmitting(warm, monkeypatch):
    svc, grid = warm

    def swap():
        grid.rows[1], grid.rows[2] = grid.rows[2], grid.rows[1]

    monkeypatch.setattr(grid, "flush", swap)
    for _ in range(2):
        with pytest.raises(BridgeError) as exc:
            execute(svc)
        assert exc.value.code == "OPERATION_UNCERTAIN"
    assert grid.writes == [2, 3]
    assert svc.get_operation("test")["result"]["cause"] == "READBACK_FAILED"


def test_expiry_and_disable(warm):
    svc, grid = warm
    first = next(iter(grid.key_indexes.values()))
    first.expires = 0
    assert execute(svc)["verified"]
    assert first is not next(iter(grid.key_indexes.values()))
    grid.workbook.index_cache_seconds = 0
    grid.workbook.header_cache_seconds = 0
    grid.key_indexes.clear()
    assert execute(svc, "cd", "second")["verified"]
    assert not grid.key_indexes


@pytest.mark.parametrize("sheets", [["missing"], ["s", "s"]])
def test_invalid_prewarm_config(warm, sheets):
    svc, _ = warm
    data = svc.settings.model_dump()
    data["workbooks"]["w"]["prewarm_sheets"] = sheets
    with pytest.raises(ValidationError):
        Settings.model_validate(data)
