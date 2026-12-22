# SheetBridge MCP

面向 AI Agent 的通用表格操作工具。使用 **Python + MCP SDK + Scrapling**，将平台操作、表格配置和业务场景 Skill 分开。

```text
用户意图 → 场景 Skill → MCP 工具 → 表格配置 → 平台适配器 → 保存与回读
```

## 能做什么

| 工具 | 用途 |
| --- | --- |
| `list_workbooks` | 列出已配置工作簿和工作表 |
| `inspect_workbook` | 检查真实表头，返回列映射、唯一键和允许值 |
| `read_rows` | 按条件读取记录，返回有限行和继续读取位置 |
| `append_record` | 检查唯一键后新增，保存并回读 |
| `update_record` | 唯一匹配后更新，支持 expected 原值检查 |
| `get_operation` | 查询写入状态和不确定操作的目标行 |

当前适配器：`local_json`（离线示例）和 `excel_web`（Excel Online）。工具按配置的表格范围工作，不向模型返回整个页面。当前没有删除、公式写入、整表覆盖或任意网页脚本执行工具。

## 快速开始

需要 Python 3.12+、[uv](https://docs.astral.sh/uv/)。文档需要 Node.js 22+ 和 pnpm。

```powershell
uv sync
uv run sheet-bridge check
uv run sheet-bridge call list_workbooks
uv run sheet-bridge call append_record --args-file examples/append-task.json
uv run sheet-bridge call update_record --args-file examples/update-task.json
uv run sheet-bridge serve
```

默认使用本地示例，不连接在线账户。示例数据位于 `examples/workbook.json`；写入结果和操作日志保存在被 Git 忽略的 `.state/`。

## 连接 Excel Online

当前“分支及版本管理”使用 `config/branch-version-management.local.toml`，包含 SD、MD、YIMM、前端四张表的实际配置，已被 Git 忽略。使用方法见[分支及版本管理](docs/skills/branch-version-management.md)。

接入其他工作簿时：

1. 复制 `config/excel-web.example.toml` 为 `config/<场景名>.local.toml`，填写 URL、表头和扫描范围。`excel-web` 表示 Excel 网页适配器，`.example.toml` 表示配置示例，`.local.toml` 表示本地实际配置。下方命令以 `config/workbooks.local.toml` 为例。
2. 手动运行专用浏览器启动脚本，在打开的窗口完成 Microsoft 登录：

   ```powershell
   ./scripts/start-browser.ps1 -Url '你的工作簿 URL'
   ```

3. 在该浏览器中打开目标工作簿，确认可编辑。普通浏览器登录不会自动同步到专用配置目录。
4. 先验证配置和表头：

   ```powershell
   uv run sheet-bridge --config config/workbooks.local.toml check
   uv run sheet-bridge --config config/workbooks.local.toml serve
   ```

   MCP 客户端中调用 `inspect_workbook`，通过后再执行写入。网页界面、语言或表头不一致时需要调整配置或适配器；首次使用请在工作簿副本验证。

`scripts/start-browser.ps1` 也可用 `-BrowserPath` 指定 Edge。CDP 只连接本机；登录状态留在专用浏览器，工具不导出令牌或 Cookie。

## 接入 MCP 客户端

Codex 配置示例见 [`examples/codex.toml`](examples/codex.toml)，通用 MCP JSON 配置见 [`examples/mcp.json`](examples/mcp.json)。修改目录和 `--config` 路径后使用。

```toml
[mcp_servers.sheet_bridge]
command = "uv"
args = ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/workbooks.toml", "serve"]
```

服务使用 stdio，日志输出到 stderr。

## 场景 Skill 怎么放

正式维护的场景 Skill 放在根目录 `skills/<场景名>/SKILL.md`。目前提供 [分支及版本管理 Skill](skills/branch-version-management/SKILL.md)，可以服务 SD、MD、YIMM、前端多张工作表；具体 URL、表头和唯一键由 `config/` 管理。新增业务场景时在 `skills/` 下建立独立目录，按团队规则维护。

使用时，将对应场景目录复制到客户端支持的 Skill 目录，或按客户端能力配置引用；本项目不会自动安装或加载 Skill。

## 目录说明

```text
sheet-bridge-mcp/
├─ src/sheet_bridge/  # MCP 服务、记录操作和平台适配器
├─ config/            # 工作簿配置、表头映射和示例配置
├─ skills/            # 正式维护的业务场景 Skill
├─ examples/          # 示例数据、工具参数和客户端配置
├─ scripts/           # 浏览器启动、协议与适配器联调脚本
├─ tests/             # 自动化检查和模拟页面
└─ docs/              # VitePress 项目文档
```

`skills/` 中的规则用于指导 Agent 完成业务流程；`examples/` 中的文件供复制、修改或离线演示；`scripts/` 中的程序用于启动和联调。各目录的文件说明和修改时机见[项目架构的目录树章节](docs/development/architecture.md)。

## 文档

根目录 `docs/` 使用 VitePress，顶部保留「开始使用」和「开发指南」两个导航入口。侧栏新增一级「Skills」，每个 Skill 独立一篇说明。

```powershell
pnpm install
pnpm docs:dev
pnpm docs:build
pnpm docs:preview
```

- [开始使用](docs/getting-started.md)：配置、客户端接入、工具参数和场景 Skill。
- [分支及版本管理](docs/skills/branch-version-management.md)：实际配置、客户端接入、字段映射和 UAT / 生产登记。
- [项目架构](docs/development/architecture.md)：目录树、技术栈、模块职责、扩展方式。
- [实现逻辑](docs/development/implementation.md)：按章节解释发现、查询、写入、幂等、保存校验及失败处理。

## 开发检查

```powershell
uv run ruff check .
uv run pytest
uv run python scripts/check-mcp.py
# 可选：用临时浏览器和本地模拟页面验证 Scrapling 适配器
uv run python scripts/check-browser.py
pnpm docs:build
```

## 运行边界

- `scan_end_row` 是工具管理范围的明确边界。唯一键检查只覆盖这个窗口；接入时应覆盖目标表的全部记录并预留空行。
- Excel Online 使用可见控件逐单元格操作，适合小规模登记；大表会慢，尚未实现官方 API 批量适配器。
- 本地文件锁只协调本服务的操作，不能锁住其他协作者的浏览器。`expected` 和回读能发现一部分冲突，不提供全局原子性。
- 发生异常时可能已写入部分单元格。服务保留 `uncertain` 记录，不能保证自动回滚；先检查目标行，不要换 ID 盲目重试。
- 不处理登录、MFA 或验证码。需要时由用户在专用浏览器中完成。

技术参考：[MCP SDK](https://py.sdk.modelcontextprotocol.io/)、[Scrapling Remote Sessions](https://scrapling.readthedocs.io/en/latest/fetching/stealthy.html#remote-sessions)、[VitePress](https://vitepress.dev/)。
