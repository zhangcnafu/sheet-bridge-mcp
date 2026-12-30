# 平台适配器

记录服务按工作簿的 `provider` 选择会话。`adapters/base.py` 中的 `SheetSession` 约定从 1 开始的行列坐标，矩形包含两端。配置校验、业务字段匹配、操作日志和冲突处理由记录服务统一执行。

| 操作 | `local_json` | `excel_web` |
| --- | --- | --- |
| 打开工作表 | 优先读取本地工作副本，首次读取种子文件 | 在浏览器工作线程上取得工作簿页面并选择工作表 |
| `read_cell` | 按行列取值 | 通过名称框定位并读取公式栏 |
| `read_range` | 返回二维文本数组 | 通过选区查找还原矩形，核对工作表、地址和结果总数 |
| `find` | 在指定列按原值精确匹配 | 在条件列内查找，按完整值核对候选行 |
| `write_cell` | 修改内存工作副本 | 通过公式栏或下拉菜单提交 |
| `flush` | 临时文件替换工作副本 | 等待连续两次确认已保存 |

## Excel Online 适配器

`adapters/excel_web/` 封装页面操作。`__init__.py` 导出 `BrowserManager`，服务对外提供七个工具。

- [浏览器与会话](./implementation/session.md)　`browser.py` 管理工作线程、专用浏览器和页面生命周期。`session.py` 负责选表、定位和确认保存。
- [查询与快速定位](./implementation/query.md)　`reader.py` 负责矩形读取、解析及精确查找。只有能确认范围完整时才返回数据。
- [写入与并发](./implementation/write.md)　`writer.py` 负责针对单元格提交修改。目标定位和并发检查由记录服务执行。

## 接入新平台

1. 在 `config.py` 注册提供方及必填配置。
2. 实现 `SheetSession`，确保读取结果有稳定的行号，查找保留所有匹配项，保存失败时抛出明确错误。
3. 更新 `service.py` 的 `_with_sheet` 分派逻辑，复用字段映射、文件锁、日志和回读流程。
4. 通过独立数据测试重复键、空行占用、原值冲突、保存超时和回读不一致。接入同一平台的[多个工作簿](../workbooks/multiple.md)只需增加配置。
