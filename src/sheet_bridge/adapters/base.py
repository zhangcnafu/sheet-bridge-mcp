from typing import Protocol


class SheetSession(Protocol):
    def read_cell(self, row: int, column: int) -> str: ...

    def read_range(self, top: int, left: int, bottom: int, right: int) -> list[list[str]]: ...

    def find(self, column: int, value: str, start: int, end: int) -> list[int]: ...

    def write_cell(self, row: int, column: int, value: str) -> None: ...

    def flush(self) -> None: ...


def column_name(column: int) -> str:
    result = ""
    while column:
        column, remainder = divmod(column - 1, 26)
        result = chr(65 + remainder) + result
    return result
