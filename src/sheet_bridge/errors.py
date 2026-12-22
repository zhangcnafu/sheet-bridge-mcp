class BridgeError(Exception):
    """An expected error safe to expose through an MCP tool."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code

    def result(self) -> dict:
        return {"ok": False, "error": {"code": self.code, "message": str(self)}}
