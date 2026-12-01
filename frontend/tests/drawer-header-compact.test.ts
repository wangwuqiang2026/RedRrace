// 问答抽屉顶部标题区压紧：把固定的 24px 上内边距和提示行的 16px 下外边距收掉，
// 省出的高度全部给中间的回答气泡区（方案 1：保留标题与提示，只收间距）。
import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'

const src = readFileSync('src/views/KnowledgeHome.vue', 'utf8')

describe('问答抽屉标题区压紧', () => {
  it('标题区上内边距从 24px 收到 12px，左右仍与气泡对齐', () => {
    expect(src).toMatch(/\.drawer-pane\s*\{[^}]*padding:\s*var\(--space-3\)\s+var\(--space-6\)\s+0/)
  })

  it('提示文字上下外边距从 8/16px 收到 4/8px', () => {
    expect(src).toMatch(/\.drawer-hint\s*\{[^}]*margin:\s*var\(--space-1\)\s+0\s+var\(--space-2\)/)
  })
})
