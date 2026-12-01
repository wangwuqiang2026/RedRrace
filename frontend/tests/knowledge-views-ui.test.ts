// 方案 B 六视图 UI：每种视图有实质形态，类型与视图双向联动，卡片不串台。
import { readFileSync } from 'node:fs'
import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import KnowledgeHome from '../src/views/KnowledgeHome.vue'

function mockKnowledge() {
  const source = {
    sourceId: 'X001', title: '某汇编', publisher: '某机构',
    publishDate: '2024-01-01', mediaType: '汇编', verified: true,
  }
  const fact = (subject: string, predicate: string, value: string) => ({
    claimId: 1, subject, predicate, value,
    quote: `${subject}${predicate}${value}。`, locator: '{"page":1}', confidence: 0.9,
  })
  const items = [
    {
      cardId: 1, type: 'event', typeLabel: '事件', name: '辛亥革命（1911年）',
      summary: '辛亥革命爆发。', source,
      facts: [fact('辛亥革命', '发生时间', '1911 年 10 月辛亥革命爆发。')],
    },
    {
      cardId: 2, type: 'person', typeLabel: '人物', name: '毛泽东（1893—1976）',
      summary: '毛泽东是重要领导人。', source,
      facts: [fact('毛泽东', '身份', '领导人')],
    },
    {
      cardId: 3, type: 'relation', typeLabel: '关系', name: '伟大建党精神',
      summary: '伟大建党精神的内涵。', source,
      facts: [
        fact('中国共产党人', '形成', '伟大建党精神'),
        fact('伟大建党精神', '包含', '坚持真理、坚守理想，这是伟大建党精神的核心内涵之一，需要长期坚持和不断发扬。'),
      ],
    },
    {
      cardId: 4, type: 'place', typeLabel: '地点', name: '井冈山革命博物馆（江西井冈山）',
      summary: '井冈山革命博物馆。', source,
      facts: [fact('井冈山', '事件地点', '江西')],
    },
    {
      cardId: 5, type: 'time', typeLabel: '时间', name: '发布时间',
      summary: '文章的发布及刊载时间。', source,
      facts: [fact('发布时间', '事件时间', '2026-10-19')],
    },
  ]
  const respond = (type: string | null) => ({
    ok: true,
    json: async () => {
      const matched = type ? items.filter((i) => i.type === type) : items
      return {
        query: null, type, totalCards: matched.length, totalClaims: matched.length, totalSources: 1,
        returned: matched.length,
        typeCounts: [
          { type: 'event', label: '事件', count: 1 },
          { type: 'person', label: '人物', count: 1 },
          { type: 'relation', label: '关系', count: 1 },
          { type: 'place', label: '地点', count: 1 },
          { type: 'time', label: '时间', count: 1 },
        ],
        hotTerms: [], corpusNote: '', items: matched,
      }
    },
  })
  return respond
}

async function viewBy(w: ReturnType<typeof mount>, label: string) {
  const btn = w.findAll('.view-btn').find((b) => b.text() === label)
  if (!btn) throw new Error(`找不到视图按钮：${label}`)
  await btn.trigger('click')
  await flushPromises()
}

