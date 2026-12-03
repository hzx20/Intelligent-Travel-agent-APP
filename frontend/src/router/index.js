import { createRouter, createWebHistory } from 'vue-router'

const routes = [
  { path: '/', component: () => import('../views/PlannerView.vue') },
  { path: '/me', component: () => import('../views/MeView.vue') },
  { path: '/admin', component: () => import('../views/AdminView.vue') },
  { path: '/spots', component: () => import('../views/SpotsView.vue') },
  { path: '/spots/:id(\\d+)', component: () => import('../views/SpotDetailView.vue') },
  { path: '/guides/:id(\\d+)', component: () => import('../views/GuideDetailView.vue') },
  { path: '/trips/new', component: () => import('../views/PlannerView.vue') },
  { path: '/trips/recommendations', component: () => import('../views/PlannerView.vue') },
  { path: '/trips/draft', component: () => import('../views/PlannerView.vue') },
  { path: '/trips/featured/:id([a-zA-Z0-9-]+)', component: () => import('../views/PlannerView.vue') },
  { path: '/trips/:id(\\d+|guest-[a-zA-Z0-9-]+)', component: () => import('../views/PlannerView.vue') },
  // 旧地址暂时返回首页，同时移除可能包含分享凭据的参数和片段。
  { path: '/:pathMatch(.*)*', redirect: () => ({ path: '/', query: {}, hash: '' }) },
]

export default createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior: () => ({ top: 0 }),
})
