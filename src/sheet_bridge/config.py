from __future__ import annotations

import os
import re
import tomllib
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, model_validator

from sheet_bridge.errors import BridgeError

DEFAULT_CONFIG = "config/local-json.example.toml"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SheetProfile(StrictModel):
    title: str
    header_row: int = Field(default=1, ge=1, le=1048576)
    data_start_row: int = Field(default=2, ge=2, le=1048576)
    scan_end_row: int = Field(default=100, ge=2, le=1048576)
    columns: dict[str, str]
    key_columns: list[str]
    dropdown_columns: list[str] = Field(default_factory=list)
    required_columns: list[str] = Field(default_factory=list)
    allowed_values: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_sheet(self):
        if not self.header_row < self.data_start_row <= self.scan_end_row:
            raise ValueError("Require header_row < data_start_row <= scan_end_row")
        if not self.columns or len(self.columns) > 32:
            raise ValueError("Configure between 1 and 32 columns")
        if len(set(self.columns.values())) != len(self.columns):
            raise ValueError("Column header labels must be unique")
        if not self.key_columns or not set(self.key_columns) <= self.columns.keys():
            raise ValueError("key_columns must name configured columns")
        if not set(self.required_columns) <= self.columns.keys():
            raise ValueError("Unknown required_columns")
        if not set(self.dropdown_columns) <= self.allowed_values.keys():
            raise ValueError("dropdown_columns must have allowed_values")
        if not self.allowed_values.keys() <= self.columns.keys():
            raise ValueError("Unknown allowed_values columns")
        return self


class WorkbookProfile(StrictModel):
    title: str
    provider: Literal["local_json", "excel_web"]
    url: str | None = None
    data_file: str | None = None
    seed_file: str | None = None
    cdp_url: str | None = None
    frame_selector: str = 'iframe[id="WacFrame_Excel_0"]'
    sheet_tab_template: str = "工作表 {sheet}"
    timeout_ms: int = Field(default=30000, ge=1000, le=120000)
    open_timeout_ms: int = Field(default=30000, ge=500, le=120000)
    sheet_timeout_ms: int = Field(default=3000, ge=200, le=60000)
    select_timeout_ms: int = Field(default=2000, ge=200, le=60000)
    read_timeout_ms: int = Field(default=6000, ge=200, le=60000)
    save_timeout_ms: int = Field(default=10000, ge=500, le=120000)
    prewarm: bool = False
    prewarm_sheets: list[str] = Field(default_factory=list)
    index_cache_seconds: int = Field(default=300, ge=0, le=3600)
    range_fill: bool = True
    header_cache_seconds: int = Field(default=60, ge=0, le=3600)

    def timeout(self, stage: str) -> int:
        return min(self.timeout_ms, getattr(self, f"{stage}_timeout_ms"))

    max_columns: int = Field(default=12, ge=1, le=64)
    sheets: dict[str, SheetProfile]

    @model_validator(mode="after")
    def validate_provider(self):
        if self.provider == "excel_web":
            if not self.url or urlsplit(self.url).scheme not in {"http", "https"}:
                raise ValueError("excel_web requires an http(s) workbook URL")
            if not urlsplit(self.url).hostname:
                raise ValueError("Workbook URL must include a hostname")
            endpoint = urlsplit(self.cdp_url or "")
            if self.cdp_url and (
                endpoint.hostname not in {"localhost", "127.0.0.1", "::1"}
                or endpoint.scheme not in {"http", "https", "ws", "wss"}
            ):
                raise ValueError(
                    "Use a local CDP endpoint; remote CDP is not exposed by this server"
                )
        elif not self.data_file or not self.seed_file:
            raise ValueError("local_json requires data_file and seed_file")
        if not set(self.prewarm_sheets) <= self.sheets.keys():
            raise ValueError("Unknown sheet in prewarm_sheets")
        if len(set(self.prewarm_sheets)) != len(self.prewarm_sheets):
            raise ValueError("Duplicate prewarm_sheets")
        if not self.sheets:
            raise ValueError("Configure at least one sheet")
        return self


class BrowserSettings(StrictModel):
    headless: bool = True
    keep_alive: bool = True
    profile_dir: str | None = None
    log_timings: bool = False
    idle_timeout: int = Field(default=1800, ge=1, le=86400)
    executable_path: str | None = None


class Settings(StrictModel):
    browser: BrowserSettings = Field(default_factory=BrowserSettings)
    state_dir: str = ".state"
    workbooks: dict[str, WorkbookProfile]

    @model_validator(mode="after")
    def validate_identifiers(self):
        for workbook_id, workbook in self.workbooks.items():
            if not re.fullmatch(r"[A-Za-z0-9_-]+", workbook_id):
                raise ValueError("Workbook IDs may contain only letters, numbers, _ and -")
            for sheet_id in workbook.sheets:
                if not re.fullmatch(r"[A-Za-z0-9_-]+", sheet_id):
                    raise ValueError("Sheet IDs may contain only letters, numbers, _ and -")
        return self


def load_settings(path: str | Path | None = None) -> Settings:
    config_path = Path(path or os.getenv("SHEET_BRIDGE_CONFIG", DEFAULT_CONFIG)).resolve()
    try:
        with config_path.open("rb") as stream:
            settings = Settings.model_validate(tomllib.load(stream))
    except (OSError, ValueError) as exc:
        raise BridgeError("INVALID_CONFIG", f"Cannot load workbook configuration: {exc}") from exc
    base = config_path.parent
    settings.state_dir = str((base / settings.state_dir).resolve())
    if settings.browser.profile_dir:
        settings.browser.profile_dir = str((base / settings.browser.profile_dir).resolve())
    for workbook in settings.workbooks.values():
        for field in ("data_file", "seed_file"):
            value = getattr(workbook, field)
            if value:
                setattr(workbook, field, str((base / value).resolve()))
    return settings
