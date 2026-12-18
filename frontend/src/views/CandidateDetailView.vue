<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { candidateApi } from '@/api'
import type { CandidateDetail } from '@/types'
import { formatDate, parseStringList, scoreTone } from '@/utils/format'

const route = useRoute()
const router = useRouter()
const loading = ref(false)
const detail = ref<CandidateDetail | null>(null)
const candidate = computed(() => detail.value?.candidate)
const reasons = computed(() => parseStringList(candidate.value?.matchReasons))
const risks = computed(() => parseStringList(candidate.value?.riskItems))
const skills = computed(() => (candidate.value?.skills || '').split(',').map((item) => item.trim()).filter(Boolean))
async function load() {
  loading.value = true
  try { detail.value = await candidateApi.detail(Number(route.params.id)) } finally { loading.value = false }
}
onMounted(load)
</script>

<template>
  <div class="page" v-loading="loading">
    <div class="toolbar"><el-button @click="router.back()"><el-icon><ArrowLeft /></el-icon>返回</el-button></div>
    <template v-if="candidate">
      <section class="panel">
        <div class="detail-hero">
          <div><h2>{{ candidate.name }}</h2><div class="tag-wrap"><el-tag v-for="skill in skills" :key="skill" effect="plain">{{ skill }}</el-tag><el-tag v-if="!skills.length" type="info">未提取技能</el-tag></div></div>
          <div style="text-align:right"><span class="score big" :class="scoreTone(candidate.matchScore)" style="font-size:48px">{{ candidate.matchScore }}</span><small style="color:var(--muted)"> / 100 匹配分</small></div>
        </div>
        <div class="section-label">AI 综合点评</div>
        <p style="line-height:1.8;margin:0">{{ candidate.aiReview || '暂无点评' }}</p>
        <div class="meta-line"><span>候选人 ID：{{ candidate.id }}</span><span>任务 ID：{{ candidate.taskId }}</span><span>分析时间：{{ formatDate(candidate.createTime) }}</span></div>
      </section>
      <div class="grid-2">
        <section class="panel">
          <div class="panel-title"><h3>匹配理由</h3><span>{{ reasons.length }} 项</span></div>
          <ul v-if="reasons.length" class="reason-list"><li v-for="(item, index) in reasons" :key="index">{{ item }}</li></ul>
          <div v-else class="empty-hint">本次结果未提供结构化匹配理由（可能来自旧版记录）。</div>
          <div class="panel-title" style="margin-top:24px"><h3>风险与不足</h3><span>{{ risks.length }} 项</span></div>
          <ul v-if="risks.length" class="reason-list risk"><li v-for="(item, index) in risks" :key="index">{{ item }}</li></ul>
          <div v-else class="empty-hint">未记录明确风险项。</div>
        </section>
        <section class="panel">
          <div class="panel-title"><h3>当时使用的岗位与 JD</h3><el-tag v-if="candidate.jobVersion" type="success">V{{ candidate.jobVersion }}</el-tag></div>
          <template v-if="candidate.jobId">
            <el-descriptions :column="1" border size="small">
              <el-descriptions-item label="岗位名称">{{ candidate.jobTitleSnapshot || '—' }}</el-descriptions-item>
              <el-descriptions-item label="岗位 ID">{{ candidate.jobId }}</el-descriptions-item>
              <el-descriptions-item label="JD 版本">V{{ candidate.jobVersion }}</el-descriptions-item>
              <el-descriptions-item label="JD 哈希"><span class="mono">{{ candidate.jdHash }}</span></el-descriptions-item>
              <el-descriptions-item label="简历来源">{{ candidate.resumeFilePath || '—' }}</el-descriptions-item>
            </el-descriptions>
            <div class="section-label">该版本 JD 原文（不可变历史快照）</div>
            <pre v-if="detail?.jdVersion" class="jd-content">{{ detail.jdVersion.content }}</pre>
            <div v-else class="empty-hint">未找到对应 JD 版本快照。</div>
          </template>
          <div v-else class="empty-hint">这是一条历史数据，未记录岗位与 JD 版本，系统不会猜测回填。</div>
        </section>
      </div>
    </template>
  </div>
</template>
