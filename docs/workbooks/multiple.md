# 多工作簿与多工作表

一个 SheetBridge 服务可以加载多本工作簿。`workbook_id` 对应 `[workbooks.<ID>]`，`sheet_id` 对应该工作簿下的 `sheets.<ID>`。ID 使用英文字母、数字、连字符或下划线。工作表 ID 仅在所属工作簿内唯一。

## 配置示例

下面用一本本地工作簿和一本在线工作簿演示路由。示例中的在线地址、标签和表头需要替换为实际值。

```toml
state_dir = "../.state"

[workbooks.demo]
title = "Local example workbook"
provider = "local_json"
seed_file = "../examples/workbook.json"
data_file = "../.state/demo-workbook.json"
max_columns = 4

[workbooks.demo.sheets.tasks]
title = "Tasks"
columns = { title = "Title", status = "Status", owner = "Owner", note = "Note" }
key_columns = ["title"]
required_columns = ["status"]
allowed_values = { status = ["Todo", "In progress", "Done"] }
scan_end_row = 50

[workbooks.team]
title = "团队任务"
provider = "excel_web"
url = "https://your-tenant.sharepoint.com/path/to/workbook"
max_columns = 6

[workbooks.team.sheets.tasks]
title = "待办"
columns = { ticket = "编号", owner = "负责人" }
key_columns = ["ticket"]
scan_end_row = 200

[workbooks.team.sheets.archive]
title = "归档"
columns = { ticket = "编号", phase = "阶段", note = "备注" }
key_columns = ["ticket", "phase"]
scan_end_row = 500
```

## 选择目标

| workbook_id | sheet_id | 实际工作表 | 更新时的匹配条件 |
| --- | --- | --- | --- |
| `demo` | `tasks` | 本地 Tasks | 标题 |
| `team` | `tasks` | 在线待办 | 编号 |
| `team` | `archive` | 在线归档 | 编号和阶段 |

例如，按编号和阶段查找在线归档记录时，将下列参数传给 [read_rows](../tools/read-rows.md)。

```json
{
  "workbook_id": "team",
  "sheet_id": "archive",
  "filters": { "ticket": "T-102", "phase": "复核" }
}
```

增加一张表时，给对应工作簿增加 `sheets` 配置。增加一本工作簿时，给它分配新 ID 和独立的地址或数据文件。保存后先运行 `check`，再重启服务，通过 `list_workbooks` 和 `inspect_workbook` 验证。
