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
│  ├─ workbooks.toml         # 可直接运行的示例配置
│  └─ excel-web.example.toml # Excel Online 多工作表示例
├─ examples/
│  ├─ workbook.json          # 本地种子数据
│  ├─ append-task.json       # 新增工具参数
│  ├─ update-task.json       # 更新工具参数
│  ├─ codex.toml             # Codex MCP 配置示例
│  ├─ mcp.json               # 通用 MCP 客户端配置示例
│  └─ skills/release-registration/SKILL.md
├─ scripts/                  # 专用浏览器启动与演示检查
├─ tests/                    # 关键写入行为检查
├─ docs/
│  ├─ .vitepress/config.ts   # 两个顶部入口、侧栏和本地搜索
│  ├─ index.md              # 文档首页
│  ├─ getting-started.md     # 开始使用
│  └─ development/
│     ├─ architecture.md    # 本文
│     └─ implementation.md  # 实现逻辑
├─ pyproject.toml            # Python 包、依赖、CLI 和检查配置
├─ uv.lock                   # Python 依赖锁文件
├─ package.json              # VitePress 脚本和前端依赖
├─ pnpm-lock.yaml            # 文档依赖锁文件
└─ README.md                 # 项目入口
```

`.state/` 是运行时目录，不提交到 Git，包含示例结果、专用浏览器用户目录、文件锁和 SQLite 操作日志。`config/*.local.toml` 同样被忽略。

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

Skill 解释用户目标，选择表格、构造字段、决定新增还是更新。Skill 不持有 DOM 选择器，也不负责推断列号。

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
