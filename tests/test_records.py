import json

import pytest

from sheet_bridge.config import Settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.service import SheetBridge


@pytest.fixture
def bridge(tmp_path):
    seed = tmp_path / "seed.json"
    seed.write_text(
        json.dumps(
            {
                "sheets": {
                    "Tasks": [
                        ["Title", "Status", "Owner", "Unmapped"],
                        ["Existing", "Todo", "Demo", ""],
                    ]
                }
            }
        ),
        encoding="utf-8",
    )
    settings = Settings.model_validate(
        {
            "state_dir": str(tmp_path / "state"),
            "workbooks": {
                "demo": {
                    "title": "Demo",
                    "provider": "local_json",
                    "data_file": str(tmp_path / "data.json"),
                    "seed_file": str(seed),
                    "max_columns": 4,
                    "sheets": {
                        "tasks": {
                            "title": "Tasks",
                            "scan_end_row": 8,
                            "columns": {"title": "Title", "status": "Status", "owner": "Owner"},
                            "key_columns": ["title"],
                            "required_columns": ["status"],
                            "allowed_values": {"status": ["Todo", "Done"]},
                        }
                    },
                }
            },
        }
    )
    return SheetBridge(settings)


def test_repeated_request_survives_service_restart(bridge):
    args = ("demo", "tasks", {"title": "New", "status": "Todo"}, "append-new")
    first = bridge.append_record(*args)
    replay = SheetBridge(bridge.settings).append_record(*args)
    assert first["row"] == 3 and replay["replayed"]
    assert len(bridge.read_rows("demo", "tasks")["rows"]) == 2


def test_duplicate_new_request_is_rejected(bridge):
    with pytest.raises(BridgeError, match="already exists"):
        bridge.append_record("demo", "tasks", {"title": "Existing", "status": "Todo"}, "duplicate")


def test_dry_run_does_not_write_or_reserve_id(bridge):
    values = {"title": "Preview", "status": "Todo"}
    preview = bridge.append_record("demo", "tasks", values, "preview", True)
    assert preview["dry_run"] and bridge.journal.get("preview") is None
    assert len(bridge.read_rows("demo", "tasks")["rows"]) == 1
    assert bridge.append_record("demo", "tasks", values, "preview")["verified"]


def test_stale_update_preserves_existing_record(bridge):
    with pytest.raises(BridgeError) as error:
        bridge.update_record(
            "demo",
            "tasks",
            {"title": "Existing"},
            {"status": "Done"},
            "conflict",
            expected={"status": "Done"},
        )
    assert error.value.code == "VALUE_CONFLICT"
    assert bridge.read_rows("demo", "tasks")["rows"][0]["values"]["status"] == "Todo"


def test_update_cannot_create_duplicate_key(bridge):
    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "other")
    with pytest.raises(BridgeError) as error:
        bridge.update_record("demo", "tasks", {"title": "Other"}, {"title": "Existing"}, "rename")
    assert error.value.code == "DUPLICATE_RECORD"


def test_headers_must_match_before_writing(bridge):
    bridge.settings.workbooks["demo"].sheets["tasks"].columns["title"] = "Missing"
    with pytest.raises(BridgeError) as error:
        bridge.append_record("demo", "tasks", {"title": "New", "status": "Todo"}, "bad-header")
    assert error.value.code == "HEADER_MISMATCH"


def test_id_cannot_be_reused_for_another_payload(bridge):
    bridge.append_record("demo", "tasks", {"title": "New", "status": "Todo"}, "same")
    with pytest.raises(BridgeError) as error:
        bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "same")
    assert error.value.code == "REQUEST_ID_REUSED"


def test_unmapped_cells_prevent_reusing_occupied_row(bridge):
    seed = bridge.settings.workbooks["demo"].seed_file
    data = json.loads(open(seed, encoding="utf-8").read())
    data["sheets"]["Tasks"].append(["", "", "", "Keep me"])
    with open(seed, "w", encoding="utf-8") as stream:
        json.dump(data, stream)
    assert (
        bridge.append_record("demo", "tasks", {"title": "New", "status": "Todo"}, "safe")["row"]
        == 4
    )


