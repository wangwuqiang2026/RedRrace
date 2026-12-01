// 问答阶段叙事文案：每个后端 stage.key 都有人话文案，未知 key 不暴露内部编码。
import { describe, it, expect } from 'vitest'
import { stageNarration } from '../src/lib/ask-stages'

describe('stageNarration', () => {
  it('后端六个阶段各有可读的叙事文案', () => {
    const keys = ['understanding', 'retrieving', 'evidence', 'generating', 'verifying', 'finalizing']
    for (const key of keys) {
      const text = stageNarration(key)
      expect(text).toMatch(/正在.+…$/)
      expect(text).not.toContain(key) // 内部 key 不得出现在用户可见文案里
    }
  })

  it('未知阶段给通用兜底，不暴露内部编码', () => {
    expect(stageNarration('some_internal_key_42')).not.toContain('some_internal_key_42')
    expect(stageNarration('')).toBe('正在处理…')
  })
})
