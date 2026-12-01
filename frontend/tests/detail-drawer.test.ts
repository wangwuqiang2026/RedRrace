// 条目详情抽屉：列表只给概览片段，完整引文/出处只在详情；抽屉内可连续浏览相关条目。
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'

const LONG_TEXT = '权威党史资料指出，孙中山为首的南京临时政府仅存在三个月即被北洋军阀政府取代，但这场革命开辟了20世纪伟大中国革命的时代。作为中国近代历史上第一次大规模反帝反封建的民族民主革命，它推翻了清王朝的封建统治，结束了统治中国几千年的君主专制制度，建立了中华民国，促进了中国人的思想解放和中华民族的觉醒，激励起一大批志士仁人为争取民族独立、人民解放和实行民主而英勇奋斗。'

function mockKnowledge() {
  const source = {
    sourceId: 'S001', title: '某来源', publisher: '某机构',
    publishDate: '2024-01-01', mediaType: '文章', verified: true,
  }
  return {
    ok: true,
    json: async () => ({
      query: null, type: null, totalCards: 2, totalClaims: 3, totalSources: 1,
      returned: 2, typeCounts: [], hotTerms: [], corpusNote: '',
      items: [
        {
          cardId: 1, type: 'event', typeLabel: '事件', name: '某事件',
          summary: LONG_TEXT, // 与首条引文同文 → 详情里不重复展示摘要
          source,
          facts: [
            { claimId: 7, subject: '某事件', predicate: '主要内容', value: LONG_TEXT, quote: LONG_TEXT, locator: '{"page":1}', confidence: 0.9 },
            { claimId: 8, subject: '某事件', predicate: '时间', value: '1911年', quote: '引文二', locator: '{"page":2}', confidence: 0.8 },
          ],
        },
        {
          cardId: 2, type: 'event', typeLabel: '事件', name: '相关事件',
          summary: '另一条同来源的摘要。', source,
          facts: [
            { claimId: 9, subject: '相关事件', predicate: '主要内容', value: '相关引文', quote: '相关引文', locator: '{"page":3}', confidence: 0.7 },
          ],
        },
      ],
    }),
  }
}

describe('条目详情抽屉', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockKnowledge()))
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      disconnect() {}
    })
  })

  it('列表只给概览，点击后详情抽屉展示全部事实与来源', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    expect(w.find('.detail-drawer').exists()).toBe(false)
    expect(w.find('.fact-quote').exists()).toBe(false)

    await w.get('.record-overview').trigger('click')
    await flushPromises()

    const detail = w.get('.detail-drawer')
    expect(detail.text()).toContain('某事件')
    expect(detail.findAll('.fact-quote')).toHaveLength(2)
    expect(detail.text()).toContain('某来源')
    expect(detail.text()).toContain('就此事提问')
  })

  it('概览只给片段，完整引文只在详情里出现', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()

    const preview = w.get('.record-summary').text()
    // 概要必须由完整句子组成：不切半句、不补省略号
    expect(preview.endsWith('。')).toBe(true)
    expect(preview).not.toContain('…')
    expect(LONG_TEXT.startsWith(preview)).toBe(true)
    expect(preview.length).toBeLessThan(LONG_TEXT.length)

    await w.get('.record-overview').trigger('click')
    await flushPromises()
    expect(w.get('.detail-drawer').findAll('.fact-quote')[0].text()).toBe(LONG_TEXT)
    expect(w.get('.detail-drawer').text()).toContain('逐字引文与出处')
  })

  it('详情里点相关条目可连续浏览，不必关掉抽屉', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await w.get('.record-overview').trigger('click')
    await flushPromises()

    const related = w.get('.detail-related')
    expect(related.text()).toContain('相关事件')
    await related.get('.related-link').trigger('click')
    await flushPromises()

    expect(w.get('.detail-drawer').text()).toContain('相关事件')
    expect(w.get('.detail-drawer h2').text()).toBe('相关事件')
  })

  it('Esc 关闭详情抽屉', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await w.get('.record-overview').trigger('click')
    expect(w.find('.detail-drawer').exists()).toBe(true)

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(w.find('.detail-drawer').exists()).toBe(false)
  })

  it('「就此事提问」收起详情、打开问答并预填问题', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await w.get('.record-overview').trigger('click')
    await flushPromises()

    await w.get('.detail-ask-btn').trigger('click')
    await flushPromises()

    expect(w.find('.detail-drawer').exists()).toBe(false)
    expect(w.find('.ask-drawer').exists()).toBe(true)
    expect((w.get('#drawer-input').element as HTMLInputElement).value).toBe('请介绍「某事件」')
  })
})
