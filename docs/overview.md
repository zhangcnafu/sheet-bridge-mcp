# SheetBridge 项目简介

SheetBridge 将 AI 客户端发出的表格请求转换为可核验的记录操作。调用时使用工作簿 ID、工作表 ID 和字段键，服务负责定位对应单元格。

## 从哪里开始

| 目标 | 入口 |
| --- | --- |
| 第一次运行，先试一张本地表 | [安装与配置](./getting-started.md) |
| 在 Codex 或其他客户端使用六个工具 | [MCP 客户端接入](./client.md) |
| 连接 SharePoint 工作簿 | [Excel Online 接入](./workbooks/excel-online.md) |
| 查看参数、响应与错误处理 | [MCP 工具总览](./tools/index.md) |
| 在终端检查配置、启动服务或直接调用工具 | [CLI 命令总览](./cli/index.md) |
| 让 Agent 选择查询或更新步骤 | [通用表格操作 Skill](./skills/sheet-bridge.md) |

## 一次任务更新

> 把 Tasks 表中 “Read the guide” 的状态从 Todo 改为 Done，保留负责人和备注。

Agent 先确认表头和唯一键，再查找标题。找到唯一记录后，使用 `match` 指定标题、`expected` 核对原状态，只向 `values` 传入新状态。保存并回读一致后，返回行号和修改字段。如果其他人已经改过状态，服务会报告冲突。

## 谁决定更新什么

- **业务项目**决定哪些记录满足条件。例如 DpackFlow 根据实际部署结果选择分支和发布版本。
- **通用 Skill**指导 Agent 选择工具、核对记录和处理失败，可独立使用。已具备业务规则的客户端也可直接调用 MCP。
- **SheetBridge**依据表格配置执行操作。`local_json` 适合离线验证，`excel_web` 使用可复用的专用浏览器页面操作 Excel Online。

工具仅支持配置范围内的记录查询、新增和更新。没有删除、整表覆盖或公式写入接口。参见[系统架构](./development/architecture.md)。
