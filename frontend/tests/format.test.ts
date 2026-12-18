import { describe, expect, it } from 'vitest'
import { formatDate, parseStringList, scoreTone } from '../src/utils/format'

describe('展示格式化工具', () => {
  it('解析结构化理由列表并容忍旧数据', () => {
    expect(parseStringList('["技能匹配","项目相关"]')).toEqual(['技能匹配', '项目相关'])
    expect(parseStringList('不是 JSON')).toEqual([])
    expect(parseStringList(null)).toEqual([])
  })
  it('按匹配分数返回语义色阶', () => {
    expect(scoreTone(85)).toBe('good')
    expect(scoreTone(65)).toBe('medium')
    expect(scoreTone(40)).toBe('low')
  })
  it('空时间显示占位符', () => {
    expect(formatDate(null)).toBe('—')
    expect(formatDate('2026-12-18 10:20:00')).toContain('2026-12-18')
  })
})
