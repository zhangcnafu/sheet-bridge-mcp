---
layout: home
hero:
  name: SheetBridge MCP
  text: 让 AI 按字段读写表格
  tagline: 用同一组 MCP 工具查询本地数据和 Excel Online，按唯一键更新记录，保存后逐行核验。
  actions:
    - theme: brand
      text: 运行离线示例
      link: /getting-started
    - theme: alt
      text: 查看六个工具
      link: /tools/
features:
  - title: 接入工作簿
    details: 用 TOML 定义工作表、表头和唯一键，一个服务可以管理多个工作簿。
    link: /workbooks/configuration
  - title: 在客户端使用
    details: 配置 stdio 服务，先列出工作簿，再核对实际列名与可用字段。
    link: /client
  - title: 预览与核验
    details: 写入前预览目标和差异，写入后回读。用原请求编号查询保存结果。
    link: /tools/get-operation
  - title: 通用表格操作
    details: 让 Skill 指导查询、查重和异常处理，业务项目维护各自的填写规则。
    link: /skills/sheet-bridge
---
