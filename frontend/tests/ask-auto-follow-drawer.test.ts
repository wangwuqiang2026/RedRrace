// 集成：流式 delta 到达后，问答抽屉的对话区（.drawer-body）要平滑滚到底。
// 单测覆盖"跟随/让位/恢复"的状态机；这里验证 KnowledgeHome 真的把控制器接到了滚动容器。
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'
import { askPrefill, askRequestId, requestAsk } from '../src/lib/ask-bridge'

const frame = (event: string, data: unknown): string =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

function mockStream() {
  const encoder = new TextEncoder()
  const payload = frame('delta', { text: '第一句已校验内容。' })
    + frame('result', {
      refusal: false, refusal_reason: null,
      answer: '第一句已校验内容。', citations: [], conflicts: [],
      suggestions: [], elapsed_ms: 1,
    })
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

describe('问答抽屉自动跟随集成', () => {
  beforeEach(() => {
    vi.stubGlobal('IntersectionObserver', class { observe() {} disconnect() {} })
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    askRequestId.value = 0
    askPrefill.value = ''
    document.body.innerHTML = ''
  })

  it('流式 delta 到达后对话区平滑滚到底部', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => ({ items: [], typeCounts: [], hotTerms: [] }) })
      .mockResolvedValueOnce(mockStream()))
    const w = mount(KnowledgeHome)
    await flushPromises()
    requestAsk()
    await flushPromises()
    expect(w.find('.ask-drawer').exists()).toBe(true)

    const scrollTo = vi.fn()
    Object.defineProperty(w.get('.drawer-body').element, 'scrollTo', {
      value: scrollTo, writable: true, configurable: true,
    })

    await w.find('.ask-drawer input[type=search]').setValue('红船精神')
    await w.find('.ask-drawer form').trigger('submit')
    await flushPromises()

    expect(scrollTo).toHaveBeenCalledWith({ top: expect.any(Number), behavior: 'smooth' })
  })
})
