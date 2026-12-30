# MCP 工具总览

只查询时使用前三个工具。新增和更新共用写入日志，结果不明确时用原请求编号查询。

| 工具 | 用途 | 是否写表 |
| --- | --- | --- |
| [`list_workbooks`](./list-workbooks.md) | 工作簿列表 | 否 |
| [`inspect_workbook`](./inspect-workbook.md) | 检查表结构 | 否 |
| [`read_rows`](./read-rows.md) | 查询记录 | 否 |
| [`append_record`](./append-record.md) | 新增记录 | 默认写入，可预览 |
| [`update_record`](./update-record.md) | 更新记录 | 默认写入，可预览 |
| [`batch_update_records`](./batch-update-records.md) | 批量更新 | 默认写入，可预览 |
| [`get_operation`](./get-operation.md) | 查询操作结果 | 否 |

## 运行示例

各页的 JSON 是 MCP 工具参数，可在客户端直接传入。按上表顺序使用全新的 [`demo.tasks` 示例](../getting-started.md)即可复现返回结果。在 PowerShell 中也可以把参数保存为 UTF-8 的 `args.json`，再用 [`sheet-bridge call`](../cli/call.md) 指定工具名调用。

```powershell
uv run sheet-bridge --config config/local-json.example.toml call read_rows --args-file args.json
```

## 写入前后要检查什么

1. 用 `inspect_workbook` 确定字段键、唯一键和允许值。值支持字符串、数字、布尔值和 `null`，按单元格文本比较。`null` 表示空文本，省略字段表示保留原值。以 `=`、`+`、`-`、`@` 开头的字符串会被拒绝。
2. 查完所有分页。新增要确认没有重复，更新要确认唯一匹配。新请求可用 `dry_run: true` 核对目标行和差异。
3. 每次逻辑写入使用独立的 `request_id`。同一状态目录内，相同编号和相同参数的已验证请求会返回原结果并带 `replayed: true`。同一编号更换参数会触发 `REQUEST_ID_REUSED`。
4. 批量结果先看 `updated` 与 `details`，部分成功时不会回滚。工具报错时查看 `error.code` 和 `error.message`。写入结果不确定时先查日志再回读记录。详见[操作日志与异常恢复](../development/implementation/recovery.md)。
