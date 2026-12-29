# SheetBridge MCP

SheetBridge 为 AI 客户端提供六个表格工具，支持本地 JSON 和 Excel Online。工作簿地址、表头、唯一键及允许值由 TOML 配置。应用方决定何时更新、填写什么内容，SheetBridge 负责定位、查重、保存和回读。

## 快速开始

准备 Python 3.12+ 和 uv，在仓库根目录运行离线示例。

```powershell
uv sync --locked
uv run sheet-bridge --config config/workbooks.toml check
uv run sheet-bridge --config config/workbooks.toml call list_workbooks
```

[安装与配置](docs/getting-started.md) · [MCP 客户端接入](docs/client.md) · [CLI 命令手册](docs/cli/index.md) · [Excel Online 接入](docs/workbooks/excel-online.md) · [系统架构](docs/development/architecture.md)

## 工具速查

| 工具 | 用途 |
| --- | --- |
| [list_workbooks](docs/tools/list-workbooks.md) | 发现已配置的工作簿和工作表 |
| [inspect_workbook](docs/tools/inspect-workbook.md) | 核对实际表头、字段键、允许值与扫描范围 |
| [read_rows](docs/tools/read-rows.md) | 精确过滤，分页查询 |
| [append_record](docs/tools/append-record.md) | 按唯一键查重后追加 |
| [update_record](docs/tools/update-record.md) | 唯一匹配后按原值更新 |
| [get_operation](docs/tools/get-operation.md) | 查询历史写入结果，排查中断 |

查重只覆盖配置的扫描范围。在线写入可能部分完成，遇到 `OPERATION_UNCERTAIN` 时使用原 `request_id` 查询操作并回读，避免重复新增。

## 接入与 Skill

1. 在客户端配置 [stdio 服务](examples/codex.toml)。默认示例使用 `config/workbooks.toml`，在线工作簿需要显式指定本机配置。其他客户端可参考 [mcp.json](examples/mcp.json)。
2. 在线使用时复制 [配置模板](config/excel-web.example.toml)，在专用浏览器完成登录。实际地址保存在 `config/*.local.toml`，不提交到 Git。一个服务可管理[多个工作簿](docs/workbooks/multiple.md)。
3. 如需通用操作指引，可在仓库根目录为当前用户安装 [sheet-bridge Skill](skills/sheet-bridge/SKILL.md)。

```powershell
npx skills add ./skills/sheet-bridge -g -a codex -y
npx skills list -g -a codex
```

**从旧版迁移**　分支及版本管理的登记规则由 DpackFlow 的 `skills/dpack-flow/references/excel/branch-version.md` 维护。已有 `config/branch-version-management.local.toml` 可继续使用。更换仓库内的 Skill 不会自动卸载客户端里已安装的旧副本。详见[通用表格操作](docs/skills/sheet-bridge.md)。

## 文档与测试

使用 Node.js 22+ 和 pnpm，在仓库根目录运行。

```powershell
pnpm install --frozen-lockfile
pnpm docs:dev
```

开发站点为 [http://localhost:5174](http://localhost:5174)。构建后可单独启动预览。

```powershell
pnpm docs:build
pnpm docs:preview
```

预览站点为 [http://localhost:4174](http://localhost:4174)。同一局域网内将 `localhost` 替换为本机 IP。两个端口只用于文档。MCP 使用 stdio，浏览器 CDP 仅连接本机。

运行 `uv run pytest` 和 `uv run python scripts/check-mcp.py` 验证记录服务与 MCP 协议。[测试与验证](docs/development/testing.md)还包括本地模拟的 Excel 页面联调。
