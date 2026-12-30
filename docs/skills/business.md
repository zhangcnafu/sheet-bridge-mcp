# 具体业务表格操作

业务项目在自己的 Skill 中定义何时更新表格、如何定位记录、各字段填什么。业务 Skill 可直接调用 [SheetBridge MCP](../client.md)，无需另外安装[通用表格操作 Skill](./sheet-bridge.md)。

## 分支管理文档示例

**更新《分支及版本管理》工作簿由 DpackFlow 项目中的 `dpack-flow` Skill 处理。** 它的入口是 `skills/dpack-flow/SKILL.md`，工作表、状态标签和登记规则维护在同一项目的 `skills/dpack-flow/references/excel/branch-version.md`。

> 本次 SD 已部署到生产环境，帮我更新分支管理文档。

1. **核对发布结果。** DpackFlow 从本次发布记录中确认涉及的分支、生产部署结果、完成时间和实际 Tag。仅合并到 `main` 或触发工作流时，不能登记为“发布完毕”。
2. **定位分支。** DpackFlow 通过 SheetBridge MCP 检查 `release` 工作簿的 `sd` 工作表，按分支名查找记录。没有匹配项或匹配多行时，先核实目标。
3. **更新并核验。** 确认生产部署成功后，DpackFlow 调用 [`update_record`](../tools/update-record.md)，带上原值，一次写入“发布完毕”、实际发布日期和完整 Tag。SheetBridge 保存并回读，核验成功后，DpackFlow 汇报工作表、行号和变更字段。

多条分支一起回填时，先按状态查询，逐条核对实际部署清单，再把确认成功的记录按工作表分组，调用 [批量更新](../tools/batch-update-records.md)。每条带上分支名、状态、发布日期和 Tag 的原值。对冲突分支单独核实，详见[场景实测](../development/token-usage.md#场景实测)。

这个示例使用 SD 后端工作表。前端按页面和签入版本号定位，发布后保留原签入版本号。具体填写条件以 DpackFlow 的工作表规则为准。
