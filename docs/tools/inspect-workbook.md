# inspect_workbook · 检查表结构

## 功能说明

打开指定工作表，核对表头，获取可用字段、唯一键和扫描范围。

## 调用示例

```json
{
  "workbook_id": "demo",
  "sheet_id": "tasks"
}
```

## 参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `workbook_id` | 字符串 | 必填，配置中的工作簿 ID，例如 `demo` |
| `sheet_id` | 字符串 | 必填，该工作簿下的工作表 ID，例如 `tasks` |

## 返回结果

`columns` 将字段键映射到表头。`column_positions` 是实际列号，从 1 开始。`key_columns` 用于定位，`required_columns` 表示新增时的额外必填项。`allowed_values` 和 `scan_range` 来自配置，范围包含首尾行。

```json
{
  "ok": true,
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "title": "Tasks",
  "columns": {
    "title": "Title",
    "status": "Status",
    "owner": "Owner",
    "note": "Note"
  },
  "column_positions": {
    "title": 1,
    "status": 2,
    "owner": 3,
    "note": 4
  },
  "key_columns": [
    "title"
  ],
  "required_columns": [
    "status"
  ],
  "allowed_values": {
    "status": [
      "Todo",
      "In progress",
      "Done"
    ]
  },
  "scan_range": [
    2,
    50
  ]
}
```

## 实现方式

按工作簿取得本地文件锁，选择适配器，在 `header_row` 的前 `max_columns` 列中查找各个表头。每个已配置的表头都必须恰好出现一次。

## 注意事项

`HEADER_MISMATCH` 时检查标题、表头行号和列数。允许值来自 TOML，Excel 下拉选项变化后需要同步配置。调用时使用 `status` 这样的字段键。
