# MCP 客户端接入

客户端使用 stdio 启动 `sheet-bridge serve`。客户端管理服务进程，标准输出用于协议消息，日志写入标准错误。文档站的端口不能用作 MCP 地址。

## Codex

将下列配置合并到用户目录的 `.codex/config.toml`，按实际位置调整仓库路径。如果已有同名服务，编辑原配置，保留正在使用的工作簿路径。

```toml
[mcp_servers.sheet_bridge]
command = "uv"
args = ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/local-json.example.toml", "serve"]
```

## 使用 JSON 的客户端

```json
{
  "mcpServers": {
    "sheet_bridge": {
      "command": "uv",
      "args": ["--directory", "D:/dev/YMH-Ohter/sheet-bridge-mcp", "run", "sheet-bridge", "--config", "config/local-json.example.toml", "serve"]
    }
  }
}
```

仓库内的 `examples/codex.toml` 和 `examples/mcp.json` 可直接复制调整。若客户端找不到 uv，先在 PowerShell 用 `(Get-Command uv).Source` 取得绝对路径。

## 验证连接

重新加载客户端，在新会话中提出只读请求。

> 用 SheetBridge 列出工作簿，检查 demo 的 tasks 表并返回字段键和唯一键。不要写入。

应看到四个字段键 `title`、`status`、`owner`、`note`，唯一键为 `title`。客户端直接提供[六个工具](./tools/index.md)，[通用 Skill](./skills/sheet-bridge.md)可以按需安装。

## 切换到实际工作簿

将 `--config` 指向本机工作簿配置。通用示例使用 `config/workbooks.local.toml`，分支及版本登记使用 `config/branch-version.local.toml`。重启服务，检查 `list_workbooks` 返回的实际 ID。在线表可使用[托管无头浏览器或外部连接](./workbooks/excel-online.md)。
