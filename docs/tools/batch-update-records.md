# batch_update_records · 批量更新

在同一工作表中更新 1～100 条已确认的记录。每条按完整唯一键定位并核对原值。成功项只返回数量，异常项返回唯一键和原因。

## 调用示例

在[本地示例](../getting-started.md)中，先新增 `Read the guide` 并将它改为 `Done`。下面的预览将第一项任务标为完成，同时变更第二项任务的负责人。将 JSON 保存为 `batch.json`。

```json
{
  "workbook_id": "demo",
  "sheet_id": "tasks",
  "request_id": "demo-batch-01",
  "dry_run": true,
  "updates": [
    {
      "match": {"title": "Try SheetBridge"},
      "expected": {"status": "Todo"},
      "values": {"status": "Done"}
    },
    {
      "match": {"title": "Read the guide"},
      "expected": {"owner": "Demo"},
      "values": {"owner": "Reviewer"}
    }
  ]
}
```

```powershell
uv run sheet-bridge --config config/local-json.example.toml call batch_update_records --args-file batch.json
```

预览使用 `would_update` 表示预计变更数，`updated` 为 0。正式执行时将 `dry_run` 设为 `false`，服务会重新检查每条记录。

## 参数

| 参数 | 说明 |
| --- | --- |
| `workbook_id`、`sheet_id` | 必填。一次请求只处理一个工作簿中的一张表 |
| `updates` | 必填。1～100 个对象，同一唯一键在请求中只能出现一次 |
| `updates[].match` | 必填。仅包含配置的完整唯一键，不能按行号或仅按状态更新 |
| `updates[].expected` | 必填。必须包含所有待改字段的原值，可以额外核对其他字段 |
| `updates[].values` | 必填。只提供需要更新的字段，不能修改唯一键 |
| `request_id` | 必填。整批使用一个稳定编号，分批时每批独立编号 |
| `dry_run` | 默认 `false`。设为 `true` 只校验并统计，不写表、不预占编号 |

先用 [read_rows](./read-rows.md) 筛选并获取唯一键和原值。读完所有页后核对目标清单，超过 100 条分批提交。业务条件由调用方确认，工具不会自动扩大到当前所有同状态记录。

## 返回结果

上例正式执行且两条原值均未变化时，返回以下摘要。

```json
{
  "ok": true,
  "request_id": "demo-batch-01",
  "requested": 2,
  "matched": 2,
  "updated": 2,
  "unchanged": 0,
  "conflicts": 0,
  "failed": 0,
  "details": [],
  "verified": true
}
```

| 字段 | 含义 |
| --- | --- |
| `requested`、`matched` | 请求条数、在扫描范围内唯一匹配的条数。唯一匹配后仍可能出现原值冲突 |
| `updated`、`unchanged` | 已写入并回读通过的条数、原值符合且无需修改的条数 |
| `conflicts` | 键重复、记录移动或原值已变化，分别对应 `MATCH_NOT_UNIQUE`、`ROW_CHANGED`、`VALUE_CONFLICT` |
| `failed` | 没找到记录的条数，错误码为 `NOT_FOUND` |
| `details` | 仅含跳过项的 `match` 与 `code`，见[冲突实测](../development/token-usage.md#有人同时改了一条怎么办) |

## 实现方式

`batch.py` 在一次会话中扫描唯一键，按目标位置重读并检查原值。逐格提交实际变化，统一等待保存后逐行回读。详见[批量更新与并发控制](../development/implementation/write.md#批量更新)。

## 注意事项

- `ok: false` 且有 `details` 时，已核验的更新仍然生效。CLI 退出码为 1。先检查异常项，再决定是否发起新的修正请求。
- 已完成的批次使用原编号和原参数重试会返回 `replayed: true`，不会重新处理跳过项。
- Excel Online 协作编辑仍可能在检查与写入之间改变单元格。批次不保证原子性。收到 `OPERATION_UNCERTAIN` 或超时，先用 [get_operation](./get-operation.md) 查原请求，再按唯一键回读，避免整批重发。
