# sheet-bridge check · 检查配置

验证工作簿配置并列出已注册的工作簿和工作表 ID。这个命令不会打开浏览器，也不会读写工作表。

## 用法

```text
sheet-bridge [--config <TOML 路径>] check
```

## 参数

| 参数 | 说明 |
| --- | --- |
| `--config <路径>` | 可选，在 `check` 前指定要验证的 [TOML 文件](./index.md#命令格式) |
| `check --help` | 显示帮助后退出 |

## 调用示例

在项目根目录检查本地 JSON 示例。未设置 `SHEET_BRIDGE_CONFIG` 时，直接运行 `uv run sheet-bridge check` 也会加载同一份配置。

```powershell
uv run sheet-bridge --config config/local-json.example.toml check
```

如果已按 [Excel Online 接入](../workbooks/excel-online.md) 创建本机配置，可以在登录前先检查文件。

```powershell
uv run sheet-bridge --config config/workbooks.local.toml check
```

## 返回结果

离线示例返回以下内容。后续调用使用 `workbooks[].id` 作为 `workbook_id`，使用 `sheets[].id` 作为 `sheet_id`。

```json
{
  "ok": true,
  "workbooks": [
    {
      "id": "demo",
      "title": "Local example workbook",
      "provider": "local_json",
      "sheets": [
        {
          "id": "tasks",
          "title": "Tasks"
        }
      ]
    }
  ]
}
```

## 实现方式与注意事项

`config.py` 解析 TOML，检查工作表的行范围、字段映射和唯一键等配置。通过后，`cli.py` 调用 `list_workbooks()` 返回注册信息。文件不存在、TOML 格式错误或字段不符合要求时，返回 `INVALID_CONFIG`。

`check` 通过只代表配置能加载。要确认实际表头、工作表名称和访问权限，请用 [`sheet-bridge call`](./call.md) 调用 [`inspect_workbook`](../tools/inspect-workbook.md)。
