"""Exercise the real Scrapling adapter against a disposable local Excel-control fixture.

This does not sign in to Microsoft or modify any online workbook.
"""

import argparse
import json
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from sheet_bridge.config import Settings
from sheet_bridge.service import SheetBridge


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--browser", default=r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    )
    parser.add_argument("--port", type=int, default=9333)
    args = parser.parse_args()
    fixture = Path(__file__).resolve().parents[1] / "tests/fixtures/excel-editor.html"

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            data = (
                fixture.read_bytes()
                if self.path == "/editor"
                else (
                    b'<!doctype html><iframe id="WacFrame_Excel_0" src="/editor" '
                    b'style="width:100%;height:95vh"></iframe>'
                )
            )
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args):
            pass

    web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=web.serve_forever, daemon=True).start()
    cdp = f"http://127.0.0.1:{args.port}"
    try:
        urllib.request.urlopen(cdp + "/json/version", timeout=1)
    except OSError:
        pass
    else:
        web.shutdown()
        raise SystemExit("Port is already in use; select a different --port")
    with tempfile.TemporaryDirectory(prefix="sheet-bridge-browser-") as temporary:
        root = Path(temporary)
        process = subprocess.Popen(
            [
                args.browser,
                "--headless=new",
                "--remote-debugging-address=127.0.0.1",
                f"--remote-debugging-port={args.port}",
                f"--user-data-dir={root / 'browser'}",
                "--no-first-run",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            for _ in range(80):
                try:
                    with urllib.request.urlopen(cdp + "/json/version", timeout=1):
                        break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("Dedicated browser did not start")
            settings = Settings.model_validate(
                {
                    "state_dir": str(root / "state"),
                    "workbooks": {
                        "browser_demo": {
                            "title": "Browser fixture",
                            "provider": "excel_web",
                            "url": f"http://127.0.0.1:{web.server_port}/",
                            "cdp_url": cdp,
                            "max_columns": 4,
                            "sheets": {
                                "tasks": {
                                    "title": "Tasks",
                                    "scan_end_row": 6,
                                    "columns": {
                                        "title": "Title",
                                        "status": "Status",
                                        "owner": "Owner",
                                        "note": "Note",
                                    },
                                    "key_columns": ["title"],
                                }
                            },
                        }
                    },
                }
            )
            bridge = SheetBridge(settings)
            structure = bridge.inspect_workbook("browser_demo", "tasks")
            created = bridge.append_record(
                "browser_demo",
                "tasks",
                {"title": "Browser record", "status": "Todo", "note": "中文备注"},
                "browser-append",
            )
            updated = bridge.update_record(
                "browser_demo",
                "tasks",
                {"title": "Browser record"},
                {"status": "Done"},
                "browser-update",
                expected={"status": "Todo"},
            )
            result = bridge.read_rows("browser_demo", "tasks", {"title": "Browser record"})
            assert created["verified"] and updated["verified"]
            assert result["rows"][0]["values"]["status"] == "Done"
            assert result["rows"][0]["values"]["note"] == "中文备注"
            print(
                json.dumps(
                    {
                        "columns": structure["columns"],
                        "created": created,
                        "updated": updated,
                        "readback": result,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        finally:
            process.terminate()
            process.wait(timeout=10)
            web.shutdown()
            time.sleep(0.5)


if __name__ == "__main__":
    main()
