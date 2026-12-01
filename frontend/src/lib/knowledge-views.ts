// 知识库多视图的纯逻辑：类型↔视图映射、年份/地域分组、关系图数据。
// 不依赖 Vue 或 DOM，供 KnowledgeHome 与测试共用。

/** 方案 B 的六种看法：目录、时间轴、地图（降级为省份索引）、精神图谱、人物墙、年表。 */
export type ViewMode = 'ledger' | 'timeline' | 'atlas' | 'graph' | 'people' | 'chronicle'

export const VIEW_MODES: ViewMode[] = ['ledger', 'timeline', 'atlas', 'graph', 'people', 'chronicle']

export const VIEW_LABELS: Record<ViewMode, string> = {
  ledger: '目录',
  timeline: '时间轴',
  atlas: '地图',
  graph: '精神图谱',
  people: '人物墙',
  chronicle: '年表',
}

/** 类型显示文案：底层 type=relation 在界面上显示为「精神」（用户裁定，仅改标签不改数据）。 */
export function displayTypeLabel(label: string): string {
  return label === 'relation' || label === '关系' ? '精神' : label
}

/** 类型筛选 → 视图：点侧栏类型时自动切到该类型最合适的看法。 */
export function viewForType(type: string | null): ViewMode {
  switch (type) {
    case 'event': return 'timeline'
    case 'place': return 'atlas'
    case 'relation': return 'graph'
    case 'person': return 'people'
    case 'time': return 'chronicle'
    default: return 'ledger'
  }
}

/** 视图 → 类型：点视图切换器时同步筛选，保证卡片与模板匹配（双向映射互逆）。 */
export function typeForView(mode: ViewMode): string | null {
  switch (mode) {
    case 'timeline': return 'event'
    case 'atlas': return 'place'
    case 'graph': return 'relation'
    case 'people': return 'person'
    // 年表是跨类型的时间索引，汇总所有带日期条目，与目录同属「全部」口径
    case 'chronicle': return null
    default: return null
  }
}

/** 从卡片名中提取第一个四位年份（18xx/19xx/20xx），无年份返回 null。
 *  含 18xx 是因为党史人物生卒（如毛泽东 1893—1976）需要参与编年排序。 */
export function yearOf(name: string): number | null {
  const match = name.match(/(?:18|19|20)\d{2}/)
  return match ? Number(match[0]) : null
}

type DateParts = { year: number | null; month: number | null; day: number | null }

/** 年份优先取卡片名，名称没有时退回事实；月日取第一段中文日期。 */
function dateParts(name: string, facts: { value: string }[]): DateParts {
  const text = [name, ...facts.map((f) => f.value)].join(' ')
  const nameYear = yearOf(name)
  // 时间卡常用 ISO 日期（2026-10-19）：名称没写年份时才采用，转成同一套中文日期口径
  const iso = nameYear === null ? text.match(/(?:18|19|20)\d{2}[-/.](\d{1,2})[-/.](\d{1,2})/) : null
  if (iso) {
    const month = Number(iso[1]) >= 1 && Number(iso[1]) <= 12 ? Number(iso[1]) : null
    return {
      year: Number(iso[0].slice(0, 4)),
      month,
      day: month && Number(iso[2]) >= 1 && Number(iso[2]) <= 31 ? Number(iso[2]) : null,
    }
  }
  const m = text.match(/(\d{1,2})\s*月/)?.[1]
  const d = text.match(/(\d{1,2})\s*日/)?.[1]
  const month = m && Number(m) >= 1 && Number(m) <= 12 ? Number(m) : null
  const day = month && d && Number(d) >= 1 && Number(d) <= 31 ? Number(d) : null
  return { year: nameYear ?? yearOf(text), month, day }
}

/**
 * 统一日期展示：月、日一律补零到两位，保证等宽对齐（1919年5月4日 → 1919年05月04日）。
 * 精确粒度仍在 DateParts / claims.time_granularity 里，展示层不丢信息、只统一书写。
 */
