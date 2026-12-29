# list_workbooks · 工作簿列表

## 功能说明

列出当前服务加载的工作簿、适配器和工作表 ID。首次接入或切换配置时从这里开始。

## 调用示例

```json
{}
```

## 参数

无需参数，传入空对象 `{}`。

## 返回结果

`workbooks` 中的 `id` 和 `sheets[].id` 分别用于后续调用的 `workbook_id` 和 `sheet_id`。`title` 是显示名称。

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

## 实现方式

遍历启动时加载的配置，仅返回注册信息。此步骤不打开浏览器，也不读取单元格。

## 注意事项

如果只看到 `demo`，检查客户端的 `--config` 参数并重启 MCP 服务。确认能打开表格还要调用 [inspect_workbook](./inspect-workbook.md)。
