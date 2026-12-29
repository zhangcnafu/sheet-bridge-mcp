# Excel Online 接入

SheetBridge 用 Scrapling 连接本机专用浏览器，使用已登录的 Microsoft 会话操作 SharePoint 中的 Excel 工作簿。先用工作簿副本验证表头、保存与回读。

## 准备配置

有现成的本机配置时直接使用。首次接入可从模板创建文件，调整 `url`、工作表名称、列映射和扫描范围。模板仅示范 SD、前端两张表。

```powershell
$cfg = 'config/workbooks.local.toml'
if (-not (Test-Path $cfg)) {
    Copy-Item 'config/excel-web.example.toml' $cfg
}
notepad $cfg
```

以下示例假设工作簿 ID 为 `release`。已配置分支管理工作簿的电脑可以直接设置 `$cfg = 'config/branch-version-management.local.toml'`。

```powershell
uv run sheet-bridge --config $cfg check
uv run sheet-bridge --config $cfg call list_workbooks
```

## 启动专用浏览器

从选定的配置读取工作簿 URL，用项目脚本启动浏览器。其他工作簿请替换示例中的 `release`。

```powershell
$url = uv run python -c "import sys,tomllib; print(tomllib.load(open(sys.argv[1], 'rb'))['workbooks']['release']['url'])" $cfg
./scripts/start-browser.ps1 -Url $url
```

脚本默认启动 Chrome，使用 `.state/browser` 作为独立用户目录。使用 Edge 时可传入 `-BrowserPath 'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'`。在该窗口手动登录并确认工作簿可编辑，保持窗口开启。

| 参数 | 何时调整 |
| --- | --- |
| `cdp_url` | 默认 `http://127.0.0.1:9222`，端口与脚本 `-Port` 对应。只连接本机 |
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

- `BROWSER_UNAVAILABLE` 时先检查专用浏览器是否运行、端口是否一致以及工作簿是否能打开。
- `LOGIN_REQUIRED` 或 `LOGIN_OR_LAYOUT_REQUIRED` 时，在专用窗口检查登录、编辑权限、页面语言和工作表标签。
- `HEADER_MISMATCH` 时核对 `header_row`、`max_columns` 和实际表头，不能通过猜测列号继续写入。
- 若写入后返回 `OPERATION_UNCERTAIN`，用原编号[查操作结果](../tools/get-operation.md)，再核对当前行。
