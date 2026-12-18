<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { candidateApi, jobApi } from '@/api'
import type { Candidate, Job } from '@/types'
import { formatDate, scoreTone } from '@/utils/format'

const router = useRouter()
const loading = ref(false)
const exporting = ref(false)
const rows = ref<Candidate[]>([])
const total = ref(0)
const allJobs = ref<Job[]>([])
const query = reactive({
  page: 1, size: 10, name: '', skill: '', jobId: undefined as number | undefined,
  jobVersion: undefined as number | undefined, minScore: undefined as number | undefined,
  maxScore: undefined as number | undefined, dateRange: [] as string[],
  sortBy: 'createTime', sortOrder: 'desc',
})

function buildParams(includePage = true): Record<string, unknown> {
  const params: Record<string, unknown> = {
    sortBy: query.sortBy, sortOrder: query.sortOrder,
  }
  if (includePage) { params.page = query.page; params.size = query.size }
  if (query.name.trim()) params.name = query.name.trim()
  if (query.skill.trim()) params.skill = query.skill.trim()
  if (query.jobId !== undefined && query.jobId !== null) params.jobId = query.jobId
  if (query.jobVersion !== undefined && query.jobVersion !== null) params.jobVersion = query.jobVersion
  if (query.minScore !== undefined && query.minScore !== null) params.minScore = query.minScore
  if (query.maxScore !== undefined && query.maxScore !== null) params.maxScore = query.maxScore
  if (query.dateRange?.length === 2) { params.startTime = query.dateRange[0]; params.endTime = query.dateRange[1] }
  return params
}
async function load() {
  loading.value = true
  try { const data = await candidateApi.list(buildParams()); rows.value = data.records; total.value = data.total }
  finally { loading.value = false }
}
function search() { query.page = 1; load() }
function reset() {
  Object.assign(query, { page: 1, name: '', skill: '', jobId: undefined, jobVersion: undefined,
    minScore: undefined, maxScore: undefined, dateRange: [], sortBy: 'createTime', sortOrder: 'desc' })
  load()
}
function onSortChange({ prop, order }: { prop: string; order: string | null }) {
  query.sortBy = prop || 'createTime'; query.sortOrder = order === 'ascending' ? 'asc' : 'desc'; search()
}
async function archive(row: Candidate) {
  try { await ElMessageBox.confirm(`归档“${row.name}”的这条筛选结果后，默认列表与统计不再展示，但数据库记录仍保留。确认归档？`, '归档记录', { type: 'warning' }) }
  catch { return }
  await candidateApi.archive(row.id); ElMessage.success('记录已归档'); await load()
}
async function exportCsv() {
  exporting.value = true
  try {
    const response = await candidateApi.exportCsv(buildParams(false))
    const url = URL.createObjectURL(new Blob([response.data], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a'); link.href = url; link.download = `候选人筛选记录_${new Date().toISOString().slice(0, 10)}.csv`
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url)
    ElMessage.success('CSV 已导出（当前筛选条件）')
  } finally { exporting.value = false }
}
onMounted(async () => {
  load()
  const jobs = await jobApi.list({ page: 1, size: 100 })
  allJobs.value = jobs.records
})
</script>

<template>
  <div class="page">
    <div class="page-head"><div><h2>候选人历史记录</h2><p>数据库分页与筛选；每条记录保留岗位名称、JD 版本、匹配分数及分析时间，岗位停用不影响历史。</p></div><el-button type="primary" :loading="exporting" @click="exportCsv"><el-icon><Download /></el-icon>导出 CSV</el-button></div>
    <section class="panel">
      <div class="filter-bar" style="margin-bottom:18px">
        <el-input v-model="query.name" placeholder="候选人姓名" clearable @keyup.enter="search" />
        <el-input v-model="query.skill" placeholder="技能关键词" clearable @keyup.enter="search" />
        <el-select v-model="query.jobId" placeholder="全部岗位" clearable @change="search"><el-option v-for="job in allJobs" :key="job.id" :label="`${job.title}${job.isActive ? '' : '（已停用）'}`" :value="job.id" /></el-select>
        <el-input-number v-model="query.jobVersion" :min="1" :controls="false" placeholder="JD 版本" style="width:100px" />
        <el-input-number v-model="query.minScore" :min="0" :max="100" :controls="false" placeholder="最低分" style="width:100px" />
        <el-input-number v-model="query.maxScore" :min="0" :max="100" :controls="false" placeholder="最高分" style="width:100px" />
        <el-date-picker v-model="query.dateRange" type="datetimerange" value-format="YYYY-MM-DDTHH:mm:ss" start-placeholder="开始时间" end-placeholder="结束时间" style="width:350px" />
        <el-button type="primary" @click="search"><el-icon><Search /></el-icon>查询</el-button>
        <el-button @click="reset">重置</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" stripe @sort-change="onSortChange">
        <el-table-column prop="name" label="候选人" width="100" sortable="custom" />
        <el-table-column label="岗位" min-width="150"><template #default="{ row }">{{ row.jobTitleSnapshot || '历史未记录岗位' }}<div v-if="!row.jobId" style="font-size:11px;color:var(--muted)">旧数据</div></template></el-table-column>
        <el-table-column label="JD 版本" width="95"><template #default="{ row }"><el-tag v-if="row.jobVersion" size="small" effect="plain">V{{ row.jobVersion }}</el-tag><span v-else style="color:var(--muted)">未记录</span></template></el-table-column>
        <el-table-column prop="matchScore" label="匹配分数" width="110" sortable="custom"><template #default="{ row }"><span class="score" :class="scoreTone(row.matchScore)">{{ row.matchScore }}</span></template></el-table-column>
        <el-table-column prop="skills" label="核心技能" min-width="190" show-overflow-tooltip />
        <el-table-column prop="createTime" label="分析时间" width="150" sortable="custom"><template #default="{ row }">{{ formatDate(row.createTime) }}</template></el-table-column>
        <el-table-column label="操作" width="140" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="router.push(`/candidates/${row.id}`)">详情</el-button><el-button link type="danger" @click="archive(row)">归档</el-button></template></el-table-column>
      </el-table>
      <div class="pager"><el-pagination v-model:current-page="query.page" v-model:page-size="query.size" :total="total" layout="total, prev, pager, next" @current-change="load" /></div>
    </section>
  </div>
</template>
