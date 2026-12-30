import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def cli(tmp_path, monkeypatch):
    monkeypatch.delenv("SHEET_BRIDGE_CONFIG", raising=False)
    # Use the example's relative paths inside a private directory, including its journal.
    (tmp_path / "config").mkdir()
    (tmp_path / "examples").mkdir()
    for name in ("config/local-json.example.toml", "examples/workbook.json"):
        shutil.copyfile(ROOT / name, tmp_path / name)

    def run(*args, code=0):
        result = subprocess.run(
            [sys.executable, "-m", "sheet_bridge.cli", *args],
            cwd=tmp_path,
            env={**os.environ, "PYTHONUTF8": "1"},
            capture_output=True,
            encoding="utf-8",
            timeout=20,
        )
        assert result.returncode == code, (result.stdout, result.stderr)
        return result.stdout

    return run


def test_check_and_call(cli):
    result = json.loads(cli("check"))
    assert result["ok"] and result["workbooks"][0]["id"] == "demo"
    listing = cli("--config", "config/local-json.example.toml", "call", "list_workbooks")
    assert json.loads(listing) == result
    args = json.dumps({"workbook_id": "demo", "sheet_id": "tasks"})
    rows = json.loads(cli("call", "read_rows", "--args", args))
    assert rows["rows"][0]["values"]["title"] == "Try SheetBridge"


def test_config_precedence(cli, monkeypatch):
    monkeypatch.setenv("SHEET_BRIDGE_CONFIG", "missing.toml")
    assert json.loads(cli("check", code=1))["error"]["code"] == "INVALID_CONFIG"
    assert json.loads(cli("--config", "config/local-json.example.toml", "check"))["ok"]


def test_args_file_takes_priority(cli, tmp_path):
    path = tmp_path / "input file.json"
    data = (ROOT / "examples/append-task.json").read_text(encoding="utf-8")
    path.write_text(data, encoding="utf-8-sig")
    result = json.loads(cli("call", "append_record", "--args", "{}", "--args-file", str(path)))
    assert result["verified"] and result["row"] == 3


def test_cli_errors_and_help(cli):
    assert "--args-file" in cli("--config", "missing.toml", "call", "-h")
    assert "serve" in cli("--help")
    cli("call", "unknown_tool", code=2)
    config = json.loads(cli("--config", "missing.toml", "check", code=1))
    assert config["error"]["code"] == "INVALID_CONFIG"
    args = json.loads(cli("call", "read_rows", "--args", "{", code=1))
    assert args["error"]["code"] == "INVALID_ARGUMENTS"


def test_documented_batch_example_and_partial_exit(cli):
    for tool, filename in [("append_record", "append-task"), ("update_record", "update-task")]:
        cli("call", tool, "--args-file", str(ROOT / f"examples/{filename}.json"))
    page = (ROOT / "docs/tools/batch-update-records.md").read_text(encoding="utf-8")
    samples = [json.loads(part.split("```")[0]) for part in page.split("```json")[1:]]
    args, conditional, expected = samples
    preview = json.loads(cli("call", "batch_update_records", "--args", json.dumps(conditional)))
    assert preview["dry_run"] and preview["would_update"] == 1

    def batch(code=0):
        return json.loads(
            cli("call", "batch_update_records", "--args", json.dumps(args), code=code)
        )

    assert batch()["would_update"] == 2
    args["dry_run"] = False
    assert batch() == expected
    assert batch()["replayed"]
    args["request_id"] = "changed"
    args["updates"][1]["expected"]["owner"] = "Reviewer"
    args["updates"][1]["values"]["owner"] = "Other"
    partial = batch(code=1)
    assert partial["updated"] == partial["conflicts"] == 1
