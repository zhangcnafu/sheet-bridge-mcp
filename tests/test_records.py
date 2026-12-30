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


def item(title="Existing", old="Todo"):
    return {"match": {"title": title}, "expected": {"status": old}, "values": {"status": "Done"}}


def test_filtered_projection_reads_narrow_ranges(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    original = JsonSheetSession.read_range
    reads = []

    def track(self, *coords):
        reads.append(coords)
        return original(self, *coords)

    monkeypatch.setattr(JsonSheetSession, "read_range", track)
    assert bridge.read_rows("demo", "tasks", {"status": "Done"})["rows"] == []
    assert reads[1:] == [(2, 2, 8, 2)]
    response = bridge.read_rows("demo", "tasks", {"status": "Todo"}, fields=["title"])
    assert reads[-2:] == [(2, 2, 8, 2), (2, 1, 2, 2)]
    assert response["rows"] == [{"row": 2, "values": {"title": "Existing"}}]
    assert not bridge.read_rows("demo", "tasks", {"status": "Todo", "owner": "No"})["rows"]


def test_scattered_matches_are_grouped_and_rechecked(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    book = bridge.settings.workbooks["demo"]
    book.sheets["tasks"].scan_end_row = 301
    with open(book.seed_file, "w", encoding="utf-8") as stream:
        json.dump(
            {
                "sheets": {
                    "Tasks": [["Title", "Status", "Owner"]]
                    + [[str(i), "Todo" if i % 10 == 0 else "Done", "Demo"] for i in range(300)]
                }
            },
            stream,
        )
    original = JsonSheetSession.read_range
    reads = []

    def change(self, *coords):
        reads.append(coords)
        cells = original(self, *coords)
        if coords == (2, 2, 257, 2):
            self.rows[1][1] = "Done"
        return cells

    monkeypatch.setattr(JsonSheetSession, "read_range", change)
    page = bridge.read_rows("demo", "tasks", {"status": "Todo"}, limit=10, fields=["title"])
    assert [r["values"]["title"] for r in page["rows"]] == [str(i) for i in range(10, 101, 10)]
    assert reads[1:] == [(2, 2, 257, 2), (2, 1, 252, 2)]
    assert page["next_row"] == 103


def test_batch_preview_partial_and_replay(bridge):
    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Done"}, "append")
    args = ("demo", "tasks", [item(), item("Other"), item("Missing")], "batch")
    preview = bridge.batch_update_records(*args, dry_run=True)
    assert preview["would_update"] == 1 and not bridge.journal.get("batch")
    assert bridge.read_rows("demo", "tasks")["rows"][0]["values"]["status"] == "Todo"
    result = bridge.batch_update_records(*args)
    assert not result["ok"] and not result["verified"]
    assert result["updated"] == result["conflicts"] == result["failed"] == 1
    assert [d["code"] for d in result["details"]] == ["VALUE_CONFLICT", "NOT_FOUND"]
    assert bridge.get_operation("batch")["status"] == "completed"
    assert bridge.batch_update_records(*args) == {**result, "replayed": True}
    with pytest.raises(BridgeError) as err:
        bridge.batch_update_records("demo", "tasks", [item()], "batch")
    assert err.value.code == "REQUEST_ID_REUSED"


@pytest.mark.parametrize(
    "updates",
    [
        [],
        [item()] * 101,
        [item(), item()],
        [item(), {}],
        [item(), {**item("Other"), "expected": {"owner": "Demo"}}],
        [{**item(), "values": {"title": "Replacement"}, "expected": {"title": "Existing"}}],
        [item(), {**item("Other"), "values": {"status": "bad"}}],
        [{**item(), "match": {"status": "Todo"}}],
    ],
)
def test_batch_invalid_plan_never_starts(bridge, updates):
    with pytest.raises(BridgeError):
        bridge.batch_update_records("demo", "tasks", updates, "bad")
    assert not bridge.journal.get("bad")
    assert bridge.read_rows("demo", "tasks")["rows"][0]["values"]["status"] == "Todo"


def test_batch_composite_key_duplicate_and_unchanged(bridge):
    book = bridge.settings.workbooks["demo"]
    book.sheets["tasks"].key_columns = ["title", "owner"]
    data = json.loads(open(book.seed_file, encoding="utf-8").read())
    data["sheets"]["Tasks"].extend([["Existing", "Done", "Demo"], ["Existing", "Done", "Other"]])
    with open(book.seed_file, "w", encoding="utf-8") as stream:
        json.dump(data, stream)
    items = [item(), item(old="Done")]
    for update, owner in zip(items, ["Demo", "Other"], strict=True):
        update["match"]["owner"] = owner
    result = bridge.batch_update_records("demo", "tasks", items, "dup")
    assert result["unchanged"] == 1 and result["updated"] == 0
    assert result["details"][0]["code"] == "MATCH_NOT_UNIQUE"


def test_batch_sort_after_scan(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "append")
    original = JsonSheetSession.read_range

    def reorder(self, *coords):
        cells = original(self, *coords)
        if coords == (2, 1, 8, 1):
            self.rows[1], self.rows[2] = self.rows[2], self.rows[1]
        return cells

    monkeypatch.setattr(JsonSheetSession, "read_range", reorder)
    result = bridge.batch_update_records("demo", "tasks", [item(), item("Other")], "sort")
    assert result["updated"] == 0 and result["conflicts"] == 2
    assert all(d["code"] == "ROW_CHANGED" for d in result["details"])


def test_batch_concurrent_requests(bridge):
    from concurrent.futures import ThreadPoolExecutor

    def update(i):
        return bridge.batch_update_records("demo", "tasks", [item()], f"race-{i}")

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(update, range(2)))
    assert sorted((r["updated"], r["conflicts"]) for r in results) == [(0, 1), (1, 0)]


@pytest.mark.parametrize("mode", ["external", "between", "readback"])
def test_batch_uncertain_blocks_replay(bridge, monkeypatch, mode):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    original = JsonSheetSession.write_cell

    def edit(self, row, column, value):
        original(self, row, column, value)
        if mode == "external":
            self.path.write_text("external edit", encoding="utf-8")
        elif mode == "between":
            original(self, row, 3, "changed")
        else:
            original(self, row, column, "unexpected")

    monkeypatch.setattr(JsonSheetSession, "write_cell", edit)
    update = item()
    if mode == "between":
        update["expected"]["owner"] = "Demo"
        update["values"]["owner"] = "New"
    for _ in range(2):
        with pytest.raises(BridgeError) as err:
            bridge.batch_update_records("demo", "tasks", [update], "uncertain")
        assert err.value.code == "OPERATION_UNCERTAIN"
    log = bridge.get_operation("uncertain")
    assert log["status"] == "uncertain"
    assert log["result"]["attempted_rows"] == [2]
    assert log["result"]["cause"] == ("READBACK_FAILED" if mode == "readback" else "ROW_CHANGED")
    if mode == "external":
        with open(bridge.settings.workbooks["demo"].data_file, encoding="utf-8") as stream:
            assert stream.read() == "external edit"


def test_batch_preview_groups_reads_and_detects_moved_rows(bridge, monkeypatch):
    from sheet_bridge.adapters.local_json import JsonSheetSession

    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "append")
    original = JsonSheetSession.read_range
    reads = []

    def move(self, *coords):
        reads.append(coords)
        if coords == (2, 1, 3, 2):
            self.rows[1], self.rows[2] = self.rows[2], self.rows[1]
        return original(self, *coords)

    monkeypatch.setattr(JsonSheetSession, "read_range", move)
    preview = bridge.batch_update_records(
        "demo", "tasks", [item("Other"), item()], "moved", dry_run=True
    )
    assert preview["would_update"] == 0
    assert [d["code"] for d in preview["details"]] == ["ROW_CHANGED"] * 2
    assert len(reads) == 4 and reads[2] == (2, 1, 3, 2)
    assert bridge.journal.get("moved") is None


