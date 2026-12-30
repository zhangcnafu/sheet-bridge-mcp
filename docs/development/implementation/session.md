# 启动配置与浏览器会话

## 启动与配置加载

Typer 从 `sheet-bridge` 分发子命令。配置路径依次取 `--config`、`SHEET_BRIDGE_CONFIG` 和 `config/local-json.example.toml`。相对配置路径基于进程工作目录，种子文件、数据文件和状态目录基于 TOML 所在目录。

Pydantic 拒绝未知参数并检查行号顺序、列名、唯一键、必填字段和允许值。工具只接收已登记的工作簿和工作表 ID。`check`、`list_workbooks` 和 `get_operation` 不需要启动 Chrome。

## 为什么连续调用可以只打开一次页面

`sheet-bridge serve` 在一个进程内共享 `SheetBridge` 和 `BrowserManager`。第一次请求 Excel 数据时，管理器启动一个工作线程。后续请求进入同一队列，避免不同线程同时操作 Playwright 或争抢同一页面的当前选区。

```text
inspect_workbook   打开页面 → 核对工作表与表头
read_rows          复用页面 → 读取最新数据 → 返回匹配项
update_record      复用页面 → 重新定位 → 检查原值 → 写入并回读
```

管理器按浏览器连接和工作簿 URL 保存自己打开的标签页。同一工作簿的不同工作表共用页面，每次调用都重新选择所需工作表并读取表头。**只复用页面，不跨请求缓存行号和单元格值。** 独立的 `sheet-bridge call` 进程执行完即释放资源。

## 无头运行与本机 CDP

| 模式 | 如何启动 | 谁负责关闭 |
| --- | --- | --- |
| 托管 | 省略 `cdp_url`，由 Playwright 按需启动 Chrome，默认无窗口 | 服务退出或空闲超时后关闭托管上下文 |
| 外部 | 显式指定本机 `cdp_url`，连接已启动的专用浏览器 | 仅关闭本服务创建的页面并断开连接，保留原浏览器 |

托管模式使用 `state_dir/browser` 保存独立的浏览器资料。登录仍受文件权限和账号策略约束。首次登录的操作步骤见 [Excel Online 接入](../../workbooks/excel-online.md)。

## 空闲释放与故障处理

`keep_alive=true` 时，工作线程等待下一次任务。整个浏览器队列连续空闲 `idle_timeout` 秒后释放页面和连接，默认 1800 秒。设为 `false` 时每次任务结束即清理。服务关闭时由 `SheetBridge.close()` 结束线程。

已关闭或地址发生变化的页面会在使用前重建。发生登录跳转、定位失败或写入结果不确定时，丢弃异常页面。下一次访问重新建立会话。写入失败后先[检查操作日志](./recovery.md)，避免重复提交。
