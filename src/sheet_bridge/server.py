import asyncio
import logging

from mcp.server import MCPServer
from pydantic import BaseModel, ConfigDict

from sheet_bridge.config import load_settings
from sheet_bridge.errors import BridgeError
from sheet_bridge.service import Scalar, SheetBridge

logger = logging.getLogger(__name__)


class ToolResponse(BaseModel):
    model_config = ConfigDict(extra="allow")
    ok: bool


def create_server(bridge: SheetBridge | None = None) -> MCPServer:
    service = bridge or SheetBridge(load_settings())
    server = MCPServer("SheetBridge")

    async def call(method, *args):
        try:
            # A complete synchronous Scrapling session runs on one worker thread.
            result = await asyncio.to_thread(method, *args)
        except BridgeError as exc:
            result = exc.result()
        except Exception:
            logger.exception("Unexpected SheetBridge error")
            result = {
                "ok": False,
                "error": {"code": "INTERNAL_ERROR", "message": "See local stderr logs"},
            }
        return ToolResponse.model_validate(result)

    @server.tool()
    async def list_workbooks() -> ToolResponse:
        """List configured workbooks and sheet IDs. Returns metadata, not workbook contents."""
        return await call(service.list_workbooks)

    @server.tool()
    async def inspect_workbook(workbook_id: str, sheet_id: str) -> ToolResponse:
        """Verify headers and return column keys, allowed values, unique keys, and scan bounds."""
        return await call(service.inspect_workbook, workbook_id, sheet_id)

    @server.tool()
    async def read_rows(
        workbook_id: str,
        sheet_id: str,
        filters: dict[str, Scalar] | None = None,
        limit: int = 20,
        start_row: int | None = None,
    ) -> ToolResponse:
        """Read bounded rows with exact AND filters. Use next_row as start_row to continue."""
        return await call(service.read_rows, workbook_id, sheet_id, filters, limit, start_row)

    @server.tool()
    async def append_record(
        workbook_id: str,
        sheet_id: str,
        values: dict[str, Scalar],
        request_id: str,
        dry_run: bool = False,
    ) -> ToolResponse:
        """Append a unique record, save and read back. Reuse request_id on retries."""
        return await call(service.append_record, workbook_id, sheet_id, values, request_id, dry_run)

    @server.tool()
    async def update_record(
        workbook_id: str,
        sheet_id: str,
        match: dict[str, Scalar],
        values: dict[str, Scalar],
        request_id: str,
        expected: dict[str, Scalar] | None = None,
        dry_run: bool = False,
    ) -> ToolResponse:
        """Update exactly one matching record; optional expected values prevent stale writes."""
        return await call(
            service.update_record,
            workbook_id,
            sheet_id,
            match,
            values,
            request_id,
            expected,
            dry_run,
        )

    @server.tool()
    async def get_operation(request_id: str) -> ToolResponse:
        """Inspect a prior write, especially an uncertain operation. Does not write or retry."""
        return await call(service.get_operation, request_id)

    return server
