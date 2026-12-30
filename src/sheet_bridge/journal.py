import json
import sqlite3
from contextlib import closing
from pathlib import Path

from sheet_bridge.errors import BridgeError


class Journal:
    def __init__(self, state_dir: Path):
        state_dir.mkdir(parents=True, exist_ok=True)
        self.path = state_dir / "operations.sqlite3"
        with closing(self.connect()) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS operations "
                "(request_id TEXT PRIMARY KEY, payload TEXT NOT NULL, status TEXT NOT NULL, "
                "result TEXT NOT NULL, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)"
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10)

    def get(self, request_id: str) -> dict | None:
        with closing(self.connect()) as connection, connection:
            row = connection.execute(
                "SELECT payload, status, result FROM operations WHERE request_id = ?", (request_id,)
            ).fetchone()
        if row is None:
            return None
        return {"payload": row[0], "status": row[1], "result": json.loads(row[2])}

    def existing(self, request_id: str, payload: str) -> dict | None:
        operation = self.get(request_id)
        if operation is None:
            return None
        if operation["payload"] != payload:
            raise BridgeError(
                "REQUEST_ID_REUSED", "This request_id belongs to a different operation"
            )
        if operation["status"] not in ("verified", "completed"):
            raise BridgeError(
                "OPERATION_UNCERTAIN",
                "The previous write was not verified. "
                "Inspect get_operation and the target row before retrying",
            )
        return {**operation["result"], "replayed": True}

    def save(self, request_id: str, payload: str, status: str, result: dict) -> None:
        with closing(self.connect()) as connection, connection:
            encoded = json.dumps(result, ensure_ascii=False)
            if status == "writing":
                try:
                    connection.execute(
                        "INSERT INTO operations(request_id,payload,status,result) VALUES (?,?,?,?)",
                        (request_id, payload, status, encoded),
                    )
                except sqlite3.IntegrityError as exc:
                    raise BridgeError(
                        "REQUEST_ID_REUSED",
                        "Another operation has already reserved this request_id",
                    ) from exc
            else:
                cursor = connection.execute(
                    "UPDATE operations SET status=?, result=?, updated_at=CURRENT_TIMESTAMP "
                    "WHERE request_id=? AND payload=?",
                    (status, encoded, request_id, payload),
                )
                if cursor.rowcount != 1:
                    raise BridgeError("REQUEST_ID_REUSED", "Operation payload no longer matches")
