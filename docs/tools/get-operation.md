# get_operation · 查询操作结果

## 功能说明

按请求编号查询一次写入的日志。以下示例读取[更新记录](./update-record.md)的结果。

## 调用示例

```json
{
  "request_id": "demo-read-guide-done-v1"
}
```

## 参数

| 参数 | 类型 | 说明 |
| --- | --- | --- |
| `request_id` | 字符串 | 必填，原新增或更新操作使用的编号 |

## 返回结果

`ok: true` 表示查到了日志。`status` 才表示原写入状态，`result` 是该操作保存的结果。

```json
{
  "ok": true,
  "request_id": "demo-read-guide-done-v1",
  "status": "verified",
  "result": {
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
}
```

## 实现方式

在当前 `state_dir` 的 SQLite 日志中按编号查询，不连接工作簿、不发起重试、不执行回滚。

## 注意事项

`verified` 表示当时核验通过。`writing` 可能仍在执行，也可能中途退出。`uncertain` 表示可能只写入了部分字段。后两种情况都要核对原值、目标值和当前行。批量中断时查看 `updates`，逐个唯一键复核。批量结果为 `completed` 时，部分条目已跳过，见 [批量更新](./batch-update-records.md)。`OPERATION_NOT_FOUND` 时先检查编号和状态目录，预览不会产生新日志。
