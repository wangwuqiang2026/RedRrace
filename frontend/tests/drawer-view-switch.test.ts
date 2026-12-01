// 抽屉打开时切换「浏览方式」不应关闭问答窗口。
// 根因不是 chooseView 主动关，而是全屏遮罩盖住了浏览栏，点击被遮罩的 @click 吃掉。
// 改成遮罩只管视觉、点击穿透，文档级监听只在「抽屉外且非浏览栏」时关闭。
import { readFileSync } from 'node:fs'
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'
import { askPrefill, askRequestId, requestAsk } from '../src/lib/ask-bridge'

describe('抽屉打开时切换浏览方式', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({ query: null, type: null, totalCards: 0, totalClaims: 0,
        totalSources: 0, returned: 0, typeCounts: [], hotTerms: [], items: [], corpusNote: '' }),
    }))
    vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    askRequestId.value = 0
    askPrefill.value = ''
    document.body.innerHTML = ''
  })

  it('遮罩不拦截点击，浏览栏能被真正点到', () => {
    const src = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(src).toMatch(/\.ask-scrim\s*\{[^}]*pointer-events:\s*none/)
  })

  it('点击浏览方式仍切换视图，问答抽屉保持打开', async () => {
    const w = mount(KnowledgeHome, { attachTo: document.body })
    await flushPromises()
    requestAsk()
    await flushPromises()
    expect(w.find('.ask-drawer').exists()).toBe(true)

    await w.find('.view-bar button').trigger('click')
    await flushPromises()
    expect(w.find('.ask-drawer').exists()).toBe(true)
  })

  it('点击条目概览能打开详情，不被外部关闭监听误关', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        query: null, type: null, totalCards: 1, totalClaims: 1, totalSources: 1,
        returned: 1, typeCounts: [], hotTerms: [], corpusNote: '',
        items: [{
          cardId: 1, type: 'event', typeLabel: '事件', name: '某事件', summary: '一段摘要。',
          source: { sourceId: 'S001', title: '某来源', publisher: '某机构',
            publishDate: '2024-01-01', mediaType: '文章', verified: true },
          facts: [{ claimId: 7, subject: '某事件', predicate: '主要内容',
            value: '完整记载。', quote: '完整记载。', locator: '{"page":1}', confidence: 0.9 }],
        }],
      }),
    }))
    const w = mount(KnowledgeHome, { attachTo: document.body })
    await flushPromises()
    await w.get('.record-overview').trigger('click')
    await flushPromises()
    expect(w.find('.detail-drawer').exists()).toBe(true)
  })

  it('点击抽屉外的其他区域仍关闭抽屉', async () => {
    const w = mount(KnowledgeHome, { attachTo: document.body })
    await flushPromises()
    requestAsk()
    await flushPromises()

    await w.find('.page-body').trigger('click')
    await flushPromises()
    expect(w.find('.ask-drawer').exists()).toBe(false)
  })
})
