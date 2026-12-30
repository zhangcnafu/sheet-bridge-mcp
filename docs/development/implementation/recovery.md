# 操作日志与异常恢复

## 请求编号与幂等

每次逻辑写入指定稳定的 `request_id`。SQLite 在 `state_dir/operations.sqlite3` 保存请求、状态和结果。已验证的同一请求可以直接返回历史结果，省去浏览器打开和工作簿查询。

| 状态 | 含义 | 下一步 |
| --- | --- | --- |
| `writing` | 已登记写入，仍在执行或进程曾中断 | 查日志并确认目标行，避免重复提交 |
| `verified` | 已保存且回读一致 | 相同参数重试会带 `replayed=true`，需要当前值时重新查表 |
| `completed` | 批量处理结束，有记录跳过 | 相同请求重放摘要，只核实 `details` 中的异常项 |
| `uncertain` | 写入、保存或回读未能确认 | 对照日志核实各字段，部分写入可能已生效 |

相同编号更换参数会触发 `REQUEST_ID_REUSED`。同一编号的未确认请求禁止自动重放。写入成功只返回结果摘要，单条写入待核实时保留 `before` 和 `after`。批量请求保留 `updates` 中的原值和目标值，捕获异常时还会记录 `cause`、`attempted_rows` 和 `summary`。尝试过的行号不代表已保存，需按唯一键核实。

## 写入中断时如何处理

1. 用原编号调用 [get_operation](../../tools/get-operation.md)。查不到时先确认编号和状态目录。
2. 按唯一键重新读取记录，比较原值、计划值和实际值。若已有部分字段修改，说明哪些已确认、哪些仍需核实。
3. 确认需要单独修正时才创建新操作。不要因为超时就改用新编号再次追加。

## 错误类别

| 错误码 | 排查方式 |
| --- | --- |
| `INVALID_CONFIG`、`PROFILE_NOT_FOUND` | 核对配置路径、工作簿与工作表 ID |
| `BROWSER_UNAVAILABLE`、`WORKBOOK_BUSY` | 核对浏览器路径、配置目录占用、CDP 端口或其他本机任务 |
| `NAVIGATION_TIMEOUT`、`WORKBOOK_UNAVAILABLE` | 查看导航耗时与 HTTP 状态，确认链接有效 |
| `CELL_SELECTION_FAILED` | 无法确认选区，检查名称框、当前标签和遮挡的对话框 |
| `LOGIN_REQUIRED`、`SHEET_NOT_READY` | 检查专用浏览器登录状态、编辑权限、页面语言和控件定位 |
| `HEADER_MISMATCH`、`INVALID_COLUMNS` | 核对实际表头、配置字段及 `fields` |
| `RANGE_UNAVAILABLE`、`FIND_INCOMPLETE` | 未能确认完整区域或查找结果，先在副本核实编辑器行为 |
| `DUPLICATE_RECORD`、`MATCH_NOT_UNIQUE` | 核对扫描范围及完整唯一键 |
| `VALUE_CONFLICT`、`ROW_CHANGED` | 重新读取，核对最新记录和原值 |
| `SCAN_RANGE_FULL` | 检查有效数据范围与可追加空间 |
| `REQUEST_ID_REUSED` | 查询原操作并核实参数 |
| `OPERATION_UNCERTAIN` | 不确定是否已保存，按上面的中断流程核实 |
