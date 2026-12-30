# 实现逻辑

SheetBridge 的七个工具共用记录服务。一次请求沿着下列路径处理，具体的平台操作由 [适配器](./adapters.md) 实现。

| 主题 | 解决的问题 | 主要模块 |
| --- | --- | --- |
| [启动配置与浏览器会话](./implementation/session.md) | 如何选择工作簿、后台启动并复用同一页面 | `config.py`、`browser.py`、`session.py` |
| [数据查询与快速定位](./implementation/query.md) | 如何校验表头、批量读取、定位唯一键并精简返回 | `service.py`、`reader.py` |
| [记录写入与并发控制](./implementation/write.md) | 如何追加、更新、检测冲突并核验保存结果 | `service.py`、`batch.py`、`writer.py`、`session.py` |
| [操作日志与异常恢复](./implementation/recovery.md) | 如何识别重复请求、查询不确定结果并处理错误 | `journal.py`、`errors.py` |

查阅 [MCP 工具手册](../tools/index.md) 可获得请求参数和返回示例。开发和演练使用[独立测试工作簿](./testing.md)。
