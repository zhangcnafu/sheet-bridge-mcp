---
layout: home
hero:
  name: SheetBridge
  text: 用结构化指令操作表格
  tagline: 把读取、新增和更新交给工具，把业务判断留给场景 Skill。
  actions:
    - theme: brand
      text: 开始使用
      link: /getting-started
    - theme: alt
      text: 开发指南
      link: /development/architecture
features:
  - title: 通用操作
    details: 六个 MCP 工具覆盖工作簿发现、结构检查、按条件读取、记录新增、记录更新和操作结果查询。
  - title: 配置表格
    details: URL、工作表、表头和业务唯一键写进 TOML。更换表格时保留相同的工具接口。
  - title: 编写场景 Skill
    details: 用发布登记、任务跟踪等场景描述填写规则，不把人员、状态和业务流程写进底层适配器。
  - title: 校验写入结果
    details: 写入前检查表头、唯一键和预期值，保存后回读。重复请求返回已验证结果；结果不明确时停止自动重试。
---

## 当前版本

提供可直接运行的本地 JSON 示例和 Excel Online 浏览器适配器。后者通过 Scrapling 连接本机专用浏览器，沿用用户手动完成的登录。其他在线表格平台需要增加适配器，不能仅更换 URL。

Excel Online 操作不具备数据库事务；管理范围由配置中的扫描窗口限定。首次接入新站点应先做只读检查，并用副本验证读写与保存行为。
