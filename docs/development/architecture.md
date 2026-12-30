# 系统架构与模块职责

`cli.py` 是 `sheet-bridge` 的统一启动入口。Typer 解析命令后，按子命令启动 MCP 服务、直接调用工具或检查配置。

<script setup>
import ArchitectureMap from '../.vitepress/theme/ArchitectureMap.vue'
</script>

## 系统架构图

<ArchitectureMap />

## 一次写入如何完成

1. **入口**　MCP 请求经 `server.py` 转交，终端的 `call` 命令由 `cli.py` 直接处理。两条路径都调用 `SheetBridge` 的 `append_record`、`update_record` 或 [batch_update_records](../tools/batch-update-records.md)。
2. **配置**　`config.py` 验证 TOML，按工作簿和工作表 ID 提供列映射、唯一键和允许值。`service.py` 锁定同一工作簿并核对实际表头。
3. **写入**　记录服务检查请求编号、目标行和原值，将待写信息存入 `journal.py` 管理的 SQLite 日志。适配器只写入变化的字段。
4. **核验**　适配器保存后，服务重新读取整行已映射字段。与预期一致才记为 `verified`。失败时通过 [get_operation](../tools/get-operation.md) 核对现场。

## 项目目录树

```text
sheet-bridge-mcp/
├─ src/sheet_bridge/
│  ├─ __init__.py            # 包版本
│  ├─ cli.py                 # Typer 统一入口，分发 serve、call、check
│  ├─ server.py              # 注册七个 MCP 工具，通过 stdio 接收请求
│  ├─ config.py              # TOML 加载、配置验证、路径解析
│  ├─ service.py             # 包含 7 个工具方法
│  ├─ key_index.py           # Excel 唯一键索引、实时校验与重建
│  ├─ batch.py               # 批量定位、原值校验、回读与汇总
│  ├─ journal.py             # SQLite 请求幂等及写入状态
│  ├─ errors.py              # 面向调用者的稳定错误码
│  └─ adapters/              # 平台适配层，负责单元格读写与保存
│     ├─ base.py             # SheetSession 协议，定义读、写、保存操作
│     ├─ local_json.py       # local_json → 本地 JSON 文件
│     └─ excel_web/         # Excel Online 适配器
│        ├─ __init__.py      # 导出 BrowserManager
│        ├─ browser.py       # 无头浏览器、页面复用与空闲释放
│        ├─ session.py       # 工作表选择、单元格定位、保存确认
│        ├─ reader.py        # 区域读取与查找
│        ├─ timing.py        # 可选的分阶段耗时日志
│        └─ writer.py        # 公式栏和下拉菜单写入
├─ config/
│  ├─ local-json.example.toml   # 本地 JSON 示例，默认配置
│  ├─ excel-web.example.toml    # Excel Online 配置模板
│  └─ branch-version.local.toml # 分支及版本管理的本机配置，Git 忽略
├─ skills/
│  └─ sheet-bridge/
│     └─ SKILL.md            # 通用读写和异常处理规则
├─ examples/
│  ├─ workbook.json          # 本地种子数据
│  ├─ append-task.json       # 新增工具参数示例
│  ├─ update-task.json       # 更新工具参数示例
│  ├─ codex.toml             # Codex MCP 配置示例
│  └─ mcp.json               # 通用 MCP 客户端配置示例
├─ scripts/
│  ├─ start-browser.ps1     # 启动专用登录浏览器
│  ├─ check-batch.py        # 独立工作簿批量更新及 Token 实测
│  ├─ check-mcp.py          # MCP 协议联调
│  └─ check-browser.py      # 隔离的浏览器联调
├─ tests/
│  ├─ test_excel_web.py     # 区域完整性、查找结果与浏览器默认配置
│  ├─ test_records.py       # 关键记录读写行为检查
│  └─ fixtures/
│     └─ excel-editor.html  # 本地 Excel 编辑控件模拟页面
├─ docs/
│  ├─ .vitepress/           # 导航、主题和交互式架构图
│  ├─ index.md              # 首页
│  ├─ overview.md           # 项目简介
│  ├─ getting-started.md    # 安装与配置
│  ├─ client.md             # MCP 客户端接入
│  ├─ workbooks/            # 配置与工作簿接入
│  ├─ tools/                # 工具总览与七篇工具说明
│  ├─ cli/                  # 命令总览与三个子命令的用法
│  ├─ skills/               # 通用 Skill 使用指南
│  └─ development/          # 架构、实现、适配器与测试
├─ pyproject.toml            # Python 包、依赖、CLI 和检查配置
├─ uv.lock                   # Python 依赖锁文件
├─ package.json              # VitePress 脚本和前端依赖
├─ pnpm-lock.yaml            # 文档依赖锁文件
└─ README.md                 # 项目入口
```

### 平台适配层

**记录服务决定改哪一行、哪些字段，适配层负责在目标平台上读写和保存。** `SheetBridge._with_sheet()` 根据工作簿的 `provider` 选择一个适配器。两个适配器都实现 `adapters/base.py` 中的 `SheetSession` 协议。

| 操作 | `local_json.py` · 本地 JSON | `excel_web/` · Excel Online |
| --- | --- | --- |
| 打开工作表 | `open_json_sheet()` 按表名打开本地副本 | `BrowserManager.run()` 复用页面，选择工作表 |
| `read_cell()` | 按行列取值 | 定位单元格，读取公式栏 |
| `read_range()` | 读取矩形区域 | 按选区查找非空单元格，核验数量与坐标 |
| `find()` | 按列精确匹配 | 在选定列查找，按完整值复核候选行 |
| `write_cell()` | 更新内存中的单元格 | 通过公式栏或下拉菜单提交修改 |
| `flush()` | 写入临时文件，再替换数据文件 | 等待 Excel 确认保存 |

例如，把任务状态从 `Todo` 改为 `Done` 时，`service.py` 按唯一键找到任务，核对原状态并确定状态列。选中的适配器写入 `Done` 并保存，记录服务再通过该适配器回读整行，核验结果。

在已有平台上[增加工作簿或工作表](../workbooks/multiple.md)只需调整配置。接入新平台时，参见[平台适配器接入步骤](./adapters.md#接入新平台)。

表格会话在本机完成定位和筛选。浏览器的操作次数影响耗时，模型接收的工具参数和结果影响 [Token 消耗](./token-usage.md)。

## 技术栈与扩展

| 组件 | 用途 |
| --- | --- |
| Python、uv、Pydantic | 运行环境、依赖、配置和参数验证 |
| Typer | 解析 CLI 子命令、选项和工具名，生成命令行帮助 |
| MCP SDK | 注册工具并返回结构化结果 |
| FileLock、SQLite | 协调本机写入，按请求编号保存执行记录 |
| Playwright | 管理 Chrome、连接本机 CDP，操作 Excel Online |
| VitePress、Vue、pnpm | 项目文档和交互式架构图 |

接入新表格时先改[工作簿配置](../workbooks/configuration.md)。更换平台时实现[适配器](./adapters.md)。通用操作步骤放在 [sheet-bridge Skill](../skills/sheet-bridge.md)，发布、测试等业务条件由调用方维护。
