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

### 一个文件可以配置多个工作簿

**不需要每个工作簿单独建一个 TOML。** 推荐把实际使用的工作簿统一放在 `config/workbooks.local.toml`，一个 MCP 服务即可操作其中的所有工作簿。一个工作簿还可以包含多张工作表，不同 Skill 可以共用这些配置。

配置按以下层级组织：

```text
一个 TOML 配置文件
└─ workbooks
   ├─ release                 # 工作簿 ID：分支及版本管理
   │  └─ sheets
   │     ├─ sd                # 工作表 ID：SD
   │     └─ frontend          # 工作表 ID：前端
   └─ tasks                   # 工作簿 ID：另一个任务管理工作簿
      └─ sheets
         └─ todo              # 工作表 ID：待办
```

| 配置位置 | 含义 |
| --- | --- |
| `[workbooks.release]` | 注册一个工作簿，配置其 URL、平台、浏览器连接和最大列数 |
| `[workbooks.release.sheets.sd]` | 配置该工作簿内 SD 工作表的表头、列映射和唯一键 |
| `[workbooks.tasks]` | 在同一个文件里注册另一个工作簿，使用它自己的 URL |
| `[workbooks.tasks.sheets.todo]` | 配置另一个工作簿内的待办工作表 |

`release`、`tasks` 是自定义的 `workbook_id`；`sd`、`frontend`、`todo` 是自定义的 `sheet_id`。这些 ID 只允许字母、数字、下划线和连字符；工作簿 ID 在文件内唯一，工作表 ID 在所属工作簿内唯一。工作表配置中的 `title` 填在线工作表的实际名称。

调用工具时用两个 ID 选定目标，例如 `workbook_id="release", sheet_id="sd"` 操作 SD，`workbook_id="tasks", sheet_id="todo"` 操作另一个工作簿的待办表；一个 Skill 可以使用多个目标。

### 多工作簿、多工作表示例

下面展示同一个 TOML 中的两个工作簿、三张工作表。URL、表头、状态和扫描范围需要按各自的实际表格填写：

```toml
# state_dir 是此配置文件中所有工作簿共用的运行时目录
state_dir = "../.state"

[workbooks.release]
title = "分支及版本管理"
provider = "excel_web"
url = "https://your-tenant.sharepoint.com/path/to/release-workbook"
cdp_url = "http://127.0.0.1:9222"
max_columns = 9

[workbooks.release.sheets.sd]
title = "SD"
header_row = 2
data_start_row = 3
scan_end_row = 200
columns = { description = "Bug/Feature 描述", branch = "分支名", status = "状态" }
key_columns = ["branch"]
required_columns = ["description", "status"]
allowed_values = { status = ["待测试", "测试通过", "待发布", "发布完毕"] }

[workbooks.release.sheets.frontend]
title = "前端"
header_row = 2
data_start_row = 3
scan_end_row = 350
columns = { description = "功能描述", page = "影响范围", version = "签入版本号", status = "状态" }
key_columns = ["page", "version"]
required_columns = ["description", "status"]
allowed_values = { status = ["提交到 uat", "测试通过", "提交到 main", "发布完毕"] }

[workbooks.tasks]
title = "任务管理"
provider = "excel_web"
url = "https://your-tenant.sharepoint.com/path/to/tasks-workbook"
cdp_url = "http://127.0.0.1:9222"
max_columns = 3

[workbooks.tasks.sheets.todo]
title = "待办"
header_row = 1
data_start_row = 2
scan_end_row = 100
columns = { task = "任务", owner = "负责人", status = "状态" }
key_columns = ["task"]
required_columns = ["owner", "status"]
allowed_values = { status = ["待处理", "进行中", "已完成"] }
```

每个工作簿分别设置 `provider`、`url` 和 `cdp_url`。同一个已登录的专用浏览器能访问这些工作簿时，可以共用 `cdp_url`。每张工作表分别设置表头行、数据范围、列映射及允许值，无需保持相同结构。

### 加载配置与本地文件

配置是 TOML。配置内的 `state_dir`、`data_file`、`seed_file` 等文件路径相对于配置文件所在目录解析。

