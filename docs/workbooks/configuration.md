# 工作簿配置说明

一个 TOML 文件描述当前服务可以操作的工作簿。调用方使用稳定的 ID 和字段键。表格换列时，只要表头保持不变且仍在扫描宽度内，工具会重新定位列号。

## 选择配置文件

优先使用 `--config` 指定的文件，省略时读取环境变量 `SHEET_BRIDGE_CONFIG`。两者都未设置时，默认加载 `config/local-json.example.toml`。指定的文件无效时返回 `INVALID_CONFIG`。配置文件内的相对文件路径以 TOML 所在目录为基准。

| 文件 | 用途 | 提交 Git |
| --- | --- | --- |
| `config/local-json.example.toml` | 本地 JSON 示例，可直接运行 | 是 |
| `config/excel-web.example.toml` | Excel Online 模板，复制后填写实际地址 | 是 |
| `config/*.local.toml` | 本机实际配置，例如 `branch-version.local.toml` | 否 |

`.example.toml` 用于共享示例，`.local.toml` 用于保存本机配置。使用在线工作簿时，通过 `--config` 或环境变量指定本机文件，参见 [Excel Online 接入](./excel-online.md)。

## 最小示例

将下列内容放在 `config/` 下的 TOML 文件中，配合仓库自带的 `examples/workbook.json` 使用。

```toml
state_dir = "../.state"

[workbooks.demo]
title = "Local example workbook"
provider = "local_json"
data_file = "../.state/demo-workbook.json"
seed_file = "../examples/workbook.json"
max_columns = 4

[workbooks.demo.sheets.tasks]
title = "Tasks"
header_row = 1
data_start_row = 2
scan_end_row = 50
columns = { title = "Title", status = "Status", owner = "Owner", note = "Note" }
key_columns = ["title"]
required_columns = ["status"]
allowed_values = { status = ["Todo", "In progress", "Done"] }
```

## 工作簿与字段

| 参数 | 作用 |
| --- | --- |
| `state_dir` | 工作簿文件锁和 SQLite 写入日志目录。使用相同目录的请求共用编号空间 |
| `[browser]` | 顶层可选配置，控制无头启动、复用和空闲时间，详见 [Excel Online 接入](./excel-online.md) |
| `provider` | `local_json` 需要种子和数据文件。`excel_web` 需要在线 URL 与本机浏览器 |
| `max_columns` | 从第一列起检查的列数，范围为 1～64。应覆盖整张表的有效宽度 |
| `title` | 工作簿的显示名称或工作表的实际名称 |
| `header_row` | 表头行号，从 1 开始。每个配置表头在扫描宽度内只能出现一次 |
| `data_start_row`、`scan_end_row` | 数据扫描首尾行，均包含在内。起始行必须位于表头下方 |
| `columns` | 字段键到真实表头的映射，最多 32 个字段，表头名不能重复 |
| `key_columns` | 一个或多个字段组成唯一键，新增查重和更新定位均使用全部字段 |
| `required_columns` | 新增时除唯一键外必须非空的字段 |
| `dropdown_columns` | 工作表可选数组。Excel Web 用下拉菜单写入的字段，必须有对应的 `allowed_values` |
| `allowed_values` | 按字段限制可用值。在线下拉选项变更后需同步修改 |

例如 `status = "Status"` 表示调用时传 `status`，服务在工作表上查找 `Status`。使用 [inspect_workbook](../tools/inspect-workbook.md) 核对映射结果。

## 扫描范围

查询与查重只覆盖指定行。`scan_end_row` 应包含全部现有记录并预留空行，避免跨到其他数据区域。达到上限后新增返回 `SCAN_RANGE_FULL`。先检查表格边界，再调整配置并重启服务。
