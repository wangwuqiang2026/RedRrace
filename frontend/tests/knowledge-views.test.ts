// 知识库多视图的纯逻辑：类型↔视图映射、年份/地域分组、关系图数据。
import { describe, it, expect } from 'vitest'
import {
  viewForType,
  typeForView,
  yearOf,
  groupByYear,
  eventDateLabel,
  datedEntries,
  provincePoints,
  provinceOf,
  groupByProvince,
  buildGraph,
  VIEW_MODES,
  VIEW_LABELS,
  displayTypeLabel,
  type ViewMode,
} from '../src/lib/knowledge-views'

describe('视图清单与类型联动（方案 B 六种看法）', () => {
  it('六种视图按方案顺序排列，文案对应', () => {
    expect(VIEW_MODES).toEqual<ViewMode[]>(['ledger', 'timeline', 'atlas', 'graph', 'people', 'chronicle'])
    expect(VIEW_LABELS).toEqual({
      ledger: '目录',
      timeline: '时间轴',
      atlas: '地图',
      graph: '精神图谱',
      people: '人物墙',
      chronicle: '年表',
    })
  })

  it('点类型筛选联动到对应视图', () => {
    expect(viewForType(null)).toBe('ledger')
    expect(viewForType('event')).toBe('timeline')
    expect(viewForType('place')).toBe('atlas')
    expect(viewForType('relation')).toBe('graph')
    expect(viewForType('person')).toBe('people')
    expect(viewForType('time')).toBe('chronicle')
    expect(viewForType('unknown')).toBe('ledger')
  })

  it('点视图按钮联动回对应类型（目录与年表为跨类型视图）', () => {
    expect(typeForView('ledger')).toBe(null)
    expect(typeForView('chronicle')).toBe(null)
    for (const mode of ['timeline', 'atlas', 'graph', 'people'] as ViewMode[]) {
      expect(viewForType(typeForView(mode))).toBe(mode)
    }
  })

  it('关系标签显示为精神，其余标签保持原样', () => {
    expect(displayTypeLabel('关系')).toBe('精神')
    expect(displayTypeLabel('relation')).toBe('精神')
    expect(displayTypeLabel('事件')).toBe('事件')
    expect(displayTypeLabel('人物')).toBe('人物')
  })
})

describe('事件时间轴：年份提取与分组', () => {
  it('从卡片名提取四位年份', () => {
    expect(yearOf('辛亥革命（1911年）')).toBe(1911)
    expect(yearOf('中共二大（1922年7月16—23日）')).toBe(1922)
    expect(yearOf('郴州')).toBeNull()
  })

  it('按年份升序分组，无年份归末尾', () => {
    const groups = groupByYear([
      { name: '中共二大（1922年）', id: 2 },
      { name: '郴州', id: 9 },
      { name: '辛亥革命（1911年）', id: 1 },
    ])
    expect(groups.map((g) => g.year)).toEqual([1911, 1922, null])
    expect(groups[0]?.label).toBe('1911 年')
    expect(groups.at(-1)?.label).toBe('未标注时间')
  })

  it('事件日期取卡片名年份与事实中的月日，按中文格式展示', () => {
    expect(eventDateLabel('辛亥革命（1911年）', [{ value: '1911 年 10 月辛亥革命爆发。' }])).toBe('1911年10月')
    expect(eventDateLabel('五四运动（1919年）', [{ value: '1919 年 5 月 4 日，学生在天安门集会。' }])).toBe('1919年05月04日')
  })

  it('缺月日只给年份，缺年份归入未标注时间', () => {
    expect(eventDateLabel('某事件（1920年）', [{ value: '某事件。' }])).toBe('1920年')
    expect(eventDateLabel('某事件', [])).toBe('未标注时间')
  })

  it('年份可由事实兜底，年表按日期升序且跳过无日期条目', () => {
    expect(eventDateLabel('某事件', [{ value: '1921年7月23日召开。' }])).toBe('1921年07月23日')
    expect(eventDateLabel('发布时间', [{ value: '2026-10-19' }])).toBe('2026年10月19日')
    const rows = datedEntries([
      { name: '乙（1923年5月）', facts: [{ value: 'x' }] },
      { name: '无日期', facts: [] },
      { name: '甲（1919年5月4日）', facts: [] },
    ])
    expect(rows.map((r) => r.item.name)).toEqual(['甲（1919年5月4日）', '乙（1923年5月）'])
    expect(rows[0].date).toBe('1919年05月04日')
  })
})

describe('地点地图（无坐标降级为省份索引）', () => {
  it('从名称括号中提取明确写出的省份，不臆测', () => {
    expect(provinceOf('井冈山革命博物馆（江西井冈山）')).toBe('江西')
    expect(provinceOf('中共一大纪念馆（上海兴业路）')).toBe('上海')
    expect(provinceOf('韶山毛泽东同志故居（湖南韶山）')).toBe('湖南')
    expect(provinceOf('郴州')).toBeNull()
    expect(provinceOf('中国档案报')).toBeNull()
  })

  it('按省份分组，未标注地域归末尾', () => {
    const groups = groupByProvince([
      { name: '韶山（湖南韶山）', id: 1 },
      { name: '郴州', id: 2 },
      { name: '井冈山（江西井冈山）', id: 3 },
      { name: '娄山关', id: 4 },
    ])
    expect(groups.map((g) => g.province)).toEqual(['湖南', '江西', '未标注地域'])
    expect(groups[0]?.items.map((i) => i.id)).toEqual([1])
    expect(groups.at(-1)?.items.map((i) => i.id)).toEqual([2, 4])
  })

  it('地理分布按数量降序，省份中心点落在图幅内', () => {
    const { points, unknown } = provincePoints([
      { name: 'a（江西南昌）' },
      { name: 'b（江西九江）' },
      { name: 'c（北京）' },
      { name: 'd' },
    ])
    expect(points.map((p) => p.province)).toEqual(['江西', '北京'])
    expect(points[0].count).toBe(2)
    expect(unknown).toBe(1)
    expect(points.every((p) => p.x >= 0 && p.x <= 1000 && p.y >= 0 && p.y <= 680)).toBe(true)
  })
})

describe('精神图谱：从真实三元组构建图数据', () => {
  const cards = [
    {
      cardId: 1, name: '伟大建党精神',
      facts: [
        { subject: '中国共产党人', predicate: '形成', value: '伟大建党精神' },
        { subject: '伟大建党精神', predicate: '包含', value: '坚持真理、坚守理想' },
      ],
    },
  ]

  it('每条事实生成一条从主体到取值的边，边带谓词与所属卡片', () => {
    const { edges } = buildGraph(cards)
    expect(edges).toHaveLength(2)
    expect(edges[0]).toMatchObject({
      source: '中国共产党人', target: '伟大建党精神',
      label: '形成', cardId: 1,
    })
  })

  it('节点按名称去重，并区分卡片节点与取值节点', () => {
    const { nodes } = buildGraph(cards)
    expect(nodes.map((n) => n.label)).toEqual([
      '中国共产党人', '伟大建党精神', '坚持真理、坚守理想',
    ])
    expect(nodes.find((n) => n.label === '伟大建党精神')?.kind).toBe('card')
  })

  it('空输入返回空图', () => {
    expect(buildGraph([])).toEqual({ nodes: [], edges: [] })
  })
})
