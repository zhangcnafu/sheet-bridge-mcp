---
outline: [1, 2]
---

# Token 消耗与优化

同一份 200 行工作簿，查询一条任务和列出全部任务，可能都要检查 200 行数据。两者传给模型的信息量却相差很大。**浏览器要做多少动作决定一部分等待时间，客户端送入模型的内容决定这部分 Token 消耗。**

## 哪些操作会占用上下文

| 环节 | 影响 |
| --- | --- |
| 模型读取 Skill、工具定义和对话 | 计入模型实际读取的上下文，取决于客户端加载方式 |
| 模型生成 MCP 调用参数、解释结果 | 生成的内容消耗输出 Token |
| Python 选择工作表、读取区域、筛选、保存与回读 | 在本机运行，不逐个单元格调用模型 |
| 客户端把工具返回交给模型 | 返回的列、记录数、长备注和重复调用都会影响输入量 |
| SQLite 保存操作日志 | 日志留在本机，查询结果送入模型时才影响上下文 |

复用浏览器页面主要减少等待。要减少上下文，优先调整返回字段、查询条件、分页和调用次数。

## 查询结果的 Token 实测

用 `scripts/check-browser.py` 中的 200 条模拟任务还原 [read_rows](../tools/read-rows.md) 的返回内容。分别取前 100 条和仅命中第一条的结果，将 `structured_content` 序列化为紧凑的 UTF-8 JSON，再用 OpenAI `tiktoken` 的 `o200k_base` 编码计数。统计包含行号、分页信息和外层 JSON 字段。

| 返回字段 | 记录数 | JSON 大小 | Token 数 |
| --- | ---: | ---: | ---: |
| `title`、`status`、`owner`、`note` | 100 | 10,331 字节 | 3,119 |
| 仅 `status` | 100 | 3,849 字节 | 1,119 |
| `title`、`status`、`owner`、`note` | 1 | 156 字节 | 50 |
| 仅 `status` | 1 | 93 字节 | 30 |

同一批 100 条记录只返回 `status` 时，响应体积缩小约 63%，**少用 2,000 个 Token，降幅约 64.1%**。只查一条时，精简字段节省 20 个 Token。对于单条更新，先按唯一键缩小结果集，再保留核对身份和原值所需的字段。

## 如何减少重复调用

- **目标明确**　结合 `next_row` 确认结果唯一。若状态已符合要求，直接报告当前值。
- **需要更新**　向 [update_record](../tools/update-record.md) 传入完整唯一键、待改字段、`expected` 和稳定的请求编号。服务内部检查原值、保存并回读。正常成功无需再查整张表。
- **已有可信原值**　若目标、规则和操作均已明确，可直接发起带 `expected` 的更新。原值过期时停止，重新核实。
- **信息不足**　不清楚 ID 时用 `list_workbooks`，字段或选项不明时用 `inspect_workbook`。写入结果不确定时才查询 `get_operation` 并回读。节省调用时仍要保留必要的唯一性、权限和并发检查。

按非空条件定位时，`fields` 还能缩小补读的列范围。`filters`、唯一键校验与回读仍可使用未返回的字段。默认返回全部映射字段，兼容已有客户端。

# 场景实测

## 查询并更新一个分支要多少 Token

例如，将 SD 的 `hotfix/demo-stocktaking` 从「待测试」改为「测试通过」。只有一条记录匹配时，AI 只需要读到这一条记录和写入结果，表内其他分支不会进入返回内容。

向 [read_rows](../tools/read-rows.md) 传入以下参数。`limit: 2` 便于发现重复分支，返回一条且 `next_row` 为空时才确认扫描范围内只有一条匹配。

```json
{
  "workbook_id": "release",
  "sheet_id": "sd",
  "filters": {"branch": "hotfix/demo-stocktaking"},
  "fields": ["branch", "status"],
  "limit": 2
}
```

下面两份模拟返回按相同编码分别计数。查询结果为 **39 个 Token**。

```json
{"ok":true,"rows":[{"row":141,"values":{"branch":"hotfix/demo-stocktaking","status":"待测试"}}],"next_row":null,"scope_end_row":200}
```

确认原状态后，调用 [update_record](../tools/update-record.md)，用分支名匹配记录，传入 `expected: {"status":"待测试"}`。工具内部完成定位、保存和回读。写入成功的摘要为 **42 个 Token**。

```json
{"ok":true,"action":"update","workbook_id":"release","sheet_id":"sd","row":141,"request_id":"demo-status-001","changed_columns":["status"],"verified":true}
```

**这次示例的两份返回合计 81 个 Token**。分支名、请求编号、字段内容和编码都会影响计数。这里仅统计工具返回的 JSON，整次对话还会消耗 Skill、工具定义、调用参数、客户端封装、历史上下文和模型回复等部分的 Token。

## 批量把待发布的分支改为发布完毕

