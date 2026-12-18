<script setup lang="ts">
import { nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { jobApi } from '@/api'
import { useAppStore } from '@/stores/app'
import type { Job, JobVersion } from '@/types'
import { formatDate } from '@/utils/format'

const store = useAppStore()
const loading = ref(false)
const saving = ref(false)
const rows = ref<Job[]>([])
const total = ref(0)
const query = reactive({ page: 1, size: 10, keyword: '', active: undefined as boolean | undefined })
const dialogVisible = ref(false)
const dialogMode = ref<'create' | 'edit'>('create')
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()
const form = reactive({ title: '', content: '' })
const rules: FormRules = {
  title: [{ required: true, message: '请输入岗位名称', trigger: 'blur' }, { max: 100, message: '不超过 100 字', trigger: 'blur' }],
  content: [{ required: true, message: '请输入 JD 内容', trigger: 'blur' }],
}
const drawerVisible = ref(false)
const detailJob = ref<Job | null>(null)
const versions = ref<JobVersion[]>([])
const selectedVersion = ref<JobVersion | null>(null)
const versionLoading = ref(false)

async function load() {
  loading.value = true
  try { const data = await jobApi.list(query); rows.value = data.records; total.value = data.total }
  finally { loading.value = false }
}
function search() { query.page = 1; load() }
function openCreate() {
  dialogMode.value = 'create'; editingId.value = null; form.title = ''; form.content = ''
  dialogVisible.value = true; nextTick(() => formRef.value?.clearValidate())
}
function openEdit(row: Job) {
  dialogMode.value = 'edit'; editingId.value = row.id; form.title = row.title; form.content = row.content
  dialogVisible.value = true; nextTick(() => formRef.value?.clearValidate())
}
async function submit() {
  try { await formRef.value?.validate() } catch { return }
  saving.value = true
  try {
    if (dialogMode.value === 'create') {
      await jobApi.create({ title: form.title.trim(), content: form.content.trim() })
      ElMessage.success('岗位已创建，初始 JD 版本为 V1')
    } else if (editingId.value) {
      await jobApi.update(editingId.value, { title: form.title.trim(), content: form.content.trim() })
      ElMessage.success('岗位已更新；内容变化时自动生成新的 JD 版本')
    }
    dialogVisible.value = false; store.invalidateJobs(); await load()
  } finally { saving.value = false }
}
async function onToggle(row: Job, value: boolean) {
  if (!value) {
    try { await ElMessageBox.confirm(`停用“${row.title}”后不能提交新分析，历史记录仍会保留。确认停用？`, '停用岗位', { type: 'warning' }) }
    catch { return }
  }
  await jobApi.status(row.id, value)
  ElMessage.success(value ? '岗位已启用' : '岗位已停用')
  store.invalidateJobs(); await load()
}
async function openDetail(row: Job) {
  drawerVisible.value = true; detailJob.value = row; versions.value = []; selectedVersion.value = null; versionLoading.value = true
  try {
    const [job, list] = await Promise.all([jobApi.detail(row.id), jobApi.versions(row.id)])
    detailJob.value = job; versions.value = list; selectedVersion.value = list[0] || null
  } finally { versionLoading.value = false }
}
async function chooseVersion(version: JobVersion) {
  if (!detailJob.value) return
  versionLoading.value = true
  try { selectedVersion.value = await jobApi.version(detailJob.value.id, version.version) }
  finally { versionLoading.value = false }
}
onMounted(load)
</script>

<template>
  <div class="page">
    <div class="page-head"><div><h2>多岗位与 JD 版本管理</h2><p>每次修改岗位名称或 JD 都会生成新版本；旧版本不可变，历史候选人始终关联分析当时的 JD。</p></div><el-button type="primary" @click="openCreate"><el-icon><Plus /></el-icon>新增岗位</el-button></div>
    <section class="panel">
      <div class="filter-bar" style="margin-bottom:16px">
        <el-input v-model="query.keyword" placeholder="搜索岗位名称" clearable @keyup.enter="search" @clear="search" />
        <el-select v-model="query.active" placeholder="全部状态" clearable @change="search"><el-option label="启用中" :value="true" /><el-option label="已停用" :value="false" /></el-select>
        <el-button type="primary" @click="search"><el-icon><Search /></el-icon>查询</el-button>
      </div>
      <el-table v-loading="loading" :data="rows" stripe>
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="title" label="岗位名称" min-width="160" />
        <el-table-column label="当前 JD 版本" width="115"><template #default="{ row }"><el-tag effect="plain">V{{ row.version }}</el-tag></template></el-table-column>
        <el-table-column label="JD 摘要" min-width="220" show-overflow-tooltip><template #default="{ row }">{{ row.content }}</template></el-table-column>
        <el-table-column label="启用状态" width="105"><template #default="{ row }"><el-switch :model-value="row.isActive" @change="(val: string | number | boolean) => onToggle(row, Boolean(val))" /></template></el-table-column>
        <el-table-column label="更新时间" width="145"><template #default="{ row }">{{ formatDate(row.updatedAt) }}</template></el-table-column>
        <el-table-column label="操作" width="170" fixed="right"><template #default="{ row }"><el-button link type="primary" @click="openDetail(row)">详情 / 版本</el-button><el-button link type="primary" @click="openEdit(row)">编辑</el-button></template></el-table-column>
      </el-table>
      <div class="pager"><el-pagination v-model:current-page="query.page" v-model:page-size="query.size" :total="total" layout="total, prev, pager, next" @current-change="load" /></div>
    </section>
    <el-dialog v-model="dialogVisible" :title="dialogMode === 'create' ? '新增岗位' : '编辑岗位（生成新 JD 版本）'" width="min(640px, 94vw)" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="rules" label-position="top">
        <el-form-item label="岗位名称" prop="title"><el-input v-model="form.title" maxlength="100" show-word-limit placeholder="例如：AI 应用开发工程师" /></el-form-item>
        <el-form-item label="JD 内容" prop="content"><el-input v-model="form.content" type="textarea" :rows="12" maxlength="30000" show-word-limit placeholder="填写岗位职责、任职要求等完整 JD 内容" /></el-form-item>
      </el-form>
      <template #footer><el-button @click="dialogVisible = false">取消</el-button><el-button type="primary" :loading="saving" @click="submit">保存</el-button></template>
    </el-dialog>
    <el-drawer v-model="drawerVisible" title="岗位详情与 JD 版本" size="min(760px, 94vw)">
      <template v-if="detailJob">
        <el-descriptions :column="2" border size="small">
          <el-descriptions-item label="岗位 ID">{{ detailJob.id }}</el-descriptions-item>
          <el-descriptions-item label="状态"><el-tag :type="detailJob.isActive ? 'success' : 'info'">{{ detailJob.isActive ? '启用中' : '已停用' }}</el-tag></el-descriptions-item>
          <el-descriptions-item label="岗位名称" :span="2">{{ detailJob.title }}</el-descriptions-item>
          <el-descriptions-item label="当前版本">V{{ detailJob.version }}</el-descriptions-item>
          <el-descriptions-item label="更新时间">{{ formatDate(detailJob.updatedAt) }}</el-descriptions-item>
          <el-descriptions-item label="JD 哈希" :span="2"><span class="mono">{{ detailJob.jdHash }}</span></el-descriptions-item>
        </el-descriptions>
        <div v-if="!detailJob.isActive" style="margin-top:16px"><el-button type="primary" plain @click="onToggle(detailJob, true)">重新启用岗位</el-button></div>
        <div class="panel-title" style="margin-top:24px"><h3>版本历史</h3><span>共 {{ versions.length }} 个版本</span></div>
        <div v-loading="versionLoading">
          <div v-for="version in versions" :key="version.id" class="version-item">
            <div class="version-head">
              <div><strong>V{{ version.version }}</strong><el-tag v-if="version.version === detailJob.version" size="small" type="success" style="margin-left:8px">当前版本</el-tag><span style="margin-left:10px;color:var(--muted);font-size:12px">{{ formatDate(version.createdAt) }}</span></div>
              <el-button size="small" :type="selectedVersion?.version === version.version ? 'primary' : 'default'" @click="chooseVersion(version)">{{ selectedVersion?.version === version.version ? '正在查看' : '查看内容' }}</el-button>
            </div>
          </div>
          <template v-if="selectedVersion">
            <div class="section-label">V{{ selectedVersion.version }} JD 原文</div>
            <pre class="jd-content">{{ selectedVersion.content }}</pre>
            <div class="meta-line"><span>版本哈希：</span><span class="mono">{{ selectedVersion.jdHash }}</span></div>
          </template>
        </div>
      </template>
    </el-drawer>
  </div>
</template>
