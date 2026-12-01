// 全局问答入口：从右下角悬浮按钮改为顶栏最右端的 /ask 链接，各页面稳定可达。
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import App from '../src/App.vue'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'
import { router } from '../src/router'

function mockKnowledge() {
  return {
    ok: true,
    json: async () => ({
      query: null, type: null, totalCards: 0, totalClaims: 0, totalSources: 0,
      returned: 0, typeCounts: [], hotTerms: [], items: [], corpusNote: '',
    }),
  }
}

describe('顶栏全局问答入口', () => {
  beforeEach(async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockKnowledge()))
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      disconnect() {}
    })
    await router.push('/')
    await flushPromises()
  })

  it('顶栏最右端渲染 AI 提问按钮，且不挤占主导航', async () => {
    const w = mount(App, { global: { plugins: [router] } })
    await router.isReady()
    await flushPromises()
    const btn = w.get('button.header-ask')
    expect(btn.text()).toContain('AI 提问')
    expect(btn.attributes('type')).toBe('button')
    // 独立放在 nav 之外，三个浏览视角的导航位不受影响
    expect(w.find('nav button.header-ask').exists()).toBe(false)
  })

  it('顶栏按钮跳到知识库页并通过桥接请求展开问答抽屉', async () => {
    const app = mount(App, { global: { plugins: [router] } })
    await router.isReady()
    await flushPromises()
    const home = mount(KnowledgeHome)
    await flushPromises()
    expect(home.find('.ask-drawer').exists()).toBe(false)

    await app.get('button.header-ask').trigger('click')
    await flushPromises()

    expect(home.find('.ask-drawer').exists()).toBe(true)
    expect(router.currentRoute.value.path).toBe('/knowledge')
  })

  it('首页不再有右下角悬浮提问按钮', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    expect(w.find('.ask-fab').exists()).toBe(false)
  })
})
