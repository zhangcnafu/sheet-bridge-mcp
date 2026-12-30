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
