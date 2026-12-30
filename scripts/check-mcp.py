"""Check public tool schemas over both in-memory and actual stdio transports."""

import asyncio
import sys
from pathlib import Path

from mcp import Client, StdioServerParameters

from sheet_bridge.config import DEFAULT_CONFIG
from sheet_bridge.server import create_server


async def verify(target, label):
    async with Client(target) as client:
        tools = await client.list_tools()
        assert len(tools.tools) == 6
        assert all(tool.output_schema for tool in tools.tools)
        result = await client.call_tool("list_workbooks", {})
        assert not result.is_error and result.structured_content["ok"]
        print(
            label,
            {"tools": [tool.name for tool in tools.tools], "result": result.structured_content},
        )


async def main():
    await verify(create_server(), "in-memory")
    root = Path(__file__).resolve().parents[1]
    command = StdioServerParameters(
        command=sys.executable,
        args=["-m", "sheet_bridge.cli", "--config", str(root / DEFAULT_CONFIG), "serve"],
        cwd=str(root),
    )
    await verify(command, "stdio")


if __name__ == "__main__":
    asyncio.run(main())
