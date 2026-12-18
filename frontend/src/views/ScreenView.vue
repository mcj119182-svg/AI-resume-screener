<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { UploadFile, UploadUserFile } from 'element-plus'
import { resumeApi } from '@/api'
import { useAppStore } from '@/stores/app'
import type { ScreenResult } from '@/types'
import { scoreTone } from '@/utils/format'

const router = useRouter()
const store = useAppStore()
const loading = ref(false)
const jobId = ref<number>()
const candidateName = ref('')
const mode = ref<'text' | 'file'>('text')
const resumeText = ref('')
const selectedFile = ref<File | null>(null)
const fileName = ref('')
const fileList = ref<UploadUserFile[]>([])
const result = ref<ScreenResult | null>(null)
const selectedJob = computed(() => store.jobs.find((job) => job.id === jobId.value))

function onFileChange(uploadFile: UploadFile) {
  const raw = uploadFile.raw
  if (!raw) return
  if (!/\.(txt|md)$/i.test(raw.name)) {
    ElMessage.warning('当前仅支持 UTF-8 编码的 TXT、MD 文件')
    fileList.value = []; selectedFile.value = null; fileName.value = ''
    return
  }
  if (raw.size > 2 * 1024 * 1024) {
    ElMessage.warning('文件不能超过 2MB')
    fileList.value = []; selectedFile.value = null; fileName.value = ''
    return
  }
  const reader = new FileReader()
  reader.onload = () => {
    resumeText.value = typeof reader.result === 'string' ? reader.result : ''
    selectedFile.value = raw
    fileName.value = raw.name
    fileList.value = [uploadFile]
  }
  reader.onerror = () => ElMessage.error('读取文件失败，请确认文件为 UTF-8 文本')
  reader.readAsText(raw, 'utf-8')
}
function onRemove() {
  selectedFile.value = null; fileName.value = ''; fileList.value = []; resumeText.value = ''
}
function onExceed() { ElMessage.info('一次只能选择一份简历，请先移除当前文件') }
async function submit() {
  if (!jobId.value) { ElMessage.warning('请先选择目标岗位'); return }
  if (mode.value === 'file' && !selectedFile.value) { ElMessage.warning('请选择 TXT 或 MD 简历文件'); return }
  const text = resumeText.value.trim()
  if (text.length < 20) { ElMessage.warning('简历内容过短，至少需要 20 个有效字符'); return }
  if (text.length > 8000) { ElMessage.warning('简历内容不能超过 8000 字符'); return }
  loading.value = true; result.value = null
  try {
    if (mode.value === 'file' && selectedFile.value) {
      const form = new FormData()
      form.append('file', selectedFile.value)
      form.append('jobId', String(jobId.value))
      if (candidateName.value.trim()) form.append('candidateName', candidateName.value.trim())
      result.value = await resumeApi.upload(form)
    } else {
      result.value = await resumeApi.screen({ resumeText: text, jobId: jobId.value,
        candidateName: candidateName.value.trim() || undefined, source: 'Vue 文本输入' })
    }
  } catch { result.value = null } finally { loading.value = false }
}
function reset() {
  jobId.value = undefined; candidateName.value = ''; resumeText.value = ''; selectedFile.value = null
  fileName.value = ''; fileList.value = []; result.value = null
}
onMounted(() => store.loadJobs(true))
</script>

