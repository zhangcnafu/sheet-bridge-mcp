# Excel Online 接入

SheetBridge 通过 Playwright 操作 Excel 网页。默认由服务管理无头 Chrome，也可连接本机已有的专用浏览器。先用独立工作簿验证访问、批量读取、保存与回读。

## 准备配置

有现成的本机配置时直接使用。首次接入可从模板创建文件，调整 `url`、工作表名称、列映射和扫描范围。模板仅示范 SD、前端两张表。

```powershell
$cfg = 'config/workbooks.local.toml'
if (-not (Test-Path $cfg)) {
    Copy-Item 'config/excel-web.example.toml' $cfg
}
notepad $cfg
```

以下示例假设工作簿 ID 为 `release`。已配置分支管理工作簿的电脑可以直接设置 `$cfg = 'config/branch-version.local.toml'`。

```powershell
uv run sheet-bridge --config $cfg check
uv run sheet-bridge --config $cfg call list_workbooks
```

## 后台运行与页面复用

将以下顶层配置放在工作簿定义之前。省略 `cdp_url` 时，服务首次访问网页才启动 Chrome，默认使用 `state_dir/browser` 独立目录。

```toml
[browser]
headless = true
keep_alive = true
idle_timeout = 1800
```

| 参数 | 作用 |
| --- | --- |
| `headless` | 默认为 `true`。托管浏览器不显示窗口，调试时可改为 `false` |
| `keep_alive` | 默认为 `true`。常驻 MCP 进程复用同一工作簿页面，设为 `false` 则每次操作后释放 |
| `idle_timeout` | 浏览器队列空闲多少秒后释放资源，范围 1～86400，默认 1800 |
| `executable_path` | 可选，浏览器可执行文件的绝对路径。默认使用系统安装的 Chrome |

旧配置中若保留 `cdp_url`，连接的是外部浏览器，`headless` 不改变外部窗口。要改为托管模式，先关闭占用专用目录的浏览器，注释掉该工作簿下的 `cdp_url` 并重启 MCP 服务。不要让多个进程同时启动同一个用户目录。`call` 是单次 CLI 进程，退出即释放页面。跨调用复用请使用 [serve](../cli/serve.md)。

## 首次登录与外部连接

无需身份验证的链接可直接检查表头。需要登录时，先停止使用同一浏览器资料的服务，再手动登录。无头模式不会绕过访问权限。

从选定的配置读取工作簿 URL，用项目脚本启动浏览器。其他工作簿请替换示例中的 `release`。

```powershell
$url = uv run python -c "import sys,tomllib; print(tomllib.load(open(sys.argv[1], 'rb'))['workbooks']['release']['url'])" $cfg
./scripts/start-browser.ps1 -Url $url
```

脚本默认启动 Chrome，使用 `.state/browser` 作为独立用户目录。使用 Edge 时可传入 `-BrowserPath 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'`。在该窗口手动登录并确认工作簿可编辑。模板中的 `state_dir` 指向项目的 `.state`，与该脚本一致。

- 托管模式下关闭登录窗口，等浏览器退出后启动服务。若会话过期需重新登录。
- 外部模式下保持专用浏览器开启，显式配置 `cdp_url`。若已有有效登录会话，可关闭交互窗口后使用 `./scripts/start-browser.ps1 -Headless` 在后台启动，再连接该端口。

| 参数 | 何时调整 |
| --- | --- |
| `cdp_url` | 外部模式示例 `http://127.0.0.1:9222`，端口与脚本 `-Port` 对应。只连接本机 |
| `frame_selector` | Excel 编辑器的 iframe 定位，页面布局变化时核实 |
| `sheet_tab_template` | 工作表标签的可访问名称，例如 `工作表 {sheet}`。应匹配当前界面语言 |
| `timeout_ms` | 等待浏览器操作的毫秒数，默认 30000 |

## 核对工作表

先检查表头。将本机配置路径填入 [MCP 客户端](../client.md) 后，用相同参数检查客户端实际连接的工作表。

```powershell
uv run sheet-bridge --config $cfg call inspect_workbook --args '{"workbook_id":"release","sheet_id":"sd"}'
```

分支管理工作簿的四张表使用下列映射。扫描结束行随数据增长调整，实际范围以当前加载的配置为准。

| 工作表 ID | 标签 | 唯一键 | 版本字段对应表头 |
| --- | --- | --- | --- |
| `sd` | SD | `branch` | 发布版本 |
| `md` | MD | `branch` | 发布版本 |
| `yimm` | YIMM | `branch` | 发布版本 |
| `frontend` | 前端 | `page` ＋ `version` | 签入版本号 |

这些表以第 2 行作为表头，从第 3 行开始读取。新增 MD、YIMM 时应分别配置各自的 `title`、列和扫描窗口。DpackFlow 负责确定登记时机和字段取值。

## 常见问题

- `BROWSER_UNAVAILABLE` 时，托管模式检查 Chrome 安装路径和用户目录是否被占用，外部模式检查浏览器及端口。
- `RANGE_UNAVAILABLE` 或 `FIND_INCOMPLETE` 表示无法核实区域或查找结果。参考[快速定位](../development/implementation/query.md)在副本检查，避免把读取失败当作空表。
- 对需要菜单操作的字段，在对应工作表中设置 `dropdown_columns = ["status"]`，并在 `allowed_values` 声明允许值。
- `LOGIN_REQUIRED` 或 `LOGIN_OR_LAYOUT_REQUIRED` 时，在专用窗口检查登录、编辑权限、页面语言和工作表标签。
- `HEADER_MISMATCH` 时核对 `header_row`、`max_columns` 和实际表头，不能通过猜测列号继续写入。
- 若写入后返回 `OPERATION_UNCERTAIN`，用原编号[查操作结果](../tools/get-operation.md)，再核对当前行。
