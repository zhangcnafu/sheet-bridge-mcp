# 分支及版本管理

用于登记后端分支与前端页面版本，并在 UAT 测试、分支合并和生产部署后更新记录。正式规则维护在 `skills/branch-version-management/SKILL.md`。

## 1. 配置文件与工作表

当前工作站使用 `config/branch-version-management.local.toml`，已填写“分支及版本管理”工作簿的实际 SharePoint 地址，并核对四张工作表的表头和标签。工作簿 ID 为 `release`。

| 工作表 ID | 在线名称 | 唯一键 | 当前扫描范围 |
| --- | --- | --- | --- |
| `sd` | SD | `branch` | 第 3～200 行 |
| `md` | MD | `branch` | 第 3～150 行 |
| `yimm` | YIMM | `branch` | 第 3～150 行 |
| `frontend` | 前端 | `page + version` | 第 3～350 行 |

表头位于第 2 行。扫描范围覆盖当前记录并预留空行；记录接近边界时，在实际配置中扩大 `scan_end_row`，确保范围覆盖整张业务表。读取和查重不覆盖窗口之外的数据。

### 为什么有 example 和 local

- `config/excel-web.example.toml`：Excel 网页适配器的配置模板，使用占位 URL，供接入其他表格时复制。
- `config/branch-version-management.local.toml`：当前业务的实际配置，带真实 URL、表头映射和工作表选项。
- `.gitignore` 中的 `config/*.local.toml` 排除本地配置；它不会随仓库分发。换电脑或克隆仓库后，需要重新创建并填入实际内容。

`local` 只是文件命名约定，服务不会自动发现它。启动时通过 `--config` 显式指定。

## 2. 启动与客户端接入

以下命令在项目根目录执行：

```powershell
uv sync
uv run sheet-bridge --config config/branch-version-management.local.toml check
uv run sheet-bridge --config config/branch-version-management.local.toml call list_workbooks

# 从本地配置取得实际地址，启动专用浏览器
$workbookUrl = uv run python -c "import tomllib; print(tomllib.load(open('config/branch-version-management.local.toml', 'rb'))['workbooks']['release']['url'])"
./scripts/start-browser.ps1 -Url $workbookUrl
```

在打开的专用浏览器中完成 Microsoft 登录并确认工作簿可编辑。普通 Chrome 标签页的登录状态不会自动同步到该浏览器；CDP 默认地址是 `http://127.0.0.1:9222`，需要与本地配置一致。

先进行只读表头检查：

```powershell
uv run sheet-bridge --config config/branch-version-management.local.toml call inspect_workbook --args-file examples/inspect-branch-version-management.json
```

该参数文件检查 `release.sd`。其他工作表使用相同工具，分别传入 `md`、`yimm`、`frontend`。配置检查不连接浏览器；在线表头检查通过后再执行实际写入。

Codex MCP 配置：

```toml
[mcp_servers.sheet_bridge]
command = "uv"
args = ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/branch-version-management.local.toml", "serve"]
```

将目录调整为本机位置。把 `skills/branch-version-management/` 安装到客户端支持的 Skill 目录，或配置路径引用；然后可要求 Agent：

> 使用 branch-version-management，把 #23888 的 SD 分支登记为待测试，优先级按默认规则填写。

## 3. 字段对应关系

### 后端：SD、MD、YIMM

| 工具字段 | 在线表头 | 用途 |
| --- | --- | --- |
| `description` | Bug/Feature 描述 | `#票号 简述` |
| `priority` | 优先级 | 通常 MEDIUM；当天发布 HIGH |
| `owner` | 负责人 | 任务中确认的负责人 |
| `branch` | 分支名 | 查重和更新的唯一键 |
| `status` | 状态 | 按实际阶段选择 |
| `version` | 发布版本 | 本次生产部署实际使用的完整 tag |
| `released_at` | 发布日期(GMT+8) | 实际生产部署完成日期或时间 |
| `note` | 备注 | 补充说明 |

### 前端

前端使用 `description` →“功能描述”、`page` →“影响范围”、`version` →“签入版本号”、`production` →“生产使用”。`page + version` 共同定位记录，其余字段对应优先级、负责人、状态、发布日期和备注。

前端 `version` 是页面签入版本号；后端 `version` 是生产发布 tag。更新生产发布日期时保留前端页面版本号。

## 4. 登记流程

### 新增与更新

先用 `read_rows` 按唯一键查重：没有记录则新增，唯一匹配则更新并传入 `expected` 原值。每个逻辑写入使用稳定的 `request_id`；成功保存并回读得到 `verified=true` 后，才报告完成。

### UAT 测试

SD、MD、YIMM 的“待测试”表示本地开发测试已完成，已发布 UAT，等待 UAT 测试。前端使用“提交到 uat”；提交完成和部署成功需要分别核实。

### 生产发布

确认 main 对应的生产部署成功后，将本次涉及记录改为“发布完毕”，填写 GMT+8 的实际发布日期。SD、MD、YIMM 同时填写完整发布 tag，保留 tag 前缀。仅合并 main 或触发部署不代表发布完成。

优先级默认 `MEDIUM`；明确当天发布用 `HIGH`，本周发布用 `MEDIUM`。功能描述始终带票号，缺少票号、负责人或实际部署信息时先补齐。

## 5. 维护这个 Skill

业务规则改动维护 `skills/branch-version-management/SKILL.md`；URL、表头、标签或扫描范围变化维护本地 TOML；本页说明接入方法和字段含义。新增其他 Skill 时，在 `docs/skills/` 下新增独立页面，并登记到侧栏一级“Skills”。

发生 `OPERATION_UNCERTAIN` 时，先用原 `request_id` 调用 `get_operation` 并读取目标行，不通过更换请求 ID 重复新增。首次进行写入和保存联调应使用工作簿副本。