<template>
  <div class="page">
    <div class="page-head"><div><h2>提交一份简历，独立分析一个岗位</h2><p>岗位 JD 自动从已启用岗位读取；同一份简历可分别投递多个岗位，互不覆盖。</p></div></div>
    <div class="screen-layout">
      <section class="panel">
        <el-form label-position="top" @submit.prevent="submit">
          <el-form-item label="目标岗位" required>
            <el-select v-model="jobId" placeholder="请选择启用中的岗位" style="width:100%" filterable>
              <el-option v-for="job in store.jobs" :key="job.id" :label="`${job.title} · JD V${job.version}`" :value="job.id" />
            </el-select>
            <div v-if="!store.jobs.length" class="empty-hint">暂无启用岗位，请先前往 <el-button link type="primary" @click="router.push('/jobs')">岗位管理</el-button> 创建岗位。</div>
            <div v-else-if="selectedJob" style="margin-top:12px;width:100%">
              <div class="section-label" style="margin-top:0">当前 JD 预览 · V{{ selectedJob.version }}</div>
              <pre class="jd-content" style="max-height:150px">{{ selectedJob.content }}</pre>
            </div>
          </el-form-item>
          <el-form-item label="候选人姓名（可选）">
            <el-input v-model="candidateName" maxlength="50" placeholder="留空时由系统或 AI 从简历识别" clearable />
          </el-form-item>
          <el-form-item label="简历来源">
            <el-radio-group v-model="mode">
              <el-radio-button value="text">粘贴文本</el-radio-button>
              <el-radio-button value="file">上传 TXT / MD</el-radio-button>
            </el-radio-group>
          </el-form-item>
          <template v-if="mode === 'text'">
            <el-form-item label="简历原文" required>
              <el-input v-model="resumeText" type="textarea" :rows="12" maxlength="8000" show-word-limit
                placeholder="粘贴简历文本，例如：姓名、教育背景、项目经历、技能栈……" />
            </el-form-item>
          </template>
          <template v-else>
            <el-form-item label="选择 UTF-8 文本简历" required>
              <el-upload class="upload-box" drag :auto-upload="false" :limit="1" accept=".txt,.md,text/plain,text/markdown"
                :file-list="fileList" :on-change="onFileChange" :on-remove="onRemove" :on-exceed="onExceed">
                <el-icon style="font-size:38px;color:#0e8f86"><UploadFilled /></el-icon>
                <div>将 TXT / MD 文件拖到此处，或 <em>点击选择</em></div>
                <template #tip><div style="margin-top:8px;color:var(--muted);font-size:12px">仅支持 UTF-8 编码，单文件最大 2MB；不保存原始文件。</div></template>
              </el-upload>
              <div v-if="fileName" style="width:100%;margin-top:10px;font-size:13px;color:var(--muted)">已读取：{{ fileName }}，共 {{ resumeText.length }} 字符</div>
            </el-form-item>
            <el-form-item v-if="resumeText" label="文本预览（可检查编码与内容）">
              <el-input v-model="resumeText" type="textarea" :rows="7" maxlength="8000" show-word-limit />
            </el-form-item>
          </template>
          <div class="toolbar">
            <el-button type="primary" size="large" :loading="loading" @click="submit"><el-icon><MagicStick /></el-icon>{{ loading ? 'AI 正在分析…' : '开始智能筛选' }}</el-button>
            <el-button size="large" :disabled="loading" @click="reset">清空</el-button>
            <span style="font-size:12px;color:var(--muted)">同岗位每小时最多 2 次，命中同版本精确查重时会直接复用已有结果。</span>
          </div>
        </el-form>
      </section>
      <section class="panel" v-loading="loading" element-loading-text="正在执行查重、调用 AI 并保存结果…">
        <div class="panel-title"><h3>分析结果</h3><span v-if="result">任务 {{ result.taskId.slice(0, 8) }}…</span></div>
        <template v-if="result">
          <el-alert v-if="result.status !== 'SUCCESS'" :type="result.status === 'FAILED' ? 'error' : 'warning'" :closable="false" show-icon :title="result.message" style="margin-bottom:16px" />
          <template v-if="result.candidate">
            <div class="result-score">
              <span class="big" :class="scoreTone(result.candidate.matchScore)">{{ result.candidate.matchScore }}<small> / 100</small></span>
              <div><strong>{{ result.candidate.name }}</strong><div class="meta-line" style="margin-top:6px"><span>{{ result.candidate.jobTitleSnapshot }} · JD V{{ result.candidate.jobVersion }}</span></div></div>
            </div>
            <div class="tag-wrap" style="margin-top:14px">
              <el-tag v-if="result.duplicate" type="warning">精确查重复用</el-tag>
              <el-tag v-if="result.cacheHit" type="success">缓存命中</el-tag>
              <el-tag v-for="skill in result.candidate.skills.split(',').map((s) => s.trim()).filter(Boolean)" :key="skill" effect="plain">{{ skill }}</el-tag>
            </div>
            <div class="section-label">AI 综合点评</div><p style="line-height:1.8;margin:0;font-size:14px">{{ result.candidate.aiReview }}</p>
            <div class="section-label">匹配理由</div>
            <ul v-if="JSON.parse(result.candidate.matchReasons || '[]').length" class="reason-list"><li v-for="(item, index) in JSON.parse(result.candidate.matchReasons || '[]')" :key="index">{{ item }}</li></ul>
            <div v-else class="empty-hint" style="padding:10px 0">暂无结构化匹配理由</div>
            <div class="section-label">风险与不足</div>
            <ul v-if="JSON.parse(result.candidate.riskItems || '[]').length" class="reason-list risk"><li v-for="(item, index) in JSON.parse(result.candidate.riskItems || '[]')" :key="index">{{ item }}</li></ul>
            <div v-else class="empty-hint" style="padding:10px 0">暂无明确风险项</div>
            <el-button style="margin-top:18px" type="primary" plain @click="router.push(`/candidates/${result.candidate!.id}`)">查看候选人完整详情</el-button>
          </template>
          <template v-else>
            <p style="line-height:1.8;color:var(--muted)">{{ result.message }}</p>
            <el-button @click="router.push('/tasks')">查看任务记录</el-button>
          </template>
        </template>
        <div v-else class="empty-hint" style="padding:70px 16px">
          <el-icon style="font-size:44px;color:#b6c2d2;margin-bottom:12px"><Aim /></el-icon>
          <div>选择岗位并提交简历后，这里会展示匹配分数、技能、理由与风险项。</div>
        </div>
      </section>
    </div>
  </div>
</template>
