# 通用表格操作 Skill

`sheet-bridge` 指导 Agent 调用七个 MCP 工具，处理查询、查重、新增、更新和结果核验。已经有业务 Skill 的客户端可以直接调用 MCP，无需重复安装。

## 安装与验证

先完成 [MCP 客户端接入](../client.md)。准备 Node.js 和 npm，在 SheetBridge 仓库根目录执行以下命令。

```powershell
npx skills add ./skills/sheet-bridge -g -a codex -y
npx skills list -g -a codex
```

更新通用 Skill 时重新执行安装命令。安装后，在新会话中用离线工作簿做一次只读检查。

> $sheet-bridge 查看 demo 的 tasks 工作表，列出状态为 Todo 的任务和负责人，不修改数据。

## 如何处理请求

| 请求 | 工具与判断 |
| --- | --- |
| 查看工作簿 | `list_workbooks` 获取 ID，`inspect_workbook` 核对结构 |
| 按条件查记录 | `read_rows` 用 `filters` 过滤，`fields` 精简返回，按需继续分页 |
| 新增记录 | 按完整唯一键查重，确认无匹配后用 `append_record` |
| 修改记录 | 唯一匹配后用 `update_record`，传入 `expected` 保护原值 |
| 批量修改 | 先查询并核对范围，按完整唯一键和原值调用 [batch_update_records](../tools/batch-update-records.md)，汇报统计及异常项 |
| 核实上次操作 | `get_operation` 查询原请求，必要时回读目标行 |

单条写入成功时返回工作表、行号、变化字段和请求编号。预览与历史重放会单独标明。参见[工具调用示例](../tools/index.md)。

<span id="与-dpackflow-配合"></span>

需要按业务流程填写表格时，参见[具体业务表格操作](./business.md)。
