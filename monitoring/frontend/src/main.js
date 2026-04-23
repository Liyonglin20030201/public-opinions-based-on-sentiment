import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/dist/locale/zh-cn.mjs'
import * as ElementPlusIconsVue from '@element-plus/icons-vue'

import App from './App.vue'
import Dashboard from './views/Dashboard.vue'
import Comments from './views/Comments.vue'
import Alerts from './views/Alerts.vue'
import Analysis from './views/Analysis.vue'

const routes = [
  { path: '/', redirect: '/dashboard' },
  { path: '/dashboard', name: 'Dashboard', component: Dashboard, meta: { title: '仪表盘' } },
  { path: '/comments', name: 'Comments', component: Comments, meta: { title: '评论详情' } },
  { path: '/alerts', name: 'Alerts', component: Alerts, meta: { title: '警报管理' } },
  { path: '/analysis', name: 'Analysis', component: Analysis, meta: { title: '情感分析' } }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach((to, _from, next) => {
  document.title = to.meta.title ? `${to.meta.title} - 舆情监测系统` : '舆情监测系统'
  next()
})

const app = createApp(App)

for (const [key, component] of Object.entries(ElementPlusIconsVue)) {
  app.component(key, component)
}

app.use(router)
app.use(ElementPlus, { locale: zhCn })

app.mount('#app')
