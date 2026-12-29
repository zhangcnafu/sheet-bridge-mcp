import { h } from 'vue'
import DefaultTheme from 'vitepress/theme'
import SidebarTools from './SidebarTools.vue'
import './style.css'

export default {
  extends: DefaultTheme,
  Layout: () => h(DefaultTheme.Layout, null, {
    'layout-bottom': () => h(SidebarTools)
  })
}