def test_partial_write_requires_inspection(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    def fail_save(self):
        raise OSError("simulated interrupted save")

    monkeypatch.setattr(JsonSheetSession, "flush", fail_save)
    with pytest.raises(BridgeError) as error:
        bridge.append_record("demo", "tasks", {"title": "New", "status": "Todo"}, "interrupted")
    assert error.value.code == "OPERATION_UNCERTAIN"
    assert bridge.get_operation("interrupted")["status"] == "uncertain"
    with pytest.raises(BridgeError) as replay:
        bridge.append_record("demo", "tasks", {"title": "New", "status": "Todo"}, "interrupted")
    assert replay.value.code == "OPERATION_UNCERTAIN"


def test_projection_after_filter_preserves_pagination(bridge):
    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "add")
    first = bridge.read_rows("demo", "tasks", {"status": "Todo"}, limit=1, fields=["title"])
    assert first["rows"] == [{"row": 2, "values": {"title": "Existing"}}]
    rest = bridge.read_rows(
        "demo", "tasks", {"status": "Todo"}, start_row=first["next_row"], fields=["title", "owner"]
    )
    assert rest["rows"] == [{"row": 3, "values": {"title": "Other", "owner": ""}}]
    assert rest["next_row"] is None


@pytest.mark.parametrize("fields", [[], ["unknown"], ["title", "title"], "title", [1]])
def test_invalid_projection(bridge, fields):
    with pytest.raises(BridgeError) as error:
        bridge.read_rows("demo", "tasks", fields=fields)
    assert error.value.code == "INVALID_COLUMNS"


def test_matching_key_with_more_conditions_cannot_hide_duplicates(bridge):
    path = bridge.settings.workbooks["demo"].seed_file
    data = json.loads(open(path, encoding="utf-8").read())
    data["sheets"]["Tasks"].append(["Existing", "Done", "Someone", ""])
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)
    with pytest.raises(BridgeError) as error:
        bridge.update_record(
            "demo",
            "tasks",
            {"title": "Existing", "owner": "Demo"},
            {"status": "Done"},
            "must-not-update",
        )
    assert error.value.code == "MATCH_NOT_UNIQUE"


def test_composite_key_and_replay_without_browser_or_file(bridge):
    book = bridge.settings.workbooks["demo"]
    book.sheets["tasks"].key_columns = ["title", "owner"]
    bridge.append_record(
        "demo", "tasks", {"title": "Existing", "owner": "Two", "status": "Todo"}, "two"
    )
    args = ("demo", "tasks", {"title": "Existing", "owner": "Two"}, {"status": "Done"}, "u")
    assert bridge.update_record(*args)["row"] == 3
    book.data_file = book.seed_file = "invalid-path"
    assert bridge.update_record(*args)["replayed"]


def test_simultaneous_updates_only_one_can_match_original(bridge):
    from concurrent.futures import ThreadPoolExecutor

    def update(index):
        try:
            bridge.update_record(
                "demo",
                "tasks",
                {"title": "Existing"},
                {"status": "Done"},
                f"race-{index}",
                expected={"status": "Todo"},
            )
            return "success"
        except BridgeError as exc:
            return exc.code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(update, range(2))) == ["VALUE_CONFLICT", "success"]


def test_change_between_two_writes_does_not_overwrite_other_user(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    original = JsonSheetSession.write_cell
    calls = []

    def write(self, row, column, value):
        calls.append(column)
        original(self, row, column, value)
        original(self, row, 3, "Concurrent user")

    monkeypatch.setattr(JsonSheetSession, "write_cell", write)
    with pytest.raises(BridgeError) as error:
        bridge.update_record(
            "demo", "tasks", {"title": "Existing"}, {"status": "Done", "owner": "New"}, "between"
        )
    assert error.value.code == "OPERATION_UNCERTAIN"
    assert bridge.get_operation("between")["status"] == "uncertain"
    assert calls == [2]
