<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { taskApi } from '@/api'
import type { AnalysisTask, PageResult } from '@/types'
import { formatDate, taskStatusLabel, taskStatusType } from '@/utils/format'

const loading = ref(false)
const rows = ref<AnalysisTask[]>([])
const total = ref(0)
const selected = ref<AnalysisTask | null>(null)
const detailVisible = ref(false)
const query = reactive({ page: 1, size: 10, status: '', jobId: undefined as number | undefined })
const statuses = ['PENDING', 'PROCESSING', 'SUCCESS', 'FAILED']

async function load() {
  loading.value = true
  try {
    const data: PageResult<AnalysisTask> = await taskApi.list(query)
    rows.value = data.records; total.value = data.total
  } finally { loading.value = false }
}
function search() { query.page = 1; load() }
async function showDetail(row: AnalysisTask) {
  selected.value = await taskApi.detail(row.taskId)
  detailVisible.value = true
}
onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-head"><div><h2>分析任务生命周期</h2><p>每次提交都会记录 PENDING、PROCESSING、SUCCESS 或 FAILED，失败原因不会伪装成成功。</p></div></div>
    <section class="panel">
      <div class="filter-bar" style="margin-bottom:16px">
        <el-select v-model="query.status" placeholder="全部状态" clearable @change="search">
          <el-option v-for="item in statuses" :key="item" :label="taskStatusLabel[item]" :value="item" />
        </el-select>
        <el-input v-model.number="query.jobId" placeholder="岗位 ID" clearable @keyup.enter="search" @clear="search" />
        <el-button type="primary" @click="search"><el-icon><Search /></el-icon>查询</el-button>
        <el-button @click="load"><el-icon><Refresh /></el-icon>刷新</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column label="任务 ID" min-width="185"><template #default="{ row }"><span class="mono">{{ row.taskId }}</span></template></el-table-column>
        <el-table-column prop="candidateName" label="候选人" width="100" />
        <el-table-column label="岗位" min-width="150"><template #default="{ row }">{{ row.jobTitleSnapshot }} <small>v{{ row.jobVersion }}</small></template></el-table-column>
        <el-table-column label="状态" width="95"><template #default="{ row }"><el-tag :type="taskStatusType[row.status]" size="small">{{ taskStatusLabel[row.status] || row.status }}</el-tag></template></el-table-column>
        <el-table-column label="创建时间" width="145"><template #default="{ row }">{{ formatDate(row.createdAt) }}</template></el-table-column>
        <el-table-column label="完成时间" width="145"><template #default="{ row }">{{ formatDate(row.completedAt) }}</template></el-table-column>
        <el-table-column label="失败原因" min-width="170" show-overflow-tooltip><template #default="{ row }">{{ row.errorMessage || '—' }}</template></el-table-column>
        <el-table-column label="操作" width="78" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="showDetail(row)">详情</el-button></template></el-table-column>
      </el-table>
      <div class="pager"><el-pagination v-model:current-page="query.page" v-model:page-size="query.size" :total="total" layout="total, prev, pager, next" @current-change="load" /></div>
    </section>
    <el-drawer v-model="detailVisible" title="任务详情" size="min(520px, 92vw)">
      <el-descriptions v-if="selected" :column="1" border>
        <el-descriptions-item label="任务 ID"><span class="mono">{{ selected.taskId }}</span></el-descriptions-item>
        <el-descriptions-item label="候选人">{{ selected.candidateName }}</el-descriptions-item>
        <el-descriptions-item label="岗位">{{ selected.jobTitleSnapshot }} · v{{ selected.jobVersion }}（ID {{ selected.jobId }}）</el-descriptions-item>
        <el-descriptions-item label="简历哈希"><span class="mono">{{ selected.resumeHash }}</span></el-descriptions-item>
        <el-descriptions-item label="JD 哈希"><span class="mono">{{ selected.jdHash }}</span></el-descriptions-item>
        <el-descriptions-item label="状态"><el-tag :type="taskStatusType[selected.status]">{{ taskStatusLabel[selected.status] }}</el-tag></el-descriptions-item>
        <el-descriptions-item label="缓存命中">{{ selected.cacheHit ? '是' : '否' }}</el-descriptions-item>
        <el-descriptions-item label="精确重复复用">{{ selected.duplicate ? '是' : '否' }}</el-descriptions-item>
        <el-descriptions-item label="创建时间">{{ formatDate(selected.createdAt) }}</el-descriptions-item>
        <el-descriptions-item label="开始时间">{{ formatDate(selected.startedAt) }}</el-descriptions-item>
        <el-descriptions-item label="完成时间">{{ formatDate(selected.completedAt) }}</el-descriptions-item>
        <el-descriptions-item label="失败原因">{{ selected.errorMessage || '—' }}</el-descriptions-item>
      </el-descriptions>
    </el-drawer>
  </div>
</template>
