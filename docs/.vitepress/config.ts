import { fileURLToPath } from 'node:url'
import { defineConfig } from 'vitepress'

const sidebar = [
  {
    text: '开始使用',
    items: [
      { text: '项目简介', link: '/overview' },
      { text: '安装与配置', link: '/getting-started' },
      { text: 'MCP 客户端接入', link: '/client' }
    ]
  },
  {
    text: '项目架构',
    items: [
      { text: '系统架构与模块职责', link: '/development/architecture' },
      { text: 'Token 消耗与优化', link: '/development/token-usage' }
    ]
  },
  {
    text: '工作簿配置',
    items: [
      { text: '配置说明', link: '/workbooks/configuration' },
      { text: 'Excel Online 接入', link: '/workbooks/excel-online' },
      { text: '多工作簿与多工作表', link: '/workbooks/multiple' }
    ]
  },
  {
    text: 'MCP 工具',
    items: [
      { text: '工具总览', link: '/tools/' },
      { text: 'list_workbooks · 工作簿列表', link: '/tools/list-workbooks' },
      { text: 'inspect_workbook · 检查表结构', link: '/tools/inspect-workbook' },
      { text: 'read_rows · 查询记录', link: '/tools/read-rows' },
      { text: 'append_record · 新增记录', link: '/tools/append-record' },
      { text: 'update_record · 更新记录', link: '/tools/update-record' },
      { text: 'batch_update_records · 批量更新', link: '/tools/batch-update-records' },
      { text: 'get_operation · 查询操作结果', link: '/tools/get-operation' }
    ]
  },
  {
    text: 'CLI',
    items: [
      { text: '命令总览', link: '/cli/' },
      { text: 'sheet-bridge serve · 启动服务', link: '/cli/serve' },
      { text: 'sheet-bridge check · 检查配置', link: '/cli/check' },
      { text: 'sheet-bridge call · 调用工具', link: '/cli/call' }
    ]
  },
  {
    text: 'Skill',
    items: [
      { text: '通用表格操作', link: '/skills/sheet-bridge' },
      { text: '具体业务表格操作', link: '/skills/business' }
    ]
  },
  {
    text: '开发指南',
    items: [
      {
        text: '实现逻辑',
        link: '/development/implementation',
        collapsed: false,
        items: [
          { text: '启动配置与浏览器会话', link: '/development/implementation/session' },
          { text: '数据查询与快速定位', link: '/development/implementation/query' },
          { text: '记录写入与并发控制', link: '/development/implementation/write' },
          { text: '操作日志与异常恢复', link: '/development/implementation/recovery' }
        ]
      },
      { text: '平台适配器', link: '/development/adapters' },
      { text: '测试与验证', link: '/development/testing' }
    ]
  }
]

// 在首屏渲染前恢复桌面端目录宽度，与 SidebarTools 的范围保持一致。
const restoreSidebar = `
  try {
    const width = Number(localStorage.getItem('sheet-bridge.sidebar.width'))
    if (innerWidth >= 960 && width >= 260 && width <= 560) {
      const value = Math.min(width, innerWidth - 640)
      document.documentElement.style.setProperty('--vp-sidebar-width', value + 'px')
    }
  } catch {}
`

export default defineConfig({
  lang: 'zh-CN',
  title: 'SheetBridge',
  cleanUrls: true,
  description: 'SheetBridge MCP 通用表格操作、工作簿配置和工具手册',
  vite: {
    server: {
      host: '0.0.0.0',
      port: 5174,
      strictPort: true,
      fs: {
        allow: ['../', '../../node_modules/'].map(path => fileURLToPath(new URL(path, import.meta.url)))
      }
    }
  },
  lastUpdated: true,
  head: [['script', {}, restoreSidebar]],
  themeConfig: {
    nav: [
      { text: '首页', link: '/' },
      ...sidebar.map(({ text, items }) => {
        const pages = items.flatMap(item => 'items' in item ? [item, ...item.items] : [item])
        return {
          text,
          link: pages[0].link,
          activeMatch: '^(' + pages.map(item => item.link).join('|') + ')(?:\\.html)?$'
        }
      })
    ],
    sidebar,
    search: {
      provider: 'local',
      options: {
        translations: {
          button: { buttonText: '搜索文档', buttonAriaLabel: '搜索文档' },
          modal: {
            noResultsText: '没有找到相关文档',
            resetButtonTitle: '清除搜索条件',
            footer: { selectText: '选择', navigateText: '切换', closeText: '关闭' }
          }
        }
      }
    },
    outline: { level: [2, 3], label: '本页目录' },
    docFooter: { prev: '上一篇', next: '下一篇' },
    lastUpdated: { text: '最近更新' },
    darkModeSwitchLabel: '切换外观',
    sidebarMenuLabel: '文档目录',
    returnToTopLabel: '返回顶部'
  }
})
