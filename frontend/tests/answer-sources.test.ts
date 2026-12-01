// 无引用的答案（如元问题直答）不应渲染「引用来源」空标题。
// 真接口链路：fetch 替身返回 SSE 流，走 KnowledgeHome 的 askApiStream → result → 渲染。
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'
import { askPrefill, askRequestId, requestAsk } from '../src/lib/ask-bridge'

const frame = (event: string, data: unknown): string =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

function mockStream(answer: Record<string, unknown>) {
  const encoder = new TextEncoder()
  const payload = frame('result', answer)
  return {
    ok: true,
    body: {
      getReader() {
        let sent = false
        return {
          async read() {
            if (sent) return { done: true, value: undefined }
            sent = true
            return { done: false, value: encoder.encode(payload) }
          },
          releaseLock() {},
        }
      },
    },
  }
}

function baseAnswer(citations: unknown[]) {
  return {
    refusal: false,
    refusal_reason: null,
    answer: '你好，我是 RedTrace 红色文化知识问答助手。',
    citations,
    conflicts: [],
    suggestions: [],
    elapsed_ms: 1,
  }
}

async function askAndRender(answer: Record<string, unknown>) {
  vi.stubGlobal('fetch', vi.fn()
    .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [], typeCounts: [], hotTerms: [] }) })
    .mockResolvedValueOnce(mockStream(answer)))
  const w = mount(KnowledgeHome)
  await flushPromises()
  // 抽屉默认关闭：通过顶栏桥接请求打开它（不预填，避免自动发出第二次提问消耗 SSE 替身）
  requestAsk()
  await flushPromises()
  expect(w.find('.ask-drawer').exists()).toBe(true)
  await w.find('.ask-drawer input[type=search]').setValue('你好')
  await w.find('.ask-drawer form').trigger('submit')
  await flushPromises()
  return w
}

describe('KnowledgeHome 引用来源区', () => {
  beforeEach(() => {
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      disconnect() {}
    })
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    askRequestId.value = 0
    askPrefill.value = ''
    document.body.innerHTML = ''
  })

  it('元问题直答无引用时，不渲染引用来源标题', async () => {
    const w = await askAndRender(baseAnswer([]))
    expect(w.find('.answer-sources-title').exists()).toBe(false)
  })

  it('引用来源默认折叠，不占回答空间', async () => {
    const w = await askAndRender(baseAnswer([{
      index: 1,
      claim: '某校于一九二五年创设',
      locator: { page: null, paragraph: null, heading_path: ['沿革'], quote: '该校于一九二五年创设', url_anchor: null },
      source: {
        source_id: 'S001', title: '某校简史', publisher: '人民出版社', publish_date: '1985',
        url_or_path: 'data/raw/articles/S001.html', access_date: '2026-11-13',
        license_note: '公开', corpus_tier: '核心', media_type: '文章',
        domain: null, sections: [], verified: true,
      },
      verified: true,
    }]))
    const sources = w.find('.answer-sources')
    expect(sources.exists()).toBe(true)
    expect(sources.element.tagName).toBe('DETAILS')
    expect(sources.attributes('open')).toBeUndefined()
  })

  it('同一来源的多个引用合并成一行，编号全部保留', async () => {
    const citation = (index: number, sourceId: string, title: string) => ({
      index,
      claim: '某校于一九二五年创设',
      locator: { page: null, paragraph: null, heading_path: ['沿革'], quote: '该校于一九二五年创设', url_anchor: null },
      source: {
        source_id: sourceId, title, publisher: '人民出版社', publish_date: '1985',
        url_or_path: 'data/raw/articles/S001.html', access_date: '2026-11-13',
        license_note: '公开', corpus_tier: '核心', media_type: '文章',
        domain: null, sections: [], verified: true,
      },
      verified: true,
    })
    const w = await askAndRender(baseAnswer([
      citation(1, 'S001', '某校简史'),
      citation(6, 'S001', '某校简史'),
      citation(6, 'S001', '某校简史'),
      citation(2, 'S002', '另一简史'),
    ]))
    const buttons = w.findAll('.answer-source')
    expect(buttons.length).toBe(2)
    expect(buttons[0].text()).toContain('[1][6]')
    expect(buttons[0].text()).not.toContain('[6][6]')
    expect(buttons[0].text()).toContain('某校简史')
    expect(buttons[1].text()).toContain('[2]')
    expect(buttons[1].text()).toContain('另一简史')
  })

  it('有引用时仍渲染来源标题与来源按钮', async () => {
    const w = await askAndRender(baseAnswer([{
      index: 1,
      claim: '某校于一九二五年创设',
      locator: { page: null, paragraph: null, heading_path: ['沿革'], quote: '该校于一九二五年创设', url_anchor: null },
      source: {
        source_id: 'S001', title: '某校简史', publisher: '人民出版社', publish_date: '1985',
        url_or_path: 'data/raw/articles/S001.html', access_date: '2026-11-13',
        license_note: '公开', corpus_tier: '核心', media_type: '文章',
        domain: null, sections: [], verified: true,
      },
      verified: true,
    }]))
    expect(w.find('.answer-sources-title').exists()).toBe(true)
    expect(w.findAll('.answer-source').length).toBe(1)
  })
})
