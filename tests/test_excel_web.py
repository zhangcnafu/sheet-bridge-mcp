from pathlib import Path

import pytest

from sheet_bridge.adapters.excel_web.reader import parse_range, result_rows
from sheet_bridge.config import load_settings
from sheet_bridge.errors import BridgeError


def test_quoted_cells_and_trailing_blanks():
    text = 'x\t"line 1\r\nline 2"\t\r\n"say ""hi"""\t"a\tb"\t\r\n'
    assert parse_range(text, 2, 3) == [
        ["x", "line 1\nline 2", ""],
        ['say "hi"', "a\tb", ""],
    ]


@pytest.mark.parametrize("text", [None, "", "only one field", "A\tB\nC", '"incomplete'])
def test_incomplete_range_fails_closed(text):
    with pytest.raises(BridgeError) as exc:
        parse_range(text, 2, 2)
    assert exc.value.code == "RANGE_UNAVAILABLE"


def test_complete_find_results_require_exact_column_range_and_text():
    text = "找到的结果(4)\nSD\nD141\nkey\nSD\nD2\nkey\nSD\nD80\nkey-long\nSD\nE70\nkey"
    assert result_rows(text, "SD", 4, "key", 3, 200) == [141]
    with pytest.raises(BridgeError) as exc:
        result_rows(text.replace("(4)", "(5)"), "SD", 4, "key", 3, 200)
    assert exc.value.code == "FIND_INCOMPLETE"


def test_browser_defaults_and_example():
    template = Path(__file__).resolve().parents[1] / "config/excel-web.example.toml"
    config = load_settings(template)
    assert config.browser.headless and config.browser.keep_alive
    assert config.browser.idle_timeout == 1800
    assert not config.workbooks["release"].cdp_url
    assert config.workbooks["release"].sheets["sd"].dropdown_columns == ["status"]


def test_find_block_handles_sparse_cells_and_order():
    from sheet_bridge.adapters.excel_web.reader import range_grid

    data = [["Sheet", "E5", "last"], ["Sheet", "D4", "first"]]
    assert range_grid(data, 2, "Sheet", 4, 4, 5, 5) == [["first", ""], ["", "last"]]


@pytest.mark.parametrize(
    "entries,count",
    [
        (None, 2),
        ([["Sheet", "D4", "value"]], 2),
        ([["Different", "D4", "value"]], 1),
        ([["Sheet", "D4", "a"], ["Sheet", "D4", "b"]], 2),
        ([["Sheet", "D6", "value"]], 1),
        ([["Sheet", "C4", "value"]], 1),
    ],
)
def test_find_block_rejects_incomplete_or_wrong_selection(entries, count):
    from sheet_bridge.adapters.excel_web.reader import range_grid

    with pytest.raises(BridgeError) as err:
        range_grid(entries, count, "Sheet", 4, 4, 5, 5)
    assert err.value.code == "FIND_INCOMPLETE"


def test_timeout_budget_with_old_config():
    template = Path(__file__).resolve().parents[1] / "config/excel-web.example.toml"
    book = load_settings(template).workbooks["release"]
    assert book.timeout("select") == 2000
    assert book.timeout("sheet") == 3000
    book.timeout_ms = 1500
    assert book.timeout("save") == 1500
    assert book.timeout("open") == 1500
