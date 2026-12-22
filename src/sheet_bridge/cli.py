import argparse
import json
import logging
import sys

from sheet_bridge.config import load_settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.service import SheetBridge


def main():
    parser = argparse.ArgumentParser(description="SheetBridge MCP server and local tool runner")
    parser.add_argument("--config", help="Workbook TOML file; defaults to SHEET_BRIDGE_CONFIG")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("serve", help="Start the MCP server over stdio")
    commands.add_parser("check", help="Validate configuration without opening a browser")
    call = commands.add_parser("call", help="Call one tool using a JSON argument object")
    call.add_argument(
        "tool",
        choices=[
            "list_workbooks",
            "inspect_workbook",
            "read_rows",
            "append_record",
            "update_record",
            "get_operation",
        ],
    )
    call.add_argument("--args", default="{}", help="Tool arguments as JSON")
    call.add_argument("--args-file", help="UTF-8 JSON argument file, useful in PowerShell")
    args = parser.parse_args()
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    try:
        settings = load_settings(args.config)
        bridge = SheetBridge(settings)
        if args.command == "serve":
            from sheet_bridge.server import create_server

            create_server(bridge).run(transport="stdio")
            return
        if args.command == "check":
            result = bridge.list_workbooks()
        else:
            if args.args_file:
                from pathlib import Path

                arguments = json.loads(Path(args.args_file).read_text(encoding="utf-8-sig"))
            else:
                arguments = json.loads(args.args)
            result = getattr(bridge, args.tool)(**arguments)
    except BridgeError as exc:
        result = exc.result()
    except (ValueError, TypeError, OSError) as exc:
        result = {"ok": False, "error": {"code": "INVALID_ARGUMENTS", "message": str(exc)}}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
