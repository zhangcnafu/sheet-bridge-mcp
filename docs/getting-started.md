# 安装与配置

先用仓库自带的 `demo` 工作簿验证工具。以下 PowerShell 命令在项目根目录执行，显式选择本地 JSON 配置，无需登录 Microsoft。

## 安装依赖

准备 Python 3.12+ 和 uv。Node.js 22+ 和 pnpm 仅用于维护文档，使用 `npx` 安装 Skill 需要 Node.js 和 npm。

```powershell
uv sync --locked
uv run sheet-bridge --config config/workbooks.toml check
```

`check` 校验配置并列出注册信息。应看到工作簿 `demo` 和工作表 `tasks`。切换到在线配置时，仍需用 `inspect_workbook` 核实真实表头。

## 只读检查

```powershell
$cfg = 'config/workbooks.toml'
uv run sheet-bridge --config $cfg call list_workbooks
uv run sheet-bridge --config $cfg call inspect_workbook --args '{"workbook_id":"demo","sheet_id":"tasks"}'
uv run sheet-bridge --config $cfg call read_rows --args '{"workbook_id":"demo","sheet_id":"tasks"}'
```

初始工作表第 2 行是 `Try SheetBridge`。首次打开表格时从 `examples/workbook.json` 初始化工作副本。若终端无法正确传递 JSON 引号，将参数保存为 UTF-8 文件，改用 `--args-file`。

## 试写离线副本

下面两次写入会在 `.state/` 的本地副本中新增 `Read the guide`，再把状态从 `Todo` 改成 `Done`。种子文件保持原样。

```powershell
uv run sheet-bridge --config $cfg call append_record --args-file examples/append-task.json
uv run sheet-bridge --config $cfg call update_record --args-file examples/update-task.json
uv run sheet-bridge --config $cfg call get_operation --args '{"request_id":"demo-read-guide-done-v1"}'
```

最后一次查询应返回 `status` 为 `verified`。示例文件使用固定编号，重复执行相同请求时可能看到 `replayed: true`。它反映历史操作结果，当前内容请用 [read_rows](./tools/read-rows.md) 确认。

## 接下来

在 [MCP 客户端](./client.md)加载工具，或按 [Excel Online 接入](./workbooks/excel-online.md)配置实际工作簿。需要更多字段时参见[配置说明](./workbooks/configuration.md)。
