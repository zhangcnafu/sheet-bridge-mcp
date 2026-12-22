# 项目架构

## 1. 项目定位

SheetBridge 将“在线表格的操作方法”和“业务场景的填写规则”分开。Agent 通过 MCP 提交结构化参数，服务从配置定位工作簿和字段，再由对应平台适配器执行。

第一版支持本地 JSON 示例和 Excel Online。接口为增加其他平台预留边界，尚未内置 Google Sheets、飞书或其他站点的写入适配器。

## 2. 目录树

```text
sheet-bridge-mcp/
├─ src/sheet_bridge/
│  ├─ __init__.py            # 包版本
│  ├─ cli.py                 # stdio 服务、配置检查、本地工具调用
│  ├─ server.py              # 六个 MCP 工具及错误边界
│  ├─ config.py              # TOML 加载、配置验证、路径解析
│  ├─ service.py             # 记录查询、新增、更新、唯一键和回读
│  ├─ journal.py             # SQLite 请求幂等及写入状态
│  ├─ errors.py              # 面向调用者的稳定错误码
│  └─ adapters/
│     ├─ base.py             # 单元格操作协议
│     ├─ local_json.py       # 离线示例适配器
│     └─ excel_web.py        # Scrapling + Excel 可见控件适配器
├─ config/
│  ├─ workbooks.toml         # 默认离线示例配置
│  ├─ excel-web.example.toml # Excel Online 配置模板
│  └─ branch-version-management.local.toml # 本机实际配置，Git 忽略
├─ skills/
│  └─ branch-version-management/
│     └─ SKILL.md            # 正式分支及版本管理规则
├─ examples/
│  ├─ workbook.json          # 本地种子数据
│  ├─ append-task.json       # 新增工具参数示例
│  ├─ update-task.json       # 更新工具参数示例
│  ├─ codex.toml             # Codex MCP 配置示例
│  └─ mcp.json               # 通用 MCP 客户端配置示例
├─ scripts/
│  ├─ start-browser.ps1     # 启动专用登录浏览器
│  ├─ check-mcp.py          # MCP 协议联调
│  └─ check-browser.py      # Scrapling 适配器本地联调
├─ tests/
│  ├─ test_records.py       # 关键记录读写行为检查
│  └─ fixtures/
│     └─ excel-editor.html  # 本地 Excel 编辑控件模拟页面
├─ docs/
│  ├─ .vitepress/config.ts   # 两个顶部入口、侧栏和本地搜索
│  ├─ index.md              # 文档首页
│  ├─ getting-started.md     # 开始使用
│  ├─ skills/
│  │  └─ branch-version-management.md # 每个 Skill 独立使用说明
│  └─ development/
│     ├─ architecture.md    # 本文
│     └─ implementation.md  # 实现逻辑
├─ pyproject.toml            # Python 包、依赖、CLI 和检查配置
├─ uv.lock                   # Python 依赖锁文件
├─ package.json              # VitePress 脚本和前端依赖
├─ pnpm-lock.yaml            # 文档依赖锁文件
└─ README.md                 # 项目入口
```

### 2.1 src/：MCP 服务与平台适配器

`src/sheet_bridge/` 是 Python 包。`cli.py` 提供启动服务、检查配置和本地调用入口；`server.py` 注册 MCP 工具；`config.py` 加载和验证表格配置；`service.py` 处理查询、新增、更新及回读；`journal.py` 保存请求状态；`errors.py` 定义稳定错误码。

`adapters/` 封装不同平台的单元格操作。`base.py` 定义协议，`local_json.py` 支持离线运行，`excel_web.py` 使用 Scrapling 操作 Excel Online。修改通用读写行为时进入记录层；页面控件变化或新增平台时修改适配器。

### 2.2 config/：工作簿结构与定位

