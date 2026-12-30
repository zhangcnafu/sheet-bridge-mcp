# sheet-bridge serve · 启动服务

启动 MCP 服务，让客户端通过标准输入和标准输出（stdio）调用[七个表格工具](../tools/index.md)。通常由客户端启动并管理该进程。

## 用法

```text
sheet-bridge [--config <TOML 路径>] serve
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `--config <路径>` | 可选，在 `serve` 前指定[工作簿配置](./index.md#命令格式) |
| `serve --help` | 显示帮助后退出 |

`serve` 使用 stdio，无需指定 IP 或端口。文档站的 `5174` 和 `4174` 仅用于浏览文档。

## 调用示例

在项目根目录手动启动离线服务，检查进程能否正常启动。

```powershell
uv run sheet-bridge --config config/local-json.example.toml serve
```

进程会等待客户端发送 MCP 消息。终端没有打印工作簿列表属于正常现象，手动启动时可按 `Ctrl+C` 停止。

## 客户端接入

在客户端中，启动程序填 `uv`，其余参数按顺序传入。下面的 Codex 示例使用 `--directory` 指定项目根目录，请按本机路径调整。

```toml
[mcp_servers.sheet_bridge]
command = "uv"
args = ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/local-json.example.toml", "serve"]
```

重新加载客户端后，调用 [`list_workbooks`](../tools/list-workbooks.md) 确认能看到 `demo` 和 `tasks`。其他客户端的配置见 [MCP 客户端接入](../client.md)。

## 实现方式与注意事项

`cli.py` 加载配置并创建记录服务，`server.py` 注册七个工具，再通过 stdio 处理请求。服务启动时读取配置，修改 TOML 后需重启对应的服务进程。接入在线表格时还需准备[Excel Online 浏览器配置](../workbooks/excel-online.md)。
