# SheetBridge MCP

SheetBridge 提供七个表格工具，可通过 MCP 客户端或命令行查询、新增和更新本地 JSON 与 Excel Online 中的记录。通过 TOML 配置工作簿、表头、唯一键和允许值，SheetBridge 负责查重、保存和回读核验。

## 快速开始

准备 Python 3.12+ 和 uv，在仓库根目录运行本地 JSON 示例，无需登录 Excel Online。

```powershell
uv sync --locked
uv run sheet-bridge --config config/local-json.example.toml check
uv run sheet-bridge --config config/local-json.example.toml call read_rows --args '{"workbook_id":"demo","sheet_id":"tasks"}'
```

`check` 列出已配置的工作簿和工作表。`call read_rows` 读取 `demo` 工作簿的 `tasks` 表，首次运行时可以看到示例任务 `Try SheetBridge`。

[安装与配置](docs/getting-started.md) · [MCP 客户端接入](docs/client.md) · [CLI 命令手册](docs/cli/index.md) · [Excel Online 接入](docs/workbooks/excel-online.md) · [系统架构](docs/development/architecture.md)

## 工具速查

| 工具 | 用途 |
| --- | --- |
| [list_workbooks](docs/tools/list-workbooks.md) | 发现已配置的工作簿和工作表 |
| [inspect_workbook](docs/tools/inspect-workbook.md) | 核对实际表头、字段键、允许值与扫描范围 |
| [read_rows](docs/tools/read-rows.md) | 精确过滤，分页查询 |
| [append_record](docs/tools/append-record.md) | 按唯一键查重后追加 |
| [update_record](docs/tools/update-record.md) | 唯一匹配后按原值更新 |
| [batch_update_records](docs/tools/batch-update-records.md) | 按清单或条件更新，核对原值，连续同值分段填充并返回冲突明细 |
| [get_operation](docs/tools/get-operation.md) | 查询历史写入结果，排查中断 |

查询可使用 `fields` 只返回所需字段，详见 [Token 消耗与优化](docs/development/token-usage.md)。查重只覆盖配置的扫描范围。在线写入可能部分完成，遇到 `OPERATION_UNCERTAIN` 时使用原 `request_id` 查询操作并回读，避免重复新增。

## MCP 客户端接入

- **本地示例**　按 [Codex 配置](examples/codex.toml) 或 [通用 MCP 配置](examples/mcp.json) 设置 stdio 服务，使用[本地 JSON 示例配置](config/local-json.example.toml)验证连接。
- **Excel Online**　复制[配置模板](config/excel-web.example.toml)到 `config/workbooks.local.toml`，填写工作簿地址和列映射，保留在本机。让客户端通过 `--config` 加载该文件，默认用无头 Chrome 复用页面，按选区查找匹配记录。常用表可[预热表头和唯一键](docs/workbooks/excel-online.md#常用工作簿预热)。批量更新仍会实时查重、核对原值并回读，见[四条连续记录实测](docs/development/testing.md#四条连续记录实测)。可打开[分阶段计时](docs/development/implementation/session.md#耗时诊断)排查慢查询。首次登录、原有 `cdp_url` 配置和空闲释放见 [Excel Online 接入](docs/workbooks/excel-online.md)。一个服务可管理[多个工作簿](docs/workbooks/multiple.md)。

## Skill（可选）

已有业务 Skill 的客户端可以直接调用 SheetBridge MCP。如需通用读写指引，在仓库根目录执行以下命令，为当前用户的 Codex 安装 [sheet-bridge Skill](skills/sheet-bridge/SKILL.md)。

```powershell
npx skills add ./skills/sheet-bridge -g -a codex -y
npx skills list -g -a codex
```

[通用表格操作](docs/skills/sheet-bridge.md) · [具体业务表格操作](docs/skills/business.md)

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
