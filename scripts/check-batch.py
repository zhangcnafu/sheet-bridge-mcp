"""Measure structured MCP payloads against a disposable, synthetic local workbook."""

import asyncio
import json
import tempfile
from pathlib import Path

import tiktoken
from mcp import Client

from sheet_bridge.config import Settings
from sheet_bridge.server import create_server
from sheet_bridge.service import SheetBridge

encoding = tiktoken.get_encoding("o200k_base")


def tokens(value):
    return len(
        encoding.encode_ordinary(json.dumps(value, ensure_ascii=False, separators=(",", ":")))
    )


async def measure(root, count, conflict=False):
    fields = ["branch", "status", "released_at", "version"]
    path = root / "fixture.json"
    selected = {i * 2000 // count for i in range(count)}
    rows = [
        [f"hotfix/demo-{i:04}", "待发布" if i in selected else "开发中", "", "", "模拟备注"]
        for i in range(2000)
    ]
    seed = {"sheets": {"SD": [[*fields, "note"], *rows]}}
    path.write_text(json.dumps(seed), encoding="utf-8")
    settings = Settings.model_validate(
        {
            "state_dir": str(root),
            "workbooks": {
                "test": {
                    "title": "Offline",
                    "provider": "local_json",
                    "data_file": str(root / "copy.json"),
                    "seed_file": str(path),
                    "max_columns": 5,
                    "sheets": {
                        "sd": {
                            "title": "SD",
                            "columns": {k: k for k in [*fields, "note"]},
                            "key_columns": ["branch"],
                            "scan_end_row": 2001,
                        }
                    },
                }
            },
        }
    )
    bridge = SheetBridge(settings)
    calls = {"read_rows": [], "batch_update_records": []}
    scope = {"workbook_id": "test", "sheet_id": "sd"}
    try:
        async with Client(create_server(bridge)) as client:

            async def call(name, **args):
                args.update(scope)
                result = (await client.call_tool(name, args)).structured_content
                assert "error" not in result, result
                calls[name].append((tokens(args), tokens(result)))
                return result

            pages = []
            cursor = 2
            while cursor is not None:
                page = await call(
                    "read_rows",
                    filters={"status": "待发布"},
                    fields=fields,
                    limit=100,
                    start_row=cursor,
                )
                cursor = page["next_row"]
                pages.append(page["rows"])
            assert [r["row"] for page in pages for r in page] == sorted(i + 2 for i in selected)
            if conflict:
                # Simulate a colleague changing a status AFTER the query, outside measured calls.
                bridge.update_record(
                    "test", "sd", {"branch": "hotfix/demo-0000"}, {"status": "暂缓"}, "colleague"
                )
            summaries = []
            for i, records in enumerate(pages):
                if not records:
                    continue
                updates = [
                    {
                        "match": {"branch": r["values"]["branch"]},
                        "expected": {k: r["values"][k] for k in fields[1:]},
                        "values": {
                            "released_at": "2026-01-15",
                            "version": "v1.2.3",
                            "status": "发布完毕",
                        },
                    }
                    for r in records
                ]
                summary = await call(
                    "batch_update_records", updates=updates, request_id=f"demo-batch-{i + 1}"
                )
                summaries.append(summary)
            assert sum(s["updated"] for s in summaries) == count - int(conflict)
            assert sum(s["conflicts"] for s in summaries) == int(conflict)
            if count:
                saved = json.loads((root / "copy.json").read_text(encoding="utf-8"))["sheets"]["SD"]
                for i, row in enumerate(saved[1:]):
                    expected = rows[i].copy()
                    if i in selected:
                        expected[1:4] = ["发布完毕", "2026-01-15", "v1.2.3"]
                    if conflict and not i:
                        expected[1:4] = ["暂缓", "", ""]
                    assert row == expected
            print(
                "hits, conflict, pages, (argument tokens, response tokens):",
                count,
                conflict,
                list(map(len, pages)),
                calls,
            )
            if count == 15:
                print(json.dumps(summaries[0], ensure_ascii=False, separators=(",", ":")))
    finally:
        bridge.close()


async def main():
    for count, conflict in [
        (0, False),
        (5, False),
        (15, False),
        (15, True),
        (80, False),
        (150, False),
    ]:
        with tempfile.TemporaryDirectory(prefix="sheet-bridge-batch-") as d:
            await measure(Path(d), count, conflict)


if __name__ == "__main__":
    asyncio.run(main())
