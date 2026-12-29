# append_record · 新增记录

## 功能说明

在最后一条已占用记录之后追加新记录。示例会写入本地 `demo` 工作簿。

## 调用示例

```json
{
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "values": {
    "title": "Read the guide",
    "status": "Todo",
    "owner": "Demo",
    "note": "Created through a structured tool call."
  },
  "request_id": "demo-read-guide-v1",
  "dry_run": false
}
```

## 参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `workbook_id` | 字符串 | 必填，配置中的工作簿 ID，例如 `demo` |
| `sheet_id` | 字符串 | 必填，该工作簿下的工作表 ID，例如 `tasks` |
| `values` | 对象 | 必填，包含全部唯一键和新增必填项，使用已映射字段键 |
| `request_id` | 字符串 | 必填，1～128 个英文字母、数字或 `_ . : -`。每次逻辑写入使用独立编号，重试沿用原编号 |
| `dry_run` | 布尔值 | 默认 `false`。传 `true` 预览新请求，不修改表格或预占编号 |

## 返回结果

`row` 是新增行号，`changed_columns` 为实际写入的字段。正式写入以 `verified: true` 为完成依据。

```json
{
  "ok": true,
  "action": "append",
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "row": 3,
  "request_id": "demo-read-guide-v1",
  "changed_columns": [
    "title",
    "status",
    "owner",
    "note"
  ],
  "verified": true
}
```

## 实现方式

先检查请求编号、字段和允许值。按全部唯一键扫描，重复时返回 `DUPLICATE_RECORD`。检查占用时还会查看表格宽度内未映射的列。取最后一个占用行的下一行，重新核实为空后才写入、保存并回读。

## 注意事项

不会回填中间空行。`SCAN_RANGE_FULL` 表示扫描窗口已满。预览用 `dry_run: true`，返回 `before`、`after` 和目标行。遇到 `OPERATION_UNCERTAIN` 时先[查原请求](./get-operation.md)。
