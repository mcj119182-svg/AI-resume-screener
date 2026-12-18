export function formatDate(value?: string | null): string {
  if (!value) return '—'
  const date = new Date(value.replace(' ', 'T'))
  if (Number.isNaN(date.getTime())) return value
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function parseStringList(value?: string | null): string[] {
  if (!value) return []
  try {
    const parsed = JSON.parse(value)
    return Array.isArray(parsed) ? parsed.map(String).filter(Boolean) : []
  } catch {
    return []
  }
}

export function scoreTone(score: number): 'good' | 'medium' | 'low' {
  if (score >= 80) return 'good'
  if (score >= 60) return 'medium'
  return 'low'
}

export const taskStatusLabel: Record<string, string> = {
  PENDING: '排队中',
  PROCESSING: '分析中',
  SUCCESS: '成功',
  FAILED: '失败',
}

export const taskStatusType: Record<string, 'info' | 'warning' | 'success' | 'danger'> = {
  PENDING: 'info',
  PROCESSING: 'warning',
  SUCCESS: 'success',
  FAILED: 'danger',
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error && error.message) return error.message
  return '操作失败，请稍后重试'
}
