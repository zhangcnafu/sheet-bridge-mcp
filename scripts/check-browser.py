"""Verify the web adapter on an isolated, generated 200-row workbook. No online URLs."""

import argparse
import asyncio
import json
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from mcp import Client
from playwright.sync_api import sync_playwright

from sheet_bridge.config import Settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.server import create_server
from sheet_bridge.service import SheetBridge


async def check_mcp(bridge):
    async with Client(create_server(bridge)) as client:
        args = {"workbook_id": "demo", "sheet_id": "tasks", "limit": 100}
        response = await client.call_tool("read_rows", args)
        first = response.structured_content
        assert first["next_row"] == 102 and len(first["rows"]) == 100
        args["start_row"] = first["next_row"]
        second = (await client.call_tool("read_rows", args)).structured_content
        assert len(second["rows"]) == 100 and second["rows"][39]["values"]["status"] == "Done"
        args.pop("start_row")
        args["fields"] = ["status"]
        limited = (await client.call_tool("read_rows", args)).structured_content
        assert limited["rows"][0]["values"] == {"status": "Todo"}

        def size(result):
            return len(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode())

        assert size(limited) < size(first)
        print("100 rows JSON bytes (all/status):", size(first), size(limited))


def check_external_browser(settings):
    # Create a separate test browser on a random port, never attach to a user's Chrome.
    profile = Path(settings.state_dir) / "external"
    with sync_playwright() as driver:
        executable = settings.browser.executable_path
        context = driver.chromium.launch_persistent_context(
            profile,
            channel=None if executable else "chrome",
            executable_path=executable,
            headless=True,
            args=["--remote-debugging-port=0", "--remote-debugging-address=127.0.0.1"],
        )
        try:
            port = int((profile / "DevToolsActivePort").read_text().splitlines()[0])
            settings.workbooks["demo"].cdp_url = f"http://127.0.0.1:{port}"
            settings.browser.keep_alive = True
            settings.browser.idle_timeout = 60
            other = context.new_page()
            other.set_content("<title>Other tab</title>")
            service = SheetBridge(settings)
            try:
                service.inspect_workbook("demo", "tasks")
                other.wait_for_timeout(100)
                page = next(p for p in context.pages if p.url == settings.workbooks["demo"].url)
                page.close()
                service.inspect_workbook("demo", "tasks")
            finally:
                service.close()
            assert other.title() == "Other tab"
            assert not any(p.url == settings.workbooks["demo"].url for p in context.pages)
            print("CDP: reopened closed page and preserved unrelated tab")
        finally:
            context.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", default=None)
    args = parser.parse_args()
    fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/excel-editor.html"
    loads = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/editor"):
                data = fixture.read_bytes()
            elif self.path in ("/", "/native", "/selection"):
                loads.append(self.path)
                src = "/editor?" + self.path[1:]
                data = f'<iframe id="WacFrame_Excel_0" src="{src}"></iframe>'.encode()
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    with (
        ThreadingHTTPServer(("127.0.0.1", 0), Handler) as web,
        tempfile.TemporaryDirectory(prefix="sheet-bridge-browser-") as temporary,
    ):
        threading.Thread(target=web.serve_forever, daemon=True).start()
        settings = Settings.model_validate(
            {
                "state_dir": temporary,
                "browser": {"headless": True, "executable_path": args.browser},
                "workbooks": {
                    "demo": {
                        "title": "Test only",
                        "provider": "excel_web",
                        "url": f"http://127.0.0.1:{web.server_port}/",
                        "max_columns": 4,
                        "timeout_ms": 5000,
                        "sheets": {
                            "tasks": {
                                "title": "Tasks",
                                "scan_end_row": 205,
                                "columns": {
                                    "title": "Title",
                                    "status": "Status",
                                    "owner": "Owner",
                                    "note": "Note",
                                },
                                "key_columns": ["title"],
                                "allowed_values": {"status": ["Todo", "Done"]},
                                "dropdown_columns": ["status"],
                            }
                        },
                    }
                },
            }
        )
        bridge = SheetBridge(settings)

        def measure(label, method, *args, **kw):
            begin = time.perf_counter()
            result = method("demo", "tasks", *args, **kw)
            print(f"{label}: {time.perf_counter() - begin:.3f}s", flush=True)
            return result

        try:

            def header_reads():
                return bridge.browser.run(
                    settings.workbooks["demo"],
                    "Tasks",
                    lambda s: s.name_box.evaluate("el => el.ownerDocument.defaultView.headerReads"),
                )

            bridge.browser.prewarm(settings.workbooks["demo"]).result(timeout=30)
            measure("prewarmed inspect", bridge.inspect_workbook)
            assert header_reads() == 1
            match = {"title": "Task 140"}
            found = measure("warm lookup", bridge.read_rows, match, fields=["status"])
            assert found["rows"] == [{"row": 141, "values": {"status": "Todo"}}]
            assert header_reads() == 1  # A warm read can reuse validated column positions.
            updated = measure(
                "verified update",
                bridge.update_record,
                match,
                {"status": "Done"},
                "test-update",
                expected={"status": "Todo"},
            )
            assert updated["verified"]
            assert header_reads() == 2  # Writes must always read live headers.
            try:
                bridge.update_record(
                    "demo",
                    "tasks",
                    match,
                    {"status": "Todo"},
                    "conflict",
                    expected={"status": "Todo"},
                )
            except BridgeError as error:
                assert error.code == "VALUE_CONFLICT"
            else:
                raise AssertionError("stale value accepted")
            created = measure(
                "verified append",
                bridge.append_record,
                {"title": "New", "status": "Done", "note": "中文备注"},
                "test-append",
            )
            assert created["row"] == 202 and created["verified"]
            assert len(loads) == 1, loads
            print("5 operations, 1 page load")
            start = time.perf_counter()
            asyncio.run(check_mcp(bridge))
            print(f"Three MCP reads: {time.perf_counter() - start:.3f}s")
            pending = bridge.read_rows(
                "demo", "tasks", {"status": "Done"}, fields=["title", "status"]
            )
            assert [r["row"] for r in pending["rows"]] == [141, 202]
            batch = measure(
                "batch with conflict",
                bridge.batch_update_records,
                [
                    {
                        "match": {"title": title},
                        "expected": {"status": "Done"},
                        "values": {"status": "Todo"},
                    }
                    for title in ("Task 140", "Task 2", "New")
                ],
                "test-batch",
            )
            assert batch["updated"] == 2 and batch["conflicts"] == 1
            assert batch["details"][0]["match"] == {"title": "Task 2"}
            assert not bridge.read_rows("demo", "tasks", {"status": "Done"})["rows"]
            assert loads == ["/"]
            settings.browser.idle_timeout = 1
            settings.workbooks["demo"].url += "native"
            result = measure("native find fallback", bridge.read_rows, match)
            assert result["rows"][0]["values"]["status"] == "Todo"
            assert len(loads) == 2
            time.sleep(2)
            measure("reload after idle", bridge.inspect_workbook)
            assert loads == ["/", "/native", "/native"]
            settings.browser.keep_alive = False
            measure("last use", bridge.inspect_workbook)
            measure("reuse disabled", bridge.inspect_workbook)
            assert len(loads) == 4
            settings.browser.keep_alive = True
            settings.browser.idle_timeout = 60
            settings.workbooks["demo"].url = f"http://127.0.0.1:{web.server_port}/selection"
            result = measure(
                "selected-range find",
                bridge.read_rows,
                {"title": "Task 14"},
                fields=["title", "status"],
            )
            assert result["rows"] == [{"row": 15, "values": {"title": "Task 14", "status": "Todo"}}]
            assert not bridge.read_rows("demo", "tasks", {"title": "Missing"})["rows"]
            changed = measure(
                "selected-range update",
                bridge.update_record,
                {"title": "Task 14"},
                {"status": "Done"},
                "selected-update",
                expected={"status": "Todo"},
            )
            assert changed["verified"] and loads.count("/selection") == 1
            items = [
                {
                    "match": {"title": "Task " + str(i)},
                    "expected": {"status": "Todo"},
                    "values": {"status": "Done"},
                }
                for i in range(10, 19)
            ]
            result = measure("split fill", bridge.batch_update_records, items, "split-fill")
            assert result["updated"] == 8 and result["conflicts"] == 1
            assert result["details"][0]["match"] == {"title": "Task 14"}
            assert (
                bridge.browser.run(
                    settings.workbooks["demo"],
                    "Tasks",
                    lambda s: s.name_box.evaluate("el=>el.ownerDocument.defaultView.fills"),
                )
                == 2
            )
            rows = bridge.read_rows("demo", "tasks", {"status": "Done"}, fields=["title"])
            assert [r["row"] for r in rows["rows"]] == list(range(11, 20))
            result = measure(
                "conditional fill",
                bridge.batch_update_records,
                filters={"status": "Done"},
                values={"status": "Todo"},
                request_id="by-status",
            )
            assert result["verified"] and result["updated"] == 9
            tasks = settings.workbooks["demo"].sheets["tasks"]
            tasks.scan_end_row = 20
            result = measure(
                "two columns",
                bridge.batch_update_records,
                filters={"status": "Todo", "owner": "Demo"},
                values={"status": "Done", "owner": "Test"},
                request_id="two-columns",
            )
            assert result["verified"] and result["updated"] == 19
            assert (
                bridge.browser.run(
                    settings.workbooks["demo"],
                    "Tasks",
                    lambda s: s.name_box.evaluate("el=>el.ownerDocument.defaultView.fills"),
                )
                == 5
            )
            tasks.scan_end_row = 205
            assert len(bridge.read_rows("demo", "tasks", {"owner": "Test"})["rows"]) == 19
            bridge.close()
            check_external_browser(settings)
        finally:
            bridge.close()
            web.shutdown()


if __name__ == "__main__":
    main()
