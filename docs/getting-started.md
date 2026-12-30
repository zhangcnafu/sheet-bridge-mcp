# 安装与配置

首次使用时，先用仓库自带的 JSON 工作簿验证安装，全程无需登录 Microsoft。已完成安装可直接查看[工作簿配置](#工作簿配置)，选择适合自己的接入方式。

## 安装依赖

准备 Python 3.12 或更高版本和 uv。在 SheetBridge 项目根目录打开 PowerShell，执行以下命令。

```powershell
uv sync --locked
uv run sheet-bridge --help
```

看到 `serve`、`check`、`call` 三个子命令，说明 [CLI](./cli/index.md) 已可用。运行 SheetBridge 无需 Node.js。安装[通用 Skill](./skills/sheet-bridge.md) 时另需 Node.js 和 npm，维护[文档站](./development/testing.md#文档站)时另需 Node.js 22+ 和 pnpm。

## 验证本地示例

下面的命令显式选择离线配置，先检查配置文件，再读取 `demo` 工作簿中的 `tasks` 工作表。

```powershell
$cfg = 'config/local-json.example.toml'
$sheet = '{"workbook_id":"demo","sheet_id":"tasks"}'

uv run sheet-bridge --config $cfg check
uv run sheet-bridge --config $cfg call inspect_workbook --args $sheet
uv run sheet-bridge --config $cfg call read_rows --args $sheet
```

| 检查项 | 首次运行的预期结果 |
| --- | --- |
| [`check`](./cli/check.md) | 列出工作簿 `demo` 和工作表 `tasks` |
| [`inspect_workbook`](./tools/inspect-workbook.md) | 表头匹配，唯一键为 `title` |
| [`read_rows`](./tools/read-rows.md) | 第 2 行的任务标题为 `Try SheetBridge` |

首次打开工作表时，SheetBridge 从 `examples/workbook.json` 创建本地副本 `.state/demo-workbook.json`。若终端无法正确传递 JSON 引号，可改用 [`--args-file`](./cli/call.md) 传入 UTF-8 文件。

::: details 试写本地副本（可选）
以下命令先新增任务 `Read the guide`，再将状态从 `Todo` 改为 `Done`，最后查询更新结果。写入仅影响本地副本，示例源文件保持不变。

```powershell
$cfg = 'config/local-json.example.toml'
$request = '{"request_id":"demo-read-guide-done-v1"}'

uv run sheet-bridge --config $cfg call append_record --args-file examples/append-task.json
uv run sheet-bridge --config $cfg call update_record --args-file examples/update-task.json
uv run sheet-bridge --config $cfg call get_operation --args $request
```

最后一次查询应返回 `status` 为 `verified`。示例使用固定请求编号，重复执行时可能返回 `replayed: true`，表示复用了历史结果。要确认当前任务状态，请重新执行 `read_rows`。
:::

<span id="接下来"></span>

## 工作簿配置

本地示例可以直接使用。接入自己的表格时，将实际配置保存在 `config/*.local.toml` 中，保留仓库里的 `.example.toml` 作为模板。按需要选择下面的指南。

| 你要做什么 | 阅读指南 |
| --- | --- |
| 配置表头、字段映射、唯一键、允许值和扫描范围 | [配置说明](./workbooks/configuration.md) |
| 连接 SharePoint 上的 Excel 文件，登录专用浏览器并核对工作表 | [Excel Online 接入](./workbooks/excel-online.md) |
| 在同一服务中管理多本工作簿，或给一本工作簿增加工作表 | [多工作簿与多工作表](./workbooks/multiple.md) |

准备好配置后，用 `check` 验证工作簿和工作表 ID。以下示例假设本机配置文件为 `config/workbooks.local.toml`，请按实际文件名替换。

```powershell
uv run sheet-bridge --config config/workbooks.local.toml check
```

`check` 只检查配置。要在 Codex 等客户端中使用同一份配置，请按 [MCP 客户端接入](./client.md) 设置 `--config`，重启服务后用 `inspect_workbook` 核对实际表头。
