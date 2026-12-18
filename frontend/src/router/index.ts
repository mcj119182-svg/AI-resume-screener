import { createRouter, createWebHistory } from 'vue-router'
import AppLayout from '@/layouts/AppLayout.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {
      path: '/',
      component: AppLayout,
      children: [
        { path: '', name: 'dashboard', component: () => import('@/views/DashboardView.vue'), meta: { title: '系统首页' } },
        { path: 'screen', name: 'screen', component: () => import('@/views/ScreenView.vue'), meta: { title: '简历筛选' } },
        { path: 'jobs', name: 'jobs', component: () => import('@/views/JobsView.vue'), meta: { title: '岗位管理' } },
        { path: 'history', name: 'history', component: () => import('@/views/HistoryView.vue'), meta: { title: '历史记录' } },
        { path: 'candidates/:id', name: 'candidate-detail', component: () => import('@/views/CandidateDetailView.vue'), meta: { title: '候选人详情' } },
        { path: 'tasks', name: 'tasks', component: () => import('@/views/TasksView.vue'), meta: { title: '任务管理' } },
      ],
    },
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})

router.afterEach((to) => {
  document.title = `${String(to.meta.title || '简历筛选')} · AI 简历智能筛选系统`
})

export default router
