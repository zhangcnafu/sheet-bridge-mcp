# 测试与验证

## 记录服务和 MCP 协议

在项目根目录执行，使用临时数据验证，避免把测试请求发往实际工作簿。

```powershell
uv sync --locked
uv run ruff check .
uv run pytest
uv run python scripts/check-mcp.py
```

`tests/test_records.py` 覆盖重复请求、重复记录、预览、原值冲突、唯一键变更、表头错误、未映射列占用、并发写入、返回字段和写入中断。`scripts/check-mcp.py` 检查进程内和 stdio 子进程的工具注册、参数与结构化返回。

## 条件定位和批量更新

`tests/test_records.py` 检查实际读取范围、分散命中合并、预览、重复键、行排序、并发请求、外部改动、部分成功重放和中断后禁止重试。下面的脚本在临时目录创建独立的 2,000 行 JSON 工作簿，经 MCP 分页查询并批量更新，再检查保存后的每一行。

```powershell
uv run --locked --with tiktoken python -X utf8 scripts/check-batch.py
```

用例含零命中、5、15、80、150 条命中和查询后被同事修改的冲突。输出与统计口径见[场景实测](./token-usage.md#场景实测)。`tiktoken` 仅用于测量。

## 浏览器模拟

```powershell
uv run python scripts/check-browser.py
```

使用临时目录、随机本机端口和无头 Chrome，在 `tests/fixtures/excel-editor.html` 生成 200 条模拟记录。脚本不加载业务 TOML 或复用现有浏览器。检查 5 次操作只打开 1 次页面、3 次 MCP 查询仍复用页面、按状态补读、批量下拉写入、原值冲突、原生查找、空闲释放和关闭复用。另启一个随机本机端口的临时浏览器，检查外部 CDP 模式能重建已关闭的页面并保留无关标签。打印耗时及[响应字节数](./token-usage.md)，本地模拟耗时不代表线上性能。默认使用 Chrome，可传入 `--browser` 指定浏览器路径。模拟测试不涉及 Microsoft 登录。实际工作簿的协作冲突和单元格类型转换需要另用副本验证。

## 文档站

安装 Node.js 22+ 和 pnpm。首次运行 `pnpm install --frozen-lockfile`，按需要选择开发或构建预览。

| 命令 | 作用 |
| --- | --- |
| `pnpm docs:dev` | 启动开发站，访问 `http://localhost:5174` |
| `pnpm docs:build` | 构建静态站点到 `docs/.vitepress/dist/` |
| `pnpm docs:preview` | 预览已构建内容，访问 `http://localhost:4174` |

同一局域网的其他电脑可将 `localhost` 换成文档服务器的 IP。端口被占用时先检查已有服务。文档端口、MCP stdio 和本机浏览器调试端口彼此独立。

新增页面后同步维护 `docs/.vitepress/config.ts` 中的侧栏。新增工具时，在 `docs/tools/` 记录功能、调用示例、参数、返回、实现和注意事项，示例使用离线数据。
