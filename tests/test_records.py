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
