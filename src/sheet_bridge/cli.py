import json
import logging
import sys
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from sheet_bridge.config import DEFAULT_CONFIG, load_settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.service import SheetBridge

app = typer.Typer(
    help="SheetBridge MCP server and local tool runner",
    context_settings={"help_option_names": ["-h", "--help"]},
    add_completion=False,
    pretty_exceptions_enable=False,
)


class Tool(StrEnum):
    LIST_WORKBOOKS = "list_workbooks"
    INSPECT_WORKBOOK = "inspect_workbook"
    READ_ROWS = "read_rows"
    APPEND_RECORD = "append_record"
    UPDATE_RECORD = "update_record"
    BATCH_UPDATE_RECORDS = "batch_update_records"
    GET_OPERATION = "get_operation"


@app.callback()
def configure(
    ctx: typer.Context,
    config: Annotated[
        str | None,
        typer.Option(
            "--config",
            help=f"Workbook TOML file. Defaults to SHEET_BRIDGE_CONFIG or {DEFAULT_CONFIG}.",
        ),
    ] = None,
) -> None:
    # Delay loading until the subcommand has parsed its arguments, including --help.
    ctx.obj = config


def _service(ctx: typer.Context) -> SheetBridge:
    return SheetBridge(load_settings(ctx.obj))


def _output(result: dict) -> None:
    typer.echo(json.dumps(result, ensure_ascii=False, indent=2))
    if not result.get("ok"):
        sys.exit(1)


@app.command()
def serve(ctx: typer.Context) -> None:
    """Start the MCP server over stdio."""
    from sheet_bridge.server import create_server

    bridge = _service(ctx)
    try:
        bridge.prewarm()
        create_server(bridge).run(transport="stdio")
    finally:
        bridge.close()


@app.command()
def check(ctx: typer.Context) -> None:
    """Validate configuration without opening a browser."""
    _output(_service(ctx).list_workbooks())


@app.command()
def call(
    ctx: typer.Context,
    tool: Annotated[Tool, typer.Argument(help="Tool to run")],
    args: Annotated[str, typer.Option("--args", help="Tool arguments as JSON")] = "{}",
    args_file: Annotated[
        Path | None,
        typer.Option("--args-file", help="UTF-8 JSON argument file; takes priority over --args"),
    ] = None,
) -> None:
    """Call one tool using a JSON argument object."""
    bridge = _service(ctx)
    if args_file is not None:
        args = args_file.read_text(encoding="utf-8-sig")
    arguments = json.loads(args)
    try:
        _output(getattr(bridge, tool.value)(**arguments))
    finally:
        bridge.close()


def main() -> None:
    logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
    try:
        app()
    except BridgeError as exc:
        result = exc.result()
    except (ValueError, TypeError, OSError) as exc:
        result = {"ok": False, "error": {"code": "INVALID_ARGUMENTS", "message": str(exc)}}
    else:
        return
    _output(result)


if __name__ == "__main__":
    main()
