"""Check public tool schemas over both in-memory and actual stdio transports."""

import asyncio
import shutil
import sys
import tempfile
from pathlib import Path

from mcp import Client, StdioServerParameters

from sheet_bridge.config import DEFAULT_CONFIG, load_settings
from sheet_bridge.server import create_server
from sheet_bridge.service import SheetBridge


async def verify(target, label):
    async with Client(target) as client:
        tools = await client.list_tools()
        assert len(tools.tools) == 7
        assert all(tool.output_schema for tool in tools.tools)
        result = await client.call_tool("list_workbooks", {})
        assert not result.is_error and result.structured_content["ok"]
        rows = await client.call_tool(
            "read_rows",
            {"workbook_id": "demo", "sheet_id": "tasks", "fields": ["title"], "limit": 1},
        )
        assert rows.structured_content["rows"][0]["values"] == {"title": "Try SheetBridge"}
        preview = await client.call_tool(
            "batch_update_records",
            {
                "workbook_id": "demo",
                "sheet_id": "tasks",
                "request_id": "probe",
                "dry_run": True,
                "updates": [
                    {
                        "match": {"title": "Try SheetBridge"},
                        "expected": {"status": "Todo"},
                        "values": {"status": "Done"},
                    }
                ],
            },
        )
        assert preview.structured_content["would_update"] == 1
        scoped = await client.call_tool(
            "batch_update_records",
            {
                "workbook_id": "demo",
                "sheet_id": "tasks",
                "filters": {"title": "Try SheetBridge"},
                "values": {"status": "Done"},
                "request_id": "scoped",
                "dry_run": True,
            },
        )
        assert scoped.structured_content["would_update"] == 1
        print(
            label,
            {"tools": [tool.name for tool in tools.tools], "result": result.structured_content},
        )


async def main():
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        for name in (DEFAULT_CONFIG, "examples/workbook.json"):
            (tmp / name).parent.mkdir(exist_ok=True)
            shutil.copyfile(root / name, tmp / name)
        cfg = tmp / DEFAULT_CONFIG
        bridge = SheetBridge(load_settings(cfg))
        await verify(create_server(bridge), "in-memory")
        command = StdioServerParameters(
            command=sys.executable,
            args=["-m", "sheet_bridge.cli", "--config", str(cfg), "serve"],
            cwd=str(tmp),
        )
        await verify(command, "stdio")


if __name__ == "__main__":
    asyncio.run(main())
