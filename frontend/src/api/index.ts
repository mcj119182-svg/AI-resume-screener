import http, { deleteData, getData, postData, putData } from '@/utils/http'
import type {
  AnalysisTask, ApiResponse, Candidate, CandidateDetail, DashboardStats, HealthData, Job,
  JobVersion, PageResult, ScreenResult,
} from '@/types'

export const jobApi = {
  list: (params: object) => getData<PageResult<Job>>('/api/jobs', params),
  active: () => getData<Job[]>('/api/jobs/active'),
  detail: (id: number) => getData<Job>(`/api/jobs/${id}`),
  create: (data: { title: string; content: string }) => postData<Job>('/api/jobs', data),
  update: (id: number, data: { title: string; content: string }) => putData<Job>(`/api/jobs/${id}`, data),
  status: (id: number, active: boolean) => putData<Job>(`/api/jobs/${id}/status`, { active }),
  disable: (id: number) => deleteData(`/api/jobs/${id}`),
  versions: (id: number) => getData<JobVersion[]>(`/api/jobs/${id}/versions`),
  version: (id: number, version: number) => getData<JobVersion>(`/api/jobs/${id}/versions/${version}`),
}

export const resumeApi = {
  screen: (data: { resumeText: string; jobId: number; candidateName?: string; source?: string }) =>
    postData<ScreenResult>('/api/resumes/screen', data),
  upload: (form: FormData) => postData<ScreenResult>('/api/resumes/screen/upload', form),
}

export const candidateApi = {
  list: (params: object) => getData<PageResult<Candidate>>('/api/candidates', params),
  detail: (id: number) => getData<CandidateDetail>(`/api/candidates/${id}`),
  archive: (id: number) => deleteData(`/api/candidates/${id}`),
  exportCsv: (params: object) => http.get<Blob>('/api/candidates/export', { params, responseType: 'blob' }),
}

export const taskApi = {
  list: (params: object) => getData<PageResult<AnalysisTask>>('/api/tasks', params),
  detail: (taskId: string) => getData<AnalysisTask>(`/api/tasks/${taskId}`),
}

export const dashboardApi = {
  stats: () => getData<DashboardStats>('/api/dashboard/stats'),
}

export const healthApi = {
  check: () => http.get<ApiResponse<HealthData>>('/api/health', { headers: { 'X-Silent': '1' } }).then((res) => res.data.data),
}