describe('方案 B：六种视图', () => {
  beforeEach(() => {
    const respond = mockKnowledge()
    vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
      const type = new URL(url, 'http://localhost').searchParams.get('type')
      return Promise.resolve(respond(type))
    }))
    vi.stubGlobal('IntersectionObserver', class {
      observe() {}
      disconnect() {}
    })
  })

  it('默认目录视图，六个视图按钮齐全，搜索框仍在', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()

    expect(w.find('.ledger').exists()).toBe(true)
    expect(w.findAll('.view-btn').map((b) => b.text())).toEqual([
      '目录', '时间轴', '地图', '精神图谱', '人物墙', '年表',
    ])
    expect(w.find('input[type="search"]').exists()).toBe(true)
  })

  it('左侧筛选栏已移除，搜索框与视图切换同处工具条', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()

    expect(w.find('.filter-sidebar').exists()).toBe(false)
    expect(w.find('.stage-toolbar').exists()).toBe(true)
    expect(w.find('.stage-toolbar .search-bar').exists()).toBe(true)
    expect(w.find('.stage-toolbar .view-switch').exists()).toBe(true)
  })

  it('目录是统一索引行：无半调子 Hero、编号从 01 起可见、按时间升序', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()

    expect(w.findAll('.record-lead').length).toBe(0)
    const rows = w.findAll('.record-row')
    expect(rows.length).toBeGreaterThan(0)
    // 首条编号 01，等宽可见（不再隐藏首条编号）
    expect(rows[0]!.find('.record-index').text()).toBe('01')
    // 按时间升序：1893 毛泽东 → 1911 辛亥革命 → 2026 发布时间 → 无日期
    // 人物卡没有眉标，用整行文本判断其年份出现在辛亥革命之前
    const texts = rows.map((r) => r.text())
    expect(texts[0]).toContain('1893')
    expect(texts[1]).toContain('1911')
    expect(texts[2]).toContain('2026')
  })

  it('地图有地理分布点阵与省份计数，不只是分组列表', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '地图')

    expect(w.find('.geo-map').exists()).toBe(true)
    expect(w.findAll('.geo-point').length).toBeGreaterThan(0)
    expect(w.text()).toContain('按卡片名称中的地域词归类')
  })

  it('地图一次取满地点，地理分布不只是一页', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '地图')

    const last = String(vi.mocked(globalThis.fetch).mock.calls.at(-1)?.[0])
    expect(new URL(last, 'http://localhost').searchParams.get('limit')).toBe('200')
  })

  it('地图自动续页，直到取完所有地点', async () => {
    const source = {
      sourceId: 'X001', title: '某汇编', publisher: '某机构',
      publishDate: '2024-01-01', mediaType: '汇编', verified: true,
    }
    const offsets: number[] = []
    vi.stubGlobal('fetch', vi.fn().mockImplementation((url: string) => {
      const u = new URL(url, 'http://localhost')
      const offset = Number(u.searchParams.get('offset') ?? 0)
      const total = 236
      const items = u.searchParams.get('type') !== 'place' ? [] : Array.from(
        { length: Math.min(200, total - offset) },
        (_, i) => ({
          cardId: offset + i + 1, type: 'place', typeLabel: '地点',
          name: `地点${offset + i + 1}（江西南昌）`, summary: '某地。', source, facts: [],
        }),
      )
      if (items.length) offsets.push(offset)
      return Promise.resolve({
        ok: true,
        json: async () => ({
          query: null, type: 'place', totalCards: total, totalClaims: 0, totalSources: 1,
          returned: items.length, typeCounts: [], hotTerms: [], corpusNote: '', items,
        }),
      })
    }))

    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '地图')

    expect(offsets).toEqual([0, 200])
    expect(w.findAll('.atlas-card')).toHaveLength(236)
  })

  it('图谱取值节点用短标签，不再是一串截断的省略号', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '精神图谱')

    const labels = w.findAll('.graph-node text').map((t) => t.text())
    expect(labels).toContain('坚持真理、坚守理想')
    expect(labels.every((l) => !l.endsWith('…'))).toBe(true)
  })

  it('人物墙头像与卡片风格全局统一', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '人物墙')

    expect(w.findAll('.person-tile').length).toBeGreaterThan(0)
    const css = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(css).toMatch(/\.person-tile-portrait\s*\{[^}]*width:\s*80px[^}]*height:\s*80px/)
    expect(css).toMatch(/\.person-tile\s*\{[^}]*display:\s*flex[^}]*flex-direction:\s*column/)
    expect(css).toMatch(/\.record-overview\s*\{[^}]*border-radius:\s*var\(--radius-1\)/)
  })

  it('年表汇总所有带日期条目，不只是一条时间卡', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '年表')

    expect(w.findAll('.chronicle-row').length).toBeGreaterThan(1)
    expect(w.text()).toContain('1911年10月')
    expect(w.text()).toContain('2026年10月19日')
  })

  it('事件→时间轴：一条连续主轴、年份节点与事件日期刻度，不是分组列表', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '时间轴')

    expect(w.find('.timeline-groups').exists()).toBe(true)
    // 一条贯穿所有年份的主轴，而非每组画一条横线
    expect(w.find('.timeline-axis').exists()).toBe(true)
    expect(w.findAll('.year-rail .year-tick').length).toBeGreaterThan(0)
    // 每个事件卡在轴上都有自己的日期刻度
    expect(w.findAll('.year-item .year-date').length).toBeGreaterThan(0)
    expect(w.get('.year-date').text()).toBe('1911年10月')
    expect(w.text()).toContain('1911 年')
    expect(w.text()).toContain('辛亥革命')
    expect(w.find('.ledger').exists()).toBe(false)

    // 年份水印 + 卡片限宽，避免一行文字拉满通栏
    expect(w.get('.year-group').attributes('data-year')).toBe('1911')
    const css = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(css).toContain('attr(data-year)')
    expect(css).toMatch(/\.year-card\s*\{[^}]*max-width/)
  })

  it('地点→地图降级为省份索引：按省份分组', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '地图')

    expect(w.find('.atlas-view').exists()).toBe(true)
    expect(w.text()).toContain('江西')
    expect(w.text()).toContain('井冈山革命博物馆')
    expect(w.text()).toContain('按卡片名称中的地域词归类')
  })

  it('关系（显示为精神）→精神图谱：SVG 连线与节点', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '精神图谱')

    expect(w.find('.graph-view').exists()).toBe(true)
    expect(w.find('.graph-view svg').exists()).toBe(true)
    expect(w.findAll('.graph-edge').length).toBeGreaterThan(0)
    expect(w.text()).toContain('中国共产党人')
    expect(w.text()).toContain('坚持真理、坚守理想')
  })

  it('人物→人物墙：档案照网格，无事件卡混入', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '人物墙')

    expect(w.find('.people-wall').exists()).toBe(true)
    expect(w.text()).toContain('毛泽东')
    expect(w.text()).not.toContain('辛亥革命')
  })

  it('时间→年表：表格形态，有时间值与记载', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '年表')

    expect(w.find('.chronicle-table').exists()).toBe(true)
    expect(w.text()).toContain('2026年10月19日')
    expect(w.text()).toContain('发布时间')
  })

  it('点视图按钮即切换类型请求，不依赖已移除的侧栏筛选', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()

    const fetchMock = vi.mocked(globalThis.fetch)
    const requestedTypes = () => fetchMock.mock.calls.map(
      ([url]) => new URL(String(url), 'http://localhost').searchParams.get('type'),
    )

    await viewBy(w, '精神图谱')
    expect(w.find('.graph-view').exists()).toBe(true)
    expect(requestedTypes()).toContain('relation')

    await viewBy(w, '地图')
    expect(w.find('.atlas-view').exists()).toBe(true)
    expect(requestedTypes()).toContain('place')

    // 年表汇总所有带日期条目，因此不再带 type 过滤
    await viewBy(w, '年表')
    expect(w.find('.chronicle-table').exists()).toBe(true)
    expect(requestedTypes().at(-1)).toBe(null)

    await viewBy(w, '目录')
    expect(w.find('.ledger').exists()).toBe(true)
  })

  it('详情抽屉里关系类型仍显示为「精神」（只改显示文案）', async () => {
    const w = mount(KnowledgeHome)
    await flushPromises()
    await viewBy(w, '精神图谱')
    await w.get('.graph-node').trigger('click')
    await flushPromises()

    expect(w.get('.detail-drawer .type-badge').text()).toBe('精神')
  })

  it('六种视图的卡片都能打开同一个详情抽屉', async () => {
    for (const [label, selector] of [
      ['目录', '.record-overview'],
      ['时间轴', '.year-card'],
      ['地图', '.atlas-card'],
      ['精神图谱', '.graph-node'],
      ['人物墙', '.person-tile'],
      ['年表', '.chronicle-row'],
    ]) {
      const w = mount(KnowledgeHome)
      await flushPromises()
      await viewBy(w, label)
      await w.get(selector).trigger('click')
      await flushPromises()
      expect(w.find('.detail-drawer').exists()).toBe(true)
      w.unmount()
    }
  })
})