function dateLabel(p: DateParts): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  const m = p.month ? `${pad(p.month)}月` : ''
  const d = p.day ? `${pad(p.day)}日` : ''
  if (p.year === null) return m || d ? `${m}${d}` : '未标注时间'
  return `${p.year}年${m}${d}`
}

/**
 * 事件在时间轴上的日期刻度：中文日期而非 01/02/03，避免歧义
 * （ui-ux-pro-max：Date Formatting）。
 */
export function eventDateLabel(name: string, facts: { value: string }[]): string {
  return dateLabel(dateParts(name, facts))
}

export type DatedEntry<T> = { item: T; date: string; key: number }

/** 年表数据：只保留能定出年份的条目，按日期升序，供「时间轴=图形 / 年表=表格」共用。 */
export function datedEntries<T extends { name: string; facts: { value: string }[] }>(items: T[]): DatedEntry<T>[] {
  return items
    .map((item) => {
      const p = dateParts(item.name, item.facts)
      return {
        item,
        date: dateLabel(p),
        key: p.year === null ? -1 : p.year * 10000 + (p.month ?? 0) * 100 + (p.day ?? 0),
      }
    })
    .filter((row) => row.key >= 0)
    .sort((a, b) => a.key - b.key)
}

export type YearGroup<T> = { year: number | null; label: string; items: T[] }

/** 按年份升序分组；无年份的卡片归入末尾的「未标注时间」组。 */
export function groupByYear<T extends { name: string }>(items: T[]): YearGroup<T>[] {
  const buckets = new Map<number | null, T[]>()
  for (const item of items) {
    const year = yearOf(item.name)
    const key = year ?? null
    const bucket = buckets.get(key) ?? []
    bucket.push(item)
    buckets.set(key, bucket)
  }
  const years = [...buckets.keys()]
    .filter((y): y is number => y !== null)
    .sort((a, b) => a - b)
  const groups: YearGroup<T>[] = years.map((year) => ({
    year, label: `${year} 年`, items: buckets.get(year)!,
  }))
  const undated = buckets.get(null)
  if (undated?.length) groups.push({ year: null, label: '未标注时间', items: undated })
  return groups
}

/** 中国省级行政区名：只认名称中明确写出的，不按城市/常识臆测归属。 */
const PROVINCES = [
  '北京', '天津', '河北', '山西', '内蒙古', '辽宁', '吉林', '黑龙江',
  '上海', '江苏', '浙江', '安徽', '福建', '江西', '山东', '河南',
  '湖北', '湖南', '广东', '广西', '海南', '重庆', '四川', '贵州',
  '云南', '西藏', '陕西', '甘肃', '青海', '宁夏', '新疆', '香港', '澳门', '台湾',
]

/** 从卡片名括号里提取省份；没有明确写出则返回 null（归入「未标注地域」）。 */
export function provinceOf(name: string): string | null {
  for (const p of PROVINCES) if (name.includes(p)) return p
  return null
}

export type ProvinceGroup<T> = { province: string; items: T[] }

/** 按省份分组；未标注地域的卡片归末尾一组。 */
export function groupByProvince<T extends { name: string }>(items: T[]): ProvinceGroup<T>[] {
  const buckets = new Map<string, T[]>()
  for (const item of items) {
    const province = provinceOf(item.name) ?? '未标注地域'
    const bucket = buckets.get(province) ?? []
    bucket.push(item)
    buckets.set(province, bucket)
  }
  const named = [...buckets.keys()].filter((p) => p !== '未标注地域').sort((a, b) => a.localeCompare(b, 'zh-CN'))
  const groups = named.map((province) => ({ province, items: buckets.get(province)! }))
  const undated = buckets.get('未标注地域')
  if (undated?.length) groups.push({ province: '未标注地域', items: undated })
  return groups
}

