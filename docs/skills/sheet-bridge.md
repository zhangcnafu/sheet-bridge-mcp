# 通用表格操作 Skill

`sheet-bridge` 指导 Agent 调用六个 MCP 工具，处理查询、查重、新增、更新和结果核验。已经有业务 Skill 的客户端可以直接调用 MCP，无需重复安装。

## 安装与验证

先完成 [MCP 客户端接入](../client.md)。准备 Node.js 和 npm，在 SheetBridge 仓库根目录执行以下命令。

```powershell
npx skills add ./skills/sheet-bridge -g -a codex -y
npx skills list -g -a codex
```

在新会话中用离线工作簿做一次只读检查。

> $sheet-bridge 查看 demo 的 tasks 工作表，列出状态为 Todo 的任务和负责人，不修改数据。

## 如何处理请求

| 请求 | 工具与判断 |
| --- | --- |
| 查看工作簿 | `list_workbooks` 获取 ID，`inspect_workbook` 核对结构 |
| 按条件查记录 | `read_rows` 使用字段键过滤，按需继续分页 |
| 新增记录 | 按完整唯一键查重，确认无匹配后用 `append_record` |
| 修改记录 | 唯一匹配后用 `update_record`，传入 `expected` 保护原值 |
| 核实上次操作 | `get_operation` 查询原请求，必要时回读目标行 |

写入成功时返回工作表、行号、变化字段和请求编号。预览与历史重放会单独标明。参见[工具调用示例](../tools/index.md)。

## 与 DpackFlow 配合

“发布后更新分支管理文档”由 DpackFlow 识别发布范围、核对部署结果、选取状态和日期。具体规则在 DpackFlow 项目的 `skills/dpack-flow/references/excel/branch-version.md`。SheetBridge 继续管理[工作簿配置](../workbooks/excel-online.md)和通用读写。

从旧版迁移时保留本机 TOML。确认 DpackFlow Skill 可用后，在客户端检查是否仍安装了旧的 `branch-version-management` 副本，避免同时使用两份业务规则。更新通用 Skill 时重新执行安装命令。
