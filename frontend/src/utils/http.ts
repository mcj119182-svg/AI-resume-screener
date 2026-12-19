import axios, { AxiosError } from 'axios'
import { ElMessage } from 'element-plus'
import type { ApiResponse } from '@/types'

// 浏览器侧不持有 API Key。
// 生产：由 Nginx 反向代理在服务端注入 X-API-Key；
// 本地开发：由 Vite 代理在 Node 侧注入（见 vite.config.ts）。
const http = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '',
  timeout: 130000,
})

http.interceptors.response.use(
  (response) => response,
  (error: AxiosError<ApiResponse<unknown>>) => {
    let message = '网络异常，请检查后端服务是否启动'
    if (error.code === 'ECONNABORTED') message = '请求超时，AI 分析可能需要较长时间，请稍后查看任务状态'
    else if (error.response?.data?.message) message = error.response.data.message
    else if (error.response?.status === 401) message = 'API 认证失败，请检查服务端访问密钥配置'
    else if (error.response?.status === 429) message = '提交过于频繁，请稍后再试'
    else if (error.response?.status === 502 || error.response?.status === 503) message = 'AI 服务暂时不可用，请稍后重试'
    else if (error.response?.status === 500) message = '服务器处理失败，请稍后重试'
    if (error.config?.headers?.['X-Silent'] !== '1') ElMessage.error(message)
    return Promise.reject(new Error(message))
  },
)

export async function getData<T>(url: string, params?: object): Promise<T> {
  const response = await http.get<ApiResponse<T>>(url, { params })
  return response.data.data
}

export async function postData<T>(url: string, data?: unknown): Promise<T> {
  const response = await http.post<ApiResponse<T>>(url, data)
  return response.data.data
}

export async function putData<T>(url: string, data?: unknown): Promise<T> {
  const response = await http.put<ApiResponse<T>>(url, data)
  return response.data.data
}

export async function deleteData(url: string): Promise<void> {
  await http.delete<ApiResponse<void>>(url)
}

export default http
