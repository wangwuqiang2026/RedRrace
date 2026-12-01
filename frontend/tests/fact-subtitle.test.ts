// 事实小标题：去掉悬空的「 / 」，统一用赭红小标题 + 字左侧极小竖线，
// 与下方引文 .fact-quote 的竖线呼应（value 与 quote 去重后，斜杠原本会单独留在标题后）。
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { readFileSync } from 'node:fs'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'

const QUOTE = '逗号后面的内容作为一个事实引文，与原文逐字一致。'

function mockKnowledge() {
  return {
    ok: true,
    json: async () => ({
      query: null, type: null, totalCards: 1, totalClaims: 1, totalSources: 1,
      returned: 1, typeCounts: [], hotTerms: [], corpusNote: '',
      items: [{
        cardId: 1, type: 'event', typeLabel: '事件', name: '某事件',
        summary: '一段与引文不重复的摘要。',
        source: {
          sourceId: 'S001', title: '某来源', publisher: '某机构',
          publishDate: '2024-01-01', mediaType: '文章', verified: true,
        },
        facts: [{
          claimId: 7, subject: '某事件', predicate: '主要内容',
          value: QUOTE, // 与 quote 同文 → 去重后只显示谓词小标题
          quote: QUOTE, locator: '{"page":1}', confidence: 0.9,
        }],
      }],
    }),
  }
}

describe('事实小标题', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockKnowledge()))
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      disconnect() {}
    })
  })

  it('谓词作为干净的小标题呈现，不再带悬空斜杠', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    // 列表只给概览：事实不再铺开在长列表里
    expect(w.find('.fact-meta').exists()).toBe(false)
    // 点开详情抽屉后，事实引文才出现
    await w.get('.record-overview').trigger('click')
    await flushPromises()
    const meta = w.get('.fact-meta')
    expect(meta.text()).toContain('主要内容')
    expect(meta.text()).not.toContain('/')
    expect(w.get('.predicate').text()).toBe('主要内容')
    // 去重后取值隐藏，但下方带竖线的引文仍在
    expect(w.get('.fact-quote').text()).toBe(QUOTE)
  })

  it('样式里移除了 predicate 的斜杠规则，改用极小竖线装饰', () => {
    const css = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(css).not.toContain(".predicate::after { content: ' /'")
    expect(css).toContain('.predicate::before')
    expect(css).toContain('background: var(--dm-red)')
  })
})
