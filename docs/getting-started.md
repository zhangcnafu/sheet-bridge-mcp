# 开始使用

## 1. 安装依赖

运行环境：Python 3.12+、uv。文档环境：Node.js 22+、pnpm。项目分别使用 `uv.lock` 和 `pnpm-lock.yaml` 固定依赖。

```powershell
uv sync
pnpm install
```

## 2. 先运行离线示例

```powershell
uv run sheet-bridge check
uv run sheet-bridge call list_workbooks
uv run sheet-bridge call append_record --args-file examples/append-task.json
uv run sheet-bridge call update_record --args-file examples/update-task.json
```

默认工作簿 ID 为 `demo`，工作表 ID 为 `tasks`。示例只操作 `.state/demo-workbook.json`。重复执行同一个新增请求时沿用 `request_id`，返回第一次的已验证结果，不再新增行。

PowerShell 传复杂 JSON 时优先使用 `--args-file`，避免引号被命令行重写。`--args` 适合简单参数。

## 3. 配置自己的工作簿

配置是 TOML，所有文件路径相对于配置文件所在目录解析。默认读取 `config/workbooks.toml`，也可指定 `--config` 或环境变量 `SHEET_BRIDGE_CONFIG`。

```toml
state_dir = "../.state"

[workbooks.release]
title = "发布管理"
provider = "excel_web"
url = "https://your-tenant.sharepoint.com/path/to/workbook"
cdp_url = "http://127.0.0.1:9222"
max_columns = 8

[workbooks.release.sheets.sd]
title = "SD"
header_row = 2
data_start_row = 3
scan_end_row = 200
columns = { description = "功能描述", branch = "分支名", status = "状态" }
key_columns = ["branch"]
required_columns = ["description", "status"]
allowed_values = { status = ["待测试", "测试通过", "待发布"] }
```

### 列映射

`columns` 左侧是调用工具时使用的稳定业务字段，右侧是在线表格实际表头。工具接入时读取表头来确定列号，列顺序变化不需要修改调用参数。缺失或重名表头会返回 `HEADER_MISMATCH`，不会猜测列位置。

`max_columns` 要覆盖整个受管理表格的列宽；`scan_end_row` 要覆盖所有记录并预留空行。新增行取扫描窗口中最后一条记录的下一行。窗口之外的记录不在去重和更新范围内。

### 唯一键与必填项

`key_columns` 支持多字段，例如前端使用 `["page", "version"]`。它控制重复检查和唯一更新匹配。`required_columns` 控制新增时必填字段。状态选项放到 `allowed_values`，业务状态如何选择由场景 Skill 决定。

## 4. 准备 Excel Online 登录

复制 `config/excel-web.example.toml` 为 `config/workbooks.local.toml`，替换示例 URL，并核对表头。

```powershell
./scripts/start-browser.ps1 -Url '你的工作簿 URL'
```

脚本打开使用 `.state/browser` 专用用户目录的浏览器。本地 CDP 端口默认是 `9222`；使用已有的其他端口时，配置文件中的 `cdp_url` 也要修改。首次运行由你完成登录、SSO 和 MFA。工具只复用这个浏览器的登录状态。

中文 Excel 使用默认 `sheet_tab_template = "工作表 {sheet}"`。其他语言需要设置匹配的可访问标签；独立页面没有外层 iframe 时，将 `frame_selector` 设为空字符串。

## 5. 在客户端启用 MCP

Codex 的 TOML 示例：

```toml
[mcp_servers.sheet_bridge]
command = "uv"
args = ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/workbooks.local.toml", "serve"]
```

将路径改为本机仓库位置。其他 MCP 客户端可参考 `examples/mcp.json`。先调用 `list_workbooks`，再调用 `inspect_workbook`；二者只读，不会填写线上记录。

## 6. 通用工具接口