服务每次启动只加载一个配置文件，选择顺序为：`--config` 参数、环境变量 `SHEET_BRIDGE_CONFIG`、默认文件 `config/workbooks.toml`。它不会自动扫描 `config/`，也不会自动合并多个 TOML。

推荐用 `config/workbooks.local.toml` 集中管理实际配置，并显式指定：

```powershell
uv run sheet-bridge --config config/workbooks.local.toml check
uv run sheet-bridge --config config/workbooks.local.toml call list_workbooks
uv run sheet-bridge --config config/workbooks.local.toml serve
```

MCP 客户端的启动参数也要使用同一个 `--config` 路径。修改 TOML 后，重启对应 MCP 服务，使其重新加载配置。

- `config/workbooks.toml`：项目默认的离线示例。
- `config/excel-web.example.toml`：Excel 网页适配器模板，供复制和修改。
- `config/*.local.toml`：本地实际配置，已被 `.gitignore` 排除，不随仓库分发。

当前“分支及版本管理”的真实配置保存在 `config/branch-version-management.local.toml`，可以直接通过 `--config` 使用。若以后统一到 `config/workbooks.local.toml`，将其中的 `workbooks.release` 及其全部 `sheets` 配置复制过去，统一保留一个顶层 `state_dir`，再添加其他工作簿；同时把 MCP 启动参数和 Skill 中的配置路径改为合并后的文件。

也可以按项目或用途拆分多个 TOML，但每个 MCP 服务实例只会看到它启动时加载的那份配置。文件如何拆分与 Skill 数量没有一一对应关系。

### 列映射

`columns` 左侧是调用工具时使用的稳定业务字段，右侧是在线表格实际表头。工具接入时读取表头来确定列号，列顺序变化不需要修改调用参数。缺失或重名表头会返回 `HEADER_MISMATCH`，不会猜测列位置。

`max_columns` 要覆盖整个受管理表格的列宽；`scan_end_row` 要覆盖所有记录并预留空行。新增行取扫描窗口中最后一条记录的下一行。窗口之外的记录不在去重和更新范围内。

### 唯一键与必填项

`key_columns` 支持多字段，例如前端使用 `["page", "version"]`。它控制重复检查和唯一更新匹配。`required_columns` 控制新增时必填字段。状态选项放到 `allowed_values`，业务状态如何选择由场景 Skill 决定。

## 4. 准备 Excel Online 登录

接入自己的工作簿时，复制 `config/excel-web.example.toml` 为 `config/workbooks.local.toml`，替换示例 URL，并核对表头。`.example.toml` 是模板；`.local.toml` 是 Git 忽略的本地实际配置。

当前“分支及版本管理”已有专用配置 `config/branch-version-management.local.toml`，包含实际 URL 和四张工作表；使用该文件时，在后续命令和 MCP 配置中替换 `--config` 路径。完整步骤见 [Skills / 分支及版本管理](./skills/branch-version-management)。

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

推荐一个业务场景一份 Skill。表格配置描述“在哪张表、有哪些列”，Skill 描述“这个业务下填什么、什么时候改状态”。同一个“分支及版本管理”Skill 可使用 SD、前端等多张表。

正式 Skill 统一维护在根目录 `skills/<场景名>/SKILL.md`，分支及版本管理使用 `skills/branch-version-management/SKILL.md`。根据团队约定在这里维护业务规则；`examples/` 只保存示例数据、调用参数和客户端配置。

在客户端启用时，将 `skills/branch-version-management/` 整个目录复制到客户端支持的 Skill 目录，或使用客户端提供的路径引用能力。启用后可要求 Agent“使用 branch-version-management 登记本次分支及版本”。客户端仍需先配置好 SheetBridge MCP；项目不会自动安装 Skill，MCP 服务也不会自行读取并执行 Skill。

每个 Skill 的使用说明放在 `docs/skills/`，并在文档侧栏一级“Skills”下登记。目前提供[分支及版本管理](./skills/branch-version-management)。

新增场景时在 `skills/` 下创建独立目录和 `SKILL.md`，写明适用范围、字段来源、工具顺序和业务规则。表格地址、表头、唯一键和允许值继续放在 `config/`；同一流程只更换工作簿时，优先新增或调整配置。

```text
分支及版本管理 Skill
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
