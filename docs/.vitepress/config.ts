import { defineConfig } from 'vitepress'

export default defineConfig({
  lang: 'zh-CN',
  title: 'SheetBridge',
  description: '面向 AI Agent 的通用在线表格操作工具',
  cleanUrls: true,
  lastUpdated: true,
  themeConfig: {
    nav: [
      { text: '开始使用', link: '/getting-started' },
      { text: '开发指南', link: '/development/architecture' },
    ],
    sidebar: [
      { text: '开始使用', items: [{ text: '安装、配置与场景 Skill', link: '/getting-started' }] },
      { text: 'Skills', items: [
        { text: '分支及版本管理', link: '/skills/branch-version-management' },
      ] },
      { text: '开发指南', items: [
        { text: '项目架构', link: '/development/architecture' },
        { text: '实现逻辑', link: '/development/implementation' },
      ] },
    ],
    outline: { level: [2, 3], label: '本页目录' },
    search: { provider: 'local' },
    docFooter: { prev: '上一篇', next: '下一篇' },
    sidebarMenuLabel: '目录',
    returnToTopLabel: '返回顶部',
    darkModeSwitchLabel: '切换主题',
    lastUpdated: { text: '最后更新' },
    footer: { message: '通用工具 · 表格配置 · 场景 Skill', copyright: 'SheetBridge' },
  },
})