| 工具 | 主要参数 | 结果 |
| --- | --- | --- |
| `list_workbooks` | 无 | 工作簿和工作表 ID |
| `inspect_workbook` | `workbook_id`、`sheet_id` | 列键、实际位置、允许值和扫描范围 |
| `read_rows` | 上述 ID、`filters`、`limit`、`start_row` | 有限行、`next_row` |
| `append_record` | 上述 ID、`values`、`request_id`、可选 `dry_run` | 新增行号、修改字段、校验状态 |
| `update_record` | 上述 ID、`match`、`values`、`request_id`、可选 `expected` 和 `dry_run` | 唯一目标行与校验状态 |
| `get_operation` | `request_id` | 历史操作状态及结果 |

### 新增记录

```json
{
  "workbook_id": "release",
  "sheet_id": "sd",
  "values": {
    "description": "SPM0205_01 新增消费者过滤",
    "branch": "hotfix/example",
    "status": "待测试"
  },
  "request_id": "release-example-sd-v1",
  "dry_run": true
}
```

`dry_run=true` 只检查和预览，不写数据、不预占请求 ID。确认参数后用同一请求 ID 和 `dry_run=false` 执行。这个选项供调用方自行选择，并非额外审批流程。

### 更新已有记录

```json
{
  "workbook_id": "release",
  "sheet_id": "sd",
  "match": { "branch": "hotfix/example" },
  "values": { "status": "测试通过" },
  "expected": { "status": "待测试" },
  "request_id": "release-example-sd-tested-v1"
}
```

`expected` 不一致时返回 `VALUE_CONFLICT`，不写入。`match` 找到多行时也不会自行选一条。

## 7. 按场景组织 Skill

推荐一个业务场景一份 Skill。表格配置描述“在哪张表、有哪些列”，Skill 描述“这个业务下填什么、什么时候改状态”。同一个“发布登记”Skill 可使用 SD、前端等多张表。

正式 Skill 统一维护在根目录 `skills/<场景名>/SKILL.md`，发布登记使用 `skills/release-registration/SKILL.md`。根据团队约定在这里维护业务规则；`examples/` 只保存示例数据、调用参数和客户端配置。

在客户端启用时，将 `skills/release-registration/` 整个目录复制到客户端支持的 Skill 目录，或使用客户端提供的路径引用能力。启用后可要求 Agent“使用 release-registration 登记本次发布”。客户端仍需先配置好 SheetBridge MCP；项目不会自动安装 Skill，MCP 服务也不会自行读取并执行 Skill。

新增场景时在 `skills/` 下创建独立目录和 `SKILL.md`，写明适用范围、字段来源、工具顺序和业务规则。表格地址、表头、唯一键和允许值继续放在 `config/`；同一流程只更换工作簿时，优先新增或调整配置。

```text
发布登记 Skill
  ├─ 选择 release.sd 或 release.frontend
  ├─ 根据分支或页面 + 版本查询重复
  ├─ 选择新增或更新，校验状态规则
  └─ 调用通用 MCP 工具并报告结果
```

## 8. 常见问题

### 登录失效

返回 `LOGIN_REQUIRED` 或 `LOGIN_OR_LAYOUT_REQUIRED` 时，先到专用浏览器确认登录和编辑权限。工具不接管密码、MFA 或验证码。

### 扫描范围已满

`SCAN_RANGE_FULL` 表示配置窗口内已没有可追加行。扩大 `scan_end_row` 并确认新范围属于目标表格，再重试。

### 写入结果不确定

`OPERATION_UNCERTAIN` 可能表示部分单元格已写入、保存状态不明确或回读不一致。用原请求 ID 调用 `get_operation`，读取目标行后再决定如何修正。不要通过更换请求 ID 来自动重复新增。

### Token 与运行时间

节省 token 来自固定流程在代码里执行、只返回有用字段。Excel Online 第一版逐单元格读取，在大扫描窗口下会较慢；工具返回较少 token 不代表浏览器操作次数更少。
