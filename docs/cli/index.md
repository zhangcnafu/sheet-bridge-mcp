# CLI 命令总览

在终端使用 `sheet-bridge` 检查工作簿配置、启动 MCP 服务，或直接调用一个表格工具。只想查一张表时，用 `call` 即可，无需先启动 `serve`。

| 命令 | 适用场景 | 执行结果 |
| --- | --- | --- |
| [`sheet-bridge serve`](./serve.md) | 让 Codex 等 MCP 客户端使用工具 | 通过 stdio 持续接收请求 |
| [`sheet-bridge check`](./check.md) | 确认 TOML 能加载，查看已配置的 ID | 输出工作簿和工作表列表后退出 |
| [`sheet-bridge call`](./call.md) | 在终端查询、预览写入或更新记录 | 输出一次工具调用的 JSON 结果后退出 |

## 快速开始

完成[安装与配置](../getting-started.md)后，在项目根目录打开 PowerShell。下面两条命令使用仓库自带的离线示例，先检查配置，再读取工作表的实际表头。

```powershell
uv run sheet-bridge --config config/local-json.example.toml check
uv run sheet-bridge --config config/local-json.example.toml call inspect_workbook --args '{"workbook_id":"demo","sheet_id":"tasks"}'
```

## 命令格式

```text
sheet-bridge [--config <TOML 路径>] <子命令> [子命令参数]
```

CLI 使用 Typer 解析参数并生成帮助。文档用 `uv run` 调用项目虚拟环境里的 `sheet-bridge`。已激活该环境时可省略 `uv run`。

| 参数 | 说明 |
| --- | --- |
| `--config <路径>` | 可选，放在子命令前。省略时读取环境变量 `SHEET_BRIDGE_CONFIG`，未设置时使用 `config/local-json.example.toml` |
| `<子命令>` | 必填，选择 `serve`、`check` 或 `call` |
| `-h`、`--help` | 查看帮助。放在子命令后可查看该命令的参数 |

配置文件路径相对于当前工作目录解析。配置中引用的文件则相对于 TOML 所在目录解析。详见[工作簿配置说明](../workbooks/configuration.md)。

```powershell
uv run sheet-bridge --help
uv run sheet-bridge call --help
```

## 在脚本中判断结果

`check` 和 `call` 执行后，可在 PowerShell 中查看 `$LASTEXITCODE`。

| 退出码 | 含义 |
| --- | --- |
| `0` | 命令成功。写入时还需区分预览、历史重放和本次写入 |
| `1` | 配置、工具参数或操作失败。查看返回的 `error.code` 和 `error.message` |
| `2` | 命令格式错误，例如缺少工具名。终端会显示用法提示 |
