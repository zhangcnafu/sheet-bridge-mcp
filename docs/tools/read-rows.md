# read_rows · 查询记录

## 功能说明

读取扫描范围内匹配条件的记录。示例查找所有状态为 `Todo` 的任务。

## 调用示例

```json
{
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "filters": {
    "status": "Todo"
  },
  "fields": ["title", "status"],
  "limit": 20,
  "start_row": 2
}
```

## 参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `workbook_id` | 字符串 | 必填，配置中的工作簿 ID，例如 `demo` |
| `sheet_id` | 字符串 | 必填，该工作簿下的工作表 ID，例如 `tasks` |
| `filters` | 对象 | 可选，所有条件需同时精确匹配。省略或传空对象读取非空记录 |
| `fields` | 可选字符串数组 | 仅返回指定字段，省略返回全部。不得为空、重复或包含未配置字段。筛选条件可使用未返回的列 |
| `limit` | 整数 | 默认 20，取值 1～100，限制返回记录数 |
| `start_row` | 整数 | 默认从 `data_start_row` 开始，续查时传上次的 `next_row` |

## 返回结果

`rows` 中每条记录包含实际行号 `row` 和按字段键组织的 `values`。`scope_end_row` 是配置的扫描上限。

```json
{
  "ok": true,
  "rows": [
    {
      "row": 2,
      "values": {
        "title": "Try SheetBridge",
        "status": "Todo"
      }
    }
  ],
  "next_row": null,
  "scope_end_row": 50
}
```

## 实现方式

按完整唯一键查询时优先[定位候选行](../development/implementation/query.md)，按状态等非空条件查询时，Excel Online 先在条件列的选区内查找，本地 JSON 分块读取条件列，再补读候选位置所需字段并复核。无条件或仅筛选空值时检查全部映射列。仅返回匹配行和 `fields` 指定的字段。[批量更新](./batch-update-records.md)前先读完全部分页。达到数量上限时，如范围内仍有行，返回下一个起始行。即使下一页没有匹配项，也可能需要再查一次。

## 注意事项

只有 `next_row` 为 `null` 才结束分页。排序可能改变行号，更新请使用唯一键。零条结果只覆盖当前扫描范围。