> 一张表有 2,000 条分支，要求把待发布的分支都改为发布完毕。会先定位吗？AI 收到多少行？

**先按状态定位，AI 只收到匹配的行。** 在 15 条待发布的测试中，[read_rows](../tools/read-rows.md) 返回 15 条，另 1,985 条不会出现在响应里。[batch_update_records](../tools/batch-update-records.md) 再返回一份摘要，成功的 15 条不会重复列出。

1. **定位**　用 `filters: {"status":"待发布"}`，设置 `limit: 100`。本地 JSON 每块最多读 256 行状态列。Excel Online 在状态列的指定范围内查找，再分组补读候选行并复核条件。只有命中行的指定字段进入查询结果，查找面板内容不会传给模型。
2. **确认范围**　用 `fields: ["branch","status","released_at","version"]` 取得分支名和三个待改字段的原值。先读完全部分页，再与生产部署成功清单核对。测试假设候选分支均已成功部署。真实发布只提交已核实的唯一键、实际日期和完整 Tag。
3. **批量回填**　每批最多 100 条。写前按唯一键重新定位并检查 `expected`，保存后回读，返回数量及异常明细。命中 150 条时，查询按 100、50 分两页，写入也分两批。每页默认 20 条，实际查询要看 `next_row` 是否为空，刚好满页时可能还需查询空页。

如果用户明确要求对所有匹配行执行同一种修改，且无需逐条确认部署清单，可以直接使用[按条件更新](../tools/batch-update-records.md#按条件更新)。服务内部查找、查重并复核原值，客户端收到统计和异常明细，无需在请求中重复列举成功记录的键和原值。下表统计的是先查询、再按清单写入的方式。

### 不同命中数的 Token 消耗

`scripts/check-batch.py` 在临时 JSON 工作簿中生成 2,000 条模拟分支，使用进程内 MCP 客户端实际调用两个工具。每组使用独立目录，按 `o200k_base` 分别统计紧凑 JSON。表中各列已跨页、跨批求和。

| 待发布行数 | 查询返回行数 | 查询＋写入次数 | 查询返回 Token | 写入返回 Token | 返回合计 | 调用参数 Token |
| ---: | ---: | :---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 1＋0 | 20 | 0 | 20 | 41 |
| 5 | 5 | 1＋1 | 162 | 47 | 209 | 335 |
| 15 | 15 | 1＋1 | 447 | 47 | 494 | 875 |
| 80 | 80 | 1＋1 | 2,300 | 47 | 2,347 | 4,385 |
| 150 | 100＋50 | 2＋2 | 4,316 | 94 | 4,410 | 8,231 |

15 条全部成功时，查询和写入返回共 **494 个 Token**。两次请求的参数另占 **875 个 Token**，其中批量写入参数占 834 个。每条都要发送分支名、原值和新值，因此成功摘要虽短，参数量仍随行数增长。两类数字均不含工具定义、客户端封装、历史上下文和最终答复。

### 有人同时改了一条怎么办

在查询后，模拟同事将 `hotfix/demo-0000` 从「待发布」改为「暂缓」。批量写入跳过该行，保留其状态、空发布日期和空 Tag，其余 14 条回读通过。下面是实际返回的 **66 个 Token**，与查询合计 **513 个 Token**。模拟同事的操作不计入本次调用。

```json
{"ok":false,"request_id":"demo-batch-1","requested":15,"matched":15,"updated":14,"unchanged":0,"conflicts":1,"failed":0,"details":[{"match":{"branch":"hotfix/demo-0000"},"code":"VALUE_CONFLICT"}],"verified":false}
```

`ok: false` 表示整批未全部成功，已核验的 14 条仍然有效。只需重新核对冲突分支。Excel Online 没有跨客户端的整批锁，检查和落笔之间仍可能发生变化，详见[并发控制](./implementation/write.md)。

## 如何复测

```powershell
uv run --locked python scripts/check-browser.py
uv run --locked --with tiktoken python -X utf8 scripts/check-batch.py
```

第二条命令输出各组命中数、分页条数和每次调用的 `(参数 Token, 返回 Token)`。第一条命令的 `100 rows JSON bytes (all/status)` 一行报告 JSON 字节数。需要计算 Token 时，可在装有 `tiktoken` 的独立环境中用下面的函数统计每份返回。参数 `result` 为反序列化后的 JSON 对象，示例中的排版和换行不参与计数。

```python
import json

import tiktoken

encoding = tiktoken.get_encoding("o200k_base")


def measure(result):
    text = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
    return len(text.encode("utf-8")), len(encoding.encode_ordinary(text))
```

若要比较实际 Token，固定模型和客户端，在独立的新会话中执行相同任务，分别记录输入、输出、缓存命中和工具调用次数。用客户端提供的用量记录比较结果，另外计时页面首次打开与后续查询。更多细节见[测试与验证](./testing.md)。