/** 省级行政区中心点（经度/纬度），用于无坐标数据的地理分布点阵；只做示意定位，不冒充精确地图。 */
export const PROVINCE_CENTERS: Record<string, [number, number]> = {
  北京: [116.4, 39.9], 天津: [117.2, 39.1], 河北: [115.5, 38.0], 山西: [112.5, 37.6],
  内蒙古: [111.7, 40.8], 辽宁: [123.4, 41.8], 吉林: [125.3, 43.7], 黑龙江: [127.6, 47.5],
  上海: [121.5, 31.2], 江苏: [119.5, 33.0], 浙江: [120.2, 29.2], 安徽: [117.2, 31.8],
  福建: [118.0, 26.0], 江西: [115.9, 27.6], 山东: [118.0, 36.4], 河南: [113.5, 34.0],
  湖北: [112.3, 30.9], 湖南: [111.7, 27.6], 广东: [113.4, 23.3], 广西: [108.3, 22.8],
  海南: [109.8, 19.2], 重庆: [106.5, 29.6], 四川: [102.7, 30.6], 贵州: [106.7, 26.8],
  云南: [101.5, 25.0], 西藏: [88.4, 31.5], 陕西: [108.9, 34.3], 甘肃: [100.8, 38.5],
  青海: [96.0, 35.7], 宁夏: [106.2, 38.5], 新疆: [85.3, 41.3], 香港: [114.2, 22.3],
  澳门: [113.5, 22.2], 台湾: [121.0, 23.7],
}

export type ProvincePoint = { province: string; count: number; x: number; y: number }

/** 省份分布点：数量降序，中心点投影到 1000×680 的示意地图坐标。 */
export function provincePoints<T extends { name: string }>(items: T[]): { points: ProvincePoint[]; unknown: number } {
  const counts = new Map<string, number>()
  let unknown = 0
  for (const item of items) {
    const province = provinceOf(item.name)
    if (!province) {
      unknown += 1
      continue
    }
    counts.set(province, (counts.get(province) ?? 0) + 1)
  }
  const points = [...counts.entries()].map(([province, count]) => {
    const [lon, lat] = PROVINCE_CENTERS[province] ?? [105, 35]
    return {
      province,
      count,
      x: Math.round(40 + ((lon - 73) / 62) * 920),
      y: Math.round(30 + ((54 - lat) / 36) * 620),
    }
  }).sort((a, b) => b.count - a.count || a.province.localeCompare(b.province, 'zh-CN'))
  return { points, unknown }
}

export type GraphNode = { id: string; label: string; kind: 'card' | 'value' }
export type GraphEdge = { id: string; source: string; target: string; label: string; cardId: number }

/**
 * 从卡片的事实三元组构建图：主体 →（谓词）→ 取值。
 * 节点按名称去重；与卡片名相同的节点标为 card，其余为 value。
 */
export function buildGraph<T extends { cardId: number; name: string; facts: { subject: string; predicate: string; value: string }[] }>(
  items: T[],
): { nodes: GraphNode[]; edges: GraphEdge[] } {
  const nodes: GraphNode[] = []
  const seen = new Set<string>()
  const edges: GraphEdge[] = []
  const cardNames = new Set(items.map((it) => it.name.replace(/（[^）]*）$/, '')))
  const kindOf = (label: string): 'card' | 'value' => (cardNames.has(label) ? 'card' : 'value')
  for (const item of items) {
    for (const fact of item.facts) {
      const pair: [string, 'card' | 'value'][] = [
        [fact.subject, kindOf(fact.subject)],
        [fact.value, kindOf(fact.value)],
      ]
      for (const [label, kind] of pair) {
        if (seen.has(label)) continue
        seen.add(label)
        nodes.push({ id: label, label, kind })
      }
      edges.push({
        id: `${item.cardId}-${fact.subject}-${fact.predicate}-${fact.value}`,
        source: fact.subject, target: fact.value,
        label: fact.predicate, cardId: item.cardId,
      })
    }
  }
  return { nodes, edges }
}
