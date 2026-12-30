# sheet-bridge call · 调用工具

在终端执行一次表格操作，输出 JSON 后退出。`call` 直接使用本地记录服务，与 MCP 客户端共用同一套工具参数和读写逻辑。

## 用法

```text
sheet-bridge [--config <TOML 路径>] call <工具名> [--args '<JSON>' | --args-file <文件路径>]
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `--config <路径>` | 可选，写在 `call` 前。详见[配置文件选择规则](./index.md#命令格式) |
| `<工具名>` | 必填，从下表选择一个工具 |
| `--args <JSON>` | 可选，传入 JSON 对象，默认 `{}`。适合简短的查询参数 |
| `--args-file <路径>` | 可选，读取 UTF-8 JSON 文件，支持 BOM。与 `--args` 同时指定时优先使用文件 |
| `call --help` | 显示工具名和参数后退出 |

`workbook_id`、`sheet_id`、`dry_run` 等字段都放在 JSON 对象中。点击工具名可查看完整参数、返回示例和实现方式。

| 工具 | 用途 | 主要参数 |
| --- | --- | --- |
| [`list_workbooks`](../tools/list-workbooks.md) | 列出已配置的工作簿和表 | 无需参数 |
| [`inspect_workbook`](../tools/inspect-workbook.md) | 核对表头和唯一键 | `workbook_id`、`sheet_id` |
| [`read_rows`](../tools/read-rows.md) | 查询记录 | 两个 ID，可加 `filters`、`fields`、`limit`、`start_row` |
| [`append_record`](../tools/append-record.md) | 新增记录 | 两个 ID、`values`、`request_id` |
| [`update_record`](../tools/update-record.md) | 更新匹配的记录 | 两个 ID、`match`、`values`、`request_id`，建议加 `expected` |
| [`batch_update_records`](../tools/batch-update-records.md) | 批量更新并汇总冲突 | 两个 ID、`updates`、`request_id`，可加 `dry_run` |
| [`get_operation`](../tools/get-operation.md) | 核实写入结果 | 原 `request_id` |

## 调用示例

### 按状态查询

在项目根目录运行以下 PowerShell 命令，读取离线示例中状态为 `Todo` 的任务。

```powershell
$cfg = 'config/local-json.example.toml'
uv run sheet-bridge --config $cfg call list_workbooks
uv run sheet-bridge --config $cfg call inspect_workbook --args '{"workbook_id":"demo","sheet_id":"tasks"}'
uv run sheet-bridge --config $cfg call read_rows --args '{"workbook_id":"demo","sheet_id":"tasks","filters":{"status":"Todo"}}'
```

初始数据中，`rows` 包含第 2 行的 `Try SheetBridge`。如果 `next_row` 有值，将它作为下次查询的 `start_row` 继续读取。若终端丢失 JSON 双引号，可将对象保存到 UTF-8 文件并用 `--args-file` 传入。

### 预览新增

```powershell
uv run sheet-bridge --config config/local-json.example.toml call append_record --args '{"workbook_id":"demo","sheet_id":"tasks","values":{"title":"Preview task","status":"Todo"},"request_id":"demo-preview-1","dry_run":true}'
```

返回 `dry_run: true` 时可查看目标行和字段变化。预览不会保存记录，也不会占用新请求编号。

### 从文件新增、更新并核验

以下命令会修改离线工作副本。它们使用仓库自带的两个 JSON 文件，先新增 `Read the guide`，再更新为 `Done`，最后按更新请求编号查询结果。

```powershell
$cfg = 'config/local-json.example.toml'
uv run sheet-bridge --config $cfg call append_record --args-file examples/append-task.json
uv run sheet-bridge --config $cfg call update_record --args-file examples/update-task.json
uv run sheet-bridge --config $cfg call get_operation --args '{"request_id":"demo-read-guide-done-v1"}'
```

### 批量更新

按[批量示例](../tools/batch-update-records.md)准备 `batch.json`，使用 `dry_run: true` 预览。同一批共用一个请求编号。部分成功时退出码为 1，读取 `updated` 和 `details` 确认实际结果。

```powershell
uv run sheet-bridge --config config/local-json.example.toml call batch_update_records --args-file batch.json
```

## 返回结果与注意事项

- 新增和更新返回 `verified: true` 表示已保存并回读核验。`replayed: true` 表示复用了历史结果，当前值需另用 `read_rows` 查询。
- 如果返回 `OPERATION_UNCERTAIN`，先用原 `request_id` 查询日志并回读目标行，避免重复写入。
- 命令执行失败时，结合[退出码](./index.md#在脚本中判断结果)和[错误码](../development/implementation/recovery.md#错误类别)定位问题。