`workbooks.toml` 是默认的可运行离线配置；`excel-web.example.toml` 是 Excel 网页适配器的配置模板，文件名中的 `example` 表示示例。`branch-version-management.local.toml` 是当前“分支及版本管理”的实际配置，注册 SD、MD、YIMM、前端四张工作表，使用已核对的 URL、表头、唯一键和标签。

`.local.toml` 表示本地配置，已通过 `config/*.local.toml` 排除提交；克隆仓库后需要自行创建。配置描述工作簿 URL、平台类型、工作表名称、表头映射、唯一键、必填项、允许值和扫描范围。

接入实际表格时，复制示例为 `config/workbooks.local.toml` 并按实际结构调整，通过 `--config` 指定。只变更表格地址、列名或状态选项时，通常调整配置即可。`config/*.local.toml` 被 Git 忽略。

### 2.3 skills/：正式业务场景规则

根目录 `skills/` 保存项目正式维护的 Skill，每个场景使用独立目录和 `SKILL.md`。`skills/branch-version-management/SKILL.md` 负责分支及版本管理：选择后端或前端工作表、查询重复记录、决定新增或更新、处理状态和报告结果。

新增业务流程时在这里增加 Skill；同一流程可以复用到多张表。Skill 使用配置中的工作簿 ID、工作表 ID 和字段键，实际列位置交由工具解析。目录中的 Skill 需要在客户端安装或配置引用后才能使用，MCP 服务不会自动加载它们。

### 2.4 examples/：示例数据与调用方式

`workbook.json` 是离线演示的种子数据；`append-task.json` 和 `update-task.json` 展示工具参数，可通过 CLI 的 `--args-file` 调用；`codex.toml` 和 `mcp.json` 分别展示 Codex 与通用 MCP 客户端的接入配置。

这里仅保存供学习、复制和演示的文件。新增调用示例放在此处；正式场景规则在 `skills/` 中维护。离线示例运行时把数据写入 `.state/`，保留种子文件供重复演示。

### 2.5 scripts/：浏览器启动与联调程序

`start-browser.ps1` 启动带专用用户目录和本机 CDP 端口的浏览器，供用户完成登录，并供 Excel 适配器复用会话。

`check-mcp.py` 检查工具注册、输出结构和 stdio 通信；`check-browser.py` 启动临时浏览器，通过本地模拟页面检查 Scrapling 适配器。这些脚本由命令行执行，分别用于在线接入准备和开发联调；日常表格读写由 `src/` 中的服务完成。

### 2.6 tests/：行为检查与页面夹具

`test_records.py` 覆盖记录层的重复请求、重复记录、预览、原值冲突和写入中断等行为。`fixtures/excel-editor.html` 模拟名称框、公式栏、工作表标签及保存状态，供浏览器联调脚本使用。

调整记录层行为时更新相关检查；修改模拟控件时同步核对适配器联调。模拟页面检查通过后，真实站点的登录、权限与保存行为仍需在实际工作簿副本中确认。

### 2.7 docs/：VitePress 项目文档

`index.md` 是文档首页，`getting-started.md` 说明安装和使用；`skills/` 为每个 Skill 提供独立说明页，当前有 `branch-version-management.md`。`development/architecture.md` 解释目录、技术栈和模块边界，`development/implementation.md` 按章节说明实现逻辑。

`.vitepress/config.ts` 管理顶部导航、侧栏、搜索和页内目录。顶部保持“开始使用”和“开发指南”两个入口，侧栏增加一级“Skills”并列出各 Skill 页面；二级和三级标题会出现在页内目录中。新增章节直接维护 Markdown，增加独立页面时同步更新侧栏。

### 2.8 根目录配置与运行时目录

`pyproject.toml` 管理 Python 包、依赖、CLI 和检查配置，`uv.lock` 固定 Python 依赖；`package.json` 定义 VitePress 命令与文档依赖，`pnpm-lock.yaml` 固定文档工具链；`.python-version` 指定 Python 版本，`README.md` 提供仓库使用入口。