def test_filtered_writes_preview_scope_guard_and_replay(bridge):
    bridge.append_record("demo", "tasks", {"title": "Other", "status": "Todo"}, "append")
    opts = dict(filters={"status": "Todo"}, values={"status": "Done"}, request_id="filter")

    def run(**extra):
        return bridge.batch_update_records("demo", "tasks", **opts, **extra)

    with pytest.raises(BridgeError) as err:
        run(max_records=1)
    assert err.value.code == "BATCH_LIMIT_EXCEEDED" and not bridge.journal.get("filter")
    assert run(dry_run=True)["would_update"] == 2
    assert not bridge.journal.get("filter")
    result = run()
    assert result["updated"] == 2 and result["verified"]
    assert run() == {**result, "replayed": True}
    opts["request_id"] = "again"
    assert run()["updated"] == 0
    assert not bridge.read_rows("demo", "tasks", {"status": "Todo"})["rows"]


@pytest.mark.parametrize(
    "extra",
    [
        {"filters": {}},
        {"filters": {"owner": " "}},
        {"values": {"title": "Renamed"}},
        {"updates": [item()]},
        {"max_records": 501},
        {"max_records": False},
    ],
)
def test_invalid_condition_is_not_a_write(bridge, extra):
    args = {"filters": {"status": "Todo"}, "values": {"status": "Done"}, **extra}
    with pytest.raises(BridgeError):
        bridge.batch_update_records("demo", "tasks", request_id="bad", **args)
    assert not bridge.journal.get("bad")


def test_filtered_skip_duplicate_outside_filter(bridge):
    path = bridge.settings.workbooks["demo"].seed_file
    with open(path, encoding="utf8") as file:
        data = json.load(file)
    data["sheets"]["Tasks"].append(["Existing", "Done", "Another"])
    with open(path, "w", encoding="utf8") as file:
        json.dump(data, file)
    result = bridge.batch_update_records(
        "demo", "tasks", request_id="dup", filters={"status": "Todo"}, values={"status": "Done"}
    )
    assert result["updated"] == 0 and result["details"][0]["code"] == "MATCH_NOT_UNIQUE"
