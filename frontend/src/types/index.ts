export interface ApiResponse<T> {
  code: number
  message: string
  data: T
  traceId?: string
}

export interface PageResult<T> {
  records: T[]
  total: number
  page: number
  size: number
  pages: number
}

export interface Job {
  id: number
  title: string
  content: string
  version: number
  isActive: boolean
  jdHash: string
  createdAt: string
  updatedAt: string
}

export interface JobVersion {
  id: number
  jobId: number
  version: number
  title: string
  content: string
  jdHash: string
  createdAt: string
}

export interface Candidate {
  id: number
  taskId: string
  name: string
  skills: string
  matchScore: number
  aiReview: string
  matchReasons: string
  riskItems: string
  resumeFilePath: string
  resumeHash: string
  jobId: number | null
  jobVersion: number | null
  jobTitleSnapshot: string | null
  jdHash: string | null
  status: string
  createTime: string
}

export interface CandidateDetail {
  candidate: Candidate
  jdVersion: JobVersion | null
}

export interface AnalysisTask {
  id: number
  taskId: string
  candidateName: string
  resumeHash: string
  jobId: number
  jobVersion: number
  jobTitleSnapshot: string
  jdHash: string
  status: 'PENDING' | 'PROCESSING' | 'SUCCESS' | 'FAILED'
  candidateId: number | null
  errorMessage: string | null
  cacheHit: boolean
  duplicate: boolean
  createdAt: string
  startedAt: string | null
  completedAt: string | null
}

export interface ScreenResult {
  taskId: string
  status: 'SUCCESS' | 'REJECTED' | 'SKIPPED' | 'FAILED'
  candidate: Candidate | null
  cacheHit: boolean
  duplicate: boolean
  semanticDuplicate: boolean
  message: string
}

export interface DashboardStats {
  totalScreenings: number
  successCount: number
  rejectedCount: number
  averageScore: number
  jobCounts: Array<{ label: string; count: number }>
  recentTasks: AnalysisTask[]
}

export interface HealthData {
  status: string
  components: Record<string, string>
}