`.state/` 是运行时目录，保存示例结果、专用浏览器用户目录、文件锁和 SQLite 操作日志。`.venv/`、`node_modules/` 以及 `docs/.vitepress/cache/`、`docs/.vitepress/dist/` 是环境或构建产物。这些目录均被 Git 忽略，由安装、运行或构建命令生成。

## 3. 技术栈

| 技术 | 作用 | 选择原因 |
| --- | --- | --- |
| Python 3.12+ | 运行时 | 标准库提供 TOML、SQLite 和 CLI 能力 |
| MCP Python SDK 2.x | 工具协议 | 从类型标注生成工具 schema，使用 stdio 接入客户端 |
| Scrapling 0.5.x | 浏览器会话 | RemoteSession 连接本机已登录的专用浏览器 |
| Patchright Page API | 页面交互 | 使用 Scrapling 会话公开的页面控件接口 |
| Pydantic 2 | 配置验证 | 早期发现错误字段、无效范围和唯一键配置 |
| SQLite | 操作日志 | 在重启后保留请求 ID 与写入结果 |
| filelock | 本地协调 | 同一工作簿的工具调用串行执行 |
| uv | Python 开发环境 | 管理解释器、依赖和锁文件 |
| VitePress 1.6 / Vue 3 | 项目文档 | Markdown 页面、侧栏、本地搜索、静态构建 |
| pnpm / Node.js 22+ | 文档工具链 | 安装和构建文档站点 |

参考：[MCP SDK](https://py.sdk.modelcontextprotocol.io/)、[Scrapling Remote Sessions](https://scrapling.readthedocs.io/en/latest/fetching/stealthy.html#remote-sessions)、[VitePress](https://vitepress.dev/guide/getting-started)。

## 4. 模块职责

### MCP 层

`server.py` 定义工具参数和紧凑返回值，将完整同步浏览器调用交给工作线程，避免在异步事件循环中直接运行同步浏览器 API。stdio 的 stdout 专用于协议，日志走 stderr。

### 业务无关的记录层

`service.py` 处理配置字段验证、列解析、精确匹配、重复检查、预期值对比、保存和回读。这里不包含“发布完毕应填什么日期”之类的场景规则。

### 平台适配层

适配器暴露 `read_cell`、`write_cell`、`flush`。Excel 适配器只操作工作表选项卡、名称框、公式栏和保存状态。JSON 适配器用于无网络运行和确定性的验证。

### 场景层

根目录 `skills/` 中的正式 Skill 解释用户目标，选择表格、构造字段、决定新增还是更新。Skill 不持有 DOM 选择器，也不负责推断列号。

## 5. 数据流

```text
Agent / CLI
    │ workbook_id + sheet_id + 字段 + request_id
    ▼
MCP 工具 → SheetBridge 记录层 → 表格配置
                  │
                  ├─ 文件锁：同一工作簿串行
                  ├─ SQLite：请求状态与已验证结果
                  ▼
          local_json / excel_web
                  │
             写入 → 保存 → 回读
                  ▼
       行号、修改字段、verified 或错误码
```

## 6. 扩展平台

新增平台时实现单元格协议和上下文管理器，再在配置模型与适配器选择处注册。若平台提供官方 API，可让适配器内部使用批量读写；MCP 工具和业务 Skill 无需随之改变。

新增业务表通常只增加一个表格配置；新增业务流程通常增加一个 Skill。页面结构发生变化时修改平台适配器。

## 7. 当前边界

工作簿和扫描范围由本地配置注册，客户端不能传任意 URL 操作其他站点。服务目前以本地 stdio 运行，不开放远程 HTTP 服务。浏览器登录状态由用户管理，工具不导出会话凭据。

全局协作冲突、跨工作表事务、大表批量性能和更多平台适配器是后续扩展点。当前文件锁不能替代远程协作锁，SQLite 日志也不构成 Excel 的事务回滚。
