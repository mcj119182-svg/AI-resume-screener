<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { dashboardApi } from '@/api'
import type { DashboardStats } from '@/types'
import { formatDate, taskStatusLabel, taskStatusType } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const stats = ref<DashboardStats | null>(null)
const maxJobCount = computed(() => Math.max(1, ...(stats.value?.jobCounts || []).map((item) => Number(item.count))))
async function load() {
  loading.value = true
  try { stats.value = await dashboardApi.stats() } finally { loading.value = false }
}
onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="page-head">
      <div><h2>招聘筛选全景</h2><p>汇总任务、候选人结果与岗位分布，数据全部来自 Java 业务接口。</p></div>
      <el-button type="primary" @click="router.push('/screen')"><el-icon><Plus /></el-icon>开始筛选</el-button>
    </div>
    <div class="stats-grid">
      <div class="stat-card" style="--tone:#e2f1ff"><div class="stat-label"><el-icon><DataAnalysis /></el-icon>总筛选任务</div><div class="stat-value">{{ stats?.totalScreenings ?? 0 }}</div><div class="stat-note">包含成功、拒绝与失败任务</div></div>
      <div class="stat-card" style="--tone:#e3f6f1"><div class="stat-label"><el-icon><CircleCheck /></el-icon>成功分析</div><div class="stat-value">{{ stats?.successCount ?? 0 }}</div><div class="stat-note">已入库且未归档的候选人结果</div></div>
      <div class="stat-card" style="--tone:#fcebeb"><div class="stat-label"><el-icon><CircleClose /></el-icon>拒绝 / 跳过</div><div class="stat-value">{{ stats?.rejectedCount ?? 0 }}</div><div class="stat-note">含限流、查重与 AI 拒绝记录</div></div>
      <div class="stat-card" style="--tone:#fff1dc"><div class="stat-label"><el-icon><TrendCharts /></el-icon>平均匹配分数</div><div class="stat-value">{{ Number(stats?.averageScore ?? 0).toFixed(1) }}</div><div class="stat-note">按未归档候选人计算</div></div>
    </div>
    <div class="grid-2">
      <section class="panel">
        <div class="panel-title"><h3>岗位筛选分布</h3><span>成功入库候选人</span></div>
        <template v-if="stats?.jobCounts?.length">
          <div v-for="item in stats.jobCounts" :key="item.label" class="bar-row">
            <span class="bar-label" :title="item.label">{{ item.label || '历史未记录岗位' }}</span>
            <div class="bar-track"><div class="bar-fill" :style="{ width: `${Number(item.count) / maxJobCount * 100}%` }"></div></div>
            <span class="bar-count">{{ item.count }}</span>
          </div>
        </template>
        <div v-else class="empty-hint">暂无候选人数据，完成一次简历筛选后这里会显示岗位分布。</div>
      </section>
      <section class="panel">
        <div class="panel-title"><h3>最近分析任务</h3><el-button link type="primary" @click="router.push('/tasks')">查看全部</el-button></div>
        <el-table :data="stats?.recentTasks || []" size="small" @row-click="(row: any) => router.push('/tasks')">
          <el-table-column prop="candidateName" label="候选人" width="90" />
          <el-table-column prop="jobTitleSnapshot" label="岗位" min-width="120" show-overflow-tooltip />
          <el-table-column label="状态" width="84"><template #default="{ row }"><el-tag :type="taskStatusType[row.status]" size="small">{{ taskStatusLabel[row.status] || row.status }}</el-tag></template></el-table-column>
          <el-table-column label="创建时间" width="138"><template #default="{ row }">{{ formatDate(row.createdAt) }}</template></el-table-column>
        </el-table>
      </section>
    </div>
  </div>
</template>
