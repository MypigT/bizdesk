import { createRouter, createWebHashHistory } from 'vue-router'

// 单机版用 hash 路由，Electron 打包后直接 file:// 也能跑
const router = createRouter({
  history: createWebHashHistory(),
  routes: [
    { path: '/login', component: () => import('@/views/Login.vue'), meta: { public: true } },
    {
      path: '/',
      component: () => import('@/layout/Layout.vue'),
      redirect: '/dashboard',
      children: [
        { path: 'dashboard', component: () => import('@/views/Dashboard.vue'), meta: { title: '经营看板', icon: 'DataLine' } },
        { path: 'assistant', component: () => import('@/views/Assistant.vue'), meta: { title: 'AI 助手', icon: 'ChatDotRound' } },
        { path: 'ai-tools', component: () => import('@/views/AiTools.vue'), meta: { title: 'AI 工具箱', icon: 'MagicStick' } },
        { path: 'orders', component: () => import('@/views/Orders.vue'), meta: { title: '销售单', icon: 'Tickets' } },
        { path: 'products', component: () => import('@/views/Products.vue'), meta: { title: '商品库存', icon: 'Box' } },
        { path: 'intake', component: () => import('@/views/Intake.vue'), meta: { title: '单据识别', icon: 'Camera' } },
        { path: 'customers', component: () => import('@/views/Customers.vue'), meta: { title: '客户管理', icon: 'User' } },
        { path: 'settings', component: () => import('@/views/Settings.vue'), meta: { title: '系统设置', icon: 'Setting' } }
      ]
    }
  ]
})

router.beforeEach((to) => {
  if (to.meta.public) return true
  if (!localStorage.getItem('bizdesk_token')) return { path: '/login', query: { redirect: to.fullPath } }
  return true
})

export default router
