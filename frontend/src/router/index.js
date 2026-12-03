import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', component: () => import('../views/PlannerView.vue') },
  { path: '/me', component: () => import('../views/MeView.vue') },
  // 旧地址暂时返回首页，同时移除可能包含分享凭据的参数和片段。
  { path: '/:pathMatch(.*)*', redirect: () => ({ path: '/', query: {}, hash: '' }) },
]

export default createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})
