<script setup lang="ts">
import { computed, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()
const title = computed(() => String(route.meta.title || '系统首页'))
const healthText = computed(() => {
  const status = store.health?.status
  if (status === 'UP') return '服务正常'
  if (status === 'DEGRADED') return '部分组件降级'
  if (status === 'DOWN') return '服务不可用'
  return '正在检测'
})
let timer: number | undefined
onMounted(() => {
  store.checkHealth()
  timer = window.setInterval(() => store.checkHealth(), 60000)
})
onUnmounted(() => { if (timer) window.clearInterval(timer) })
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">筛</div>
        <div class="brand-copy">
          <strong>简历智筛</strong>
          <span>AI Resume Studio</span>
        </div>
      </div>
      <el-menu :default-active="route.path" router class="side-menu">
        <el-menu-item index="/"><el-icon><DataBoard /></el-icon><span>系统首页</span></el-menu-item>
        <el-menu-item index="/screen"><el-icon><DocumentAdd /></el-icon><span>简历筛选</span></el-menu-item>
        <el-menu-item index="/jobs"><el-icon><Briefcase /></el-icon><span>岗位管理</span></el-menu-item>
        <el-menu-item index="/history"><el-icon><Tickets /></el-icon><span>历史记录</span></el-menu-item>
        <el-menu-item index="/tasks"><el-icon><List /></el-icon><span>任务管理</span></el-menu-item>
      </el-menu>
      <div class="sidebar-foot">
        <span class="health-dot" :class="store.health?.status?.toLowerCase() || 'pending'"></span>
        <div><small>系统状态</small><strong>{{ healthText }}</strong></div>
      </div>
    </aside>
    <div class="main-wrap">
      <header class="topbar">
        <div><span class="eyebrow">招聘工作台</span><h1>{{ title }}</h1></div>
        <div class="top-actions">
          <span class="date-chip">{{ new Date().toLocaleDateString('zh-CN', { year: 'numeric', month: 'long', day: 'numeric' }) }}</span>
          <el-button circle aria-label="刷新系统状态" @click="store.checkHealth()"><el-icon><Refresh /></el-icon></el-button>
        </div>
      </header>
      <main class="content"><router-view /></main>
    </div>
  </div>
</template>
