# update_record · 更新记录

## 功能说明

按唯一键修改一条记录。先完成[新增示例](./append-record.md)，再把 `Read the guide` 从 `Todo` 改为 `Done`。

## 调用示例

```json
{
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "match": {
    "title": "Read the guide"
  },
  "values": {
    "status": "Done"
  },
  "expected": {
    "status": "Todo"
  },
  "request_id": "demo-read-guide-done-v1"
}
```

## 参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `workbook_id` | 字符串 | 必填，配置中的工作簿 ID，例如 `demo` |
| `sheet_id` | 字符串 | 必填，该工作簿下的工作表 ID，例如 `tasks` |
| `match` | 对象 | 必填，包含全部唯一键。按所有条件精确定位一行 |
| `values` | 对象 | 必填，仅列出要修改的字段 |
| `request_id` | 字符串 | 必填，1～128 个英文字母、数字或 `_ . : -`。每次逻辑写入使用独立编号，重试沿用原编号 |
| `expected` | 对象 | 可选，上次读取到的原值。建议提供将要覆盖的字段 |
| `dry_run` | 布尔值 | 默认 `false`。传 `true` 预览新请求，不修改表格或预占编号 |

## 返回结果

`changed_columns` 只列出发生变化的字段。更新后保存并回读一致时，返回 `verified: true`。

```json
{
  "ok": true,
  "action": "update",
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "row": 3,
  "request_id": "demo-read-guide-done-v1",
  "changed_columns": [
    "status"
  ],
  "verified": true
}
```

## 实现方式

在配置范围内按完整唯一键查找，零条或多条匹配都返回 `MATCH_NOT_UNIQUE`。写入前重读目标，比较 `match` 和 `expected`。更改唯一键时再次检查重复。保留未指定的字段，只写入差异。

## 注意事项

出现 `VALUE_CONFLICT` 时本次未写入，重新读取并核对新值。`expected` 不能锁住其他协作者。写入中断时先用原编号查询日志，避免覆盖他人已保存的结果。
