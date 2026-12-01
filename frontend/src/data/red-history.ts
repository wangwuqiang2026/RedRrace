// ============================================================================
// src/data/red-history.ts —— 红色足迹数据（史实来源：backend/data/redtrace.db）
//
// 逐字取自 `claims`（predicate='事件地点' / '事件时间'）与 `cards` 的 value / quote / summary，
// 每条带 sourceId / cardId，可回链到 sources 表已登记来源（S014—S020 等）。
// 坐标为 SVG viewBox 0—100 的示意位置，按真实地理位置手工映射，非精确测绘。
// 文本不编造、不改写史实；日期与引文可在数据库中检索核对。
// ============================================================================

export type Era = 'longmarch' | 'resistance' | 'civilwar' | 'contemporary'

export interface TrailStop {
  id: string
  name: string
  x: number
  y: number
  date: string // 展示用日期（逐字取自 time_raw 或原文）
  year: number // 排序/播放用
  detail: string // cards.summary，逐字
  quote: string // claims.quote，逐字
  sourceId: string
  cardId: number
  question: string // 点击「就此事提问」预填的问题
}

export interface Trail {
  id: string
  name: string
  era: Era
  colorToken: string // tokens.css 中的 CSS 变量名
  stops: TrailStop[]
}

export interface MapSite {
  id: string
  name: string
  x: number
  y: number
  era: Era
  date: string
  detail: string
  quote: string
  sourceId: string
  cardId: number
  question: string
}

/** 两条真实行军轨迹，站点顺序即时间顺序，供轨迹连线与自动播放。 */
export const RED_TRAILS: Trail[] = [
  {
    id: 'central',
    name: '中央红军长征',
    era: 'longmarch',
    colorToken: '--dm-red',
    stops: [
      {
        id: 'yudu',
        name: '于都',
        x: 60,
        y: 69,
        date: '1934年10月17日至20日',
        year: 1934,
        detail: '1934年10月17日至20日，中央红军主力从于都多个渡口南渡于都河，踏上战略转移征程。',
        quote: '从于都县城东门、南门、西门渡口和梓山山峰坝、罗坳孟口、靖石渔翁埠等渡口，先后南渡于都河',
        sourceId: 'S014',
        cardId: 46,
        question: '中央红军为什么要从于都出发开始长征？',
      },
      {
        id: 'ejie',
        name: '俄界',
        x: 33,
        y: 37,
        date: '1935年9月12日',
        year: 1935,
        detail: '1935年9月12日，中共中央在甘肃迭部县俄界村召开政治局扩大会议，决定将中央红军等合编为陕甘支队。',
        quote: '抵达甘肃省迭部县俄界村（今高吉村）。12日，中央政治局召开扩大会议（即俄界会议）',
        sourceId: 'S018',
        cardId: 72,
        question: '俄界会议作出了什么重要决定？',
      },
      {
        id: 'bangluo',
        name: '榜罗镇',
        x: 40,
        y: 43,
        date: '1935年9月27日',
        year: 1935,
        detail: '1935年9月27日，中共中央在甘肃通渭县榜罗镇召开政治局常委会会议，确定将落脚点放在陕北。',
        quote: '中共中央带领陕甘支队抵达通渭县榜罗镇。当日，张闻天主持了中央政治局常委会会议（即榜罗镇会议）',
        sourceId: 'S018',
        cardId: 74,
        question: '榜罗镇会议确定了什么战略方针？',
      },
      {
        id: 'wuqi',
        name: '吴起镇',
        x: 47,
        y: 34,
        date: '1935年10月22日',
        year: 1935,
        detail: '1935年10月22日，中共中央在陕西吴起镇举行政治局会议，宣告中央红军主力长征胜利结束。',
        quote: '22日，中共中央在吴起镇举行政治局会议',
        sourceId: 'S018',
        cardId: 75,
        question: '吴起镇会议的历史意义是什么？',
      },
      {
        id: 'huining',
        name: '会宁',
        x: 44,
        y: 32,
        date: '1936年10月9日',
        year: 1936,
        detail: '红一、红四方面军在甘肃会宁胜利会师。',
        quote: '1936年10月9日，红一、红四方面军于甘肃会宁胜利会师',
        sourceId: 'S020',
        cardId: 85,
        question: '会宁会师标志着什么？',
      },
    ],
  },
  {
    id: 'red25',
    name: '红二十五军长征',
    era: 'longmarch',
    colorToken: '--dm-amber',
    stops: [
      {
        id: 'hejiachong',
        name: '何家冲',
        x: 63,
        y: 60,
        date: '1934年11月16日',
        year: 1934,
        detail: '1934年11月16日，红二十五军在罗山县何家冲集结，发布宣言，正式启程长征。',
        quote: '在罗山县何家冲的银杏树下集结列阵',
        sourceId: 'S016',
        cardId: 59,
        question: '红二十五军长征的出发点在哪里？',
      },
      {
        id: 'dushu',
        name: '独树镇',
        x: 62,
        y: 53,
        date: '1934年11月26日',
        year: 1934,
        detail: '1934年11月26日，红二十五军在方城县独树镇遭遇围堵，吴焕先、徐海东率部突围。',
        quote: '部队在方城县独树镇遭遇国民党重兵围堵',
        sourceId: 'S016',
        cardId: 60,
        question: '独树镇战斗的经过是怎样的？',
      },
      {
        id: 'longjuzhai',
        name: '龙驹寨',
        x: 56,
        y: 51,
        date: '1935年5月9日',
        year: 1935,
        detail: '省委书记，身患肺病，1935年5月在龙驹寨病逝，年仅32岁。',
        quote: '1935年5月9日，徐宝珊在龙驹寨（今丹凤县）病逝',
        sourceId: 'S016',
        cardId: 62,
        question: '徐宝珊在龙驹寨发生了什么？',
      },
      {
        id: 'sipo',
        name: '泾川四坡村',
        x: 54,
        y: 44,
        date: '1935年8月',
        year: 1935,
        detail: '鄂豫皖苏区和红四方面军主要创始人，红二十五军军长、政委，1935年在甘肃泾川牺牲。',
        quote: '部队行至甘肃省泾川县四坡村汭河渡口时',
        sourceId: 'S016',
        cardId: 58,
        question: '吴焕先在泾川四坡村发生了什么？',
      },
      {
        id: 'xinglong',
        name: '兴隆镇',
        x: 40,
        y: 48,
        date: '1935年8月15日',
        year: 1935,
        detail: '1935年8月15日，红二十五军到达宁夏西吉兴隆镇、单家集一带休整并发动群众。',
        quote: '到达宁夏西吉的兴隆镇、单家集一带',
        sourceId: 'S015',
        cardId: 47,
        question: '红二十五军在宁夏兴隆镇开展了什么工作？',
      },
      {
        id: 'yongping',
        name: '永坪镇',
        x: 52,
        y: 33,
        date: '1935年9月15日',
        year: 1935,
        detail: '1935年9月15日，红二十五军抵达陕西省延川县永坪镇，与陕甘红军会师。',
        quote: '1935年9月15日，历经10个月的浴血奋战，红二十五军冲破千难万险，顺利抵达陕西省延川县永坪镇',
        sourceId: 'S016',
        cardId: 63,
        question: '红二十五军抵达永坪镇的意义是什么？',
      },
    ],
  },
]

/** 不在行军轨迹上的独立红色地标，按阶段着色，同样可点击回链出处。 */
export const RED_SITES: MapSite[] = [
  {
    id: 'chongqing',
    name: '重庆',
    x: 55,
    y: 62,
    era: 'civilwar',
    date: '1946年1月10日至31日',
    detail: '1946年1月10日至31日，政治协商会议在重庆召开，通过五项协议。',
    quote: '政治协商会议在重庆召开',
    sourceId: 'S013',
    cardId: 30,
    question: '1946年重庆政治协商会议通过了什么协议？',
  },
  {
    id: 'zhangjiakou',
    name: '张家口',
    x: 40,
    y: 34,
    era: 'civilwar',
    date: '1946年10月11日',
    detail: '1946年10月11日，国民党军队攻占张家口。',
    quote: '国民党军队攻占张家口',
    sourceId: 'S013',
    cardId: 34,
    question: '国民党军队攻占张家口意味着什么？',
  },
  {
    id: 'yanan',
    name: '延安',
    x: 51,
    y: 28,
    era: 'resistance',
    date: '1939年10月',
    detail: '中共中央于1939年10月创办党内理论刊物《共产党人》，毛泽东撰写发刊词。',
    quote: '10月4日，毛泽东在陕西延安为该刊撰写8000余字的发刊词',
    sourceId: 'S017',
    cardId: 64,
    question: '毛泽东在延安为《共产党人》撰写了什么？',
  },
  {
    id: 'kunming',
    name: '昆明',
    x: 42,
    y: 72,
    era: 'civilwar',
    date: '1946年7月',
    detail: '1946年7月，李公朴、闻一多在云南昆明相继遇害。',
    quote: '李公朴、闻一多在云南昆明相继遇害',
    sourceId: 'S013',
    cardId: 131,
    question: '李闻惨案的经过是怎样的？',
  },
  {
    id: 'nanjing',
    name: '南京梅园新村',
    x: 66,
    y: 57,
    era: 'civilwar',
    date: '1946年5月3日',
    detail: '1946年5月3日，周恩来率中共代表团由重庆飞抵南京，进驻梅园新村。',
    quote: '1946年5月3日，周恩来率中共代表团由重庆飞抵南京',
    sourceId: 'S013',
    cardId: 26,
    question: '中共代表团进驻南京梅园新村的历史背景是什么？',
  },
  {
    id: 'chenzhou',
    name: '郴州',
    x: 62,
    y: 70,
    era: 'contemporary',
    date: '2026年10月19日',
    detail: '湖南省郴州市档案局、市档案馆联合启动红军长征档案数据库建设。',
    quote: '湖南省郴州市档案局、市档案馆于今年1月联合启动红军长征档案数据库建设',
    sourceId: 'S001',
    cardId: 1,
    question: '郴州的红军长征档案数据库收录了哪些档案？',
  },
]

export const ERA_LABELS: Record<Era, string> = {
  longmarch: '长征',
  resistance: '抗战',
  civilwar: '解放战争',
  contemporary: '当代',
}

/** 时间轴节点：按史实发生时间排序，全部逐字取自数据库。 */
export interface TimelineEvent {
  year: string
  dateRaw: string
  title: string
  detail: string
  quote: string
  sourceId: string
  cardId: number
  era: Era
}

export const RED_TIMELINE_EVENTS: TimelineEvent[] = [
  {
    year: '1927',
    dateRaw: '1927年',
    title: '三湾改编',
    detail: '毛泽东在三湾改编时立下新规。',
    quote: '1927年三湾改编时，毛泽东便为这支军队立下新规',
    sourceId: 'S020',
    cardId: 95,
    era: 'longmarch',
  },
  {
    year: '1929',
    dateRaw: '1929年',
    title: '古田会议决议',
    detail: '指出官兵之间只有职务分别，没有阶级分别。',
    quote: '1929年古田会议决议中指出',
    sourceId: 'S020',
    cardId: 96,
    era: 'longmarch',
  },
  {
    year: '1934',
    dateRaw: '1934年10月17日至20日',
    title: '中央红军南渡于都河',
    detail: '1934年10月17日至20日，中央红军主力从于都多个渡口南渡于都河，踏上战略转移征程。',
    quote: '从于都县城东门、南门、西门渡口和梓山山峰坝、罗坳孟口、靖石渔翁埠等渡口，先后南渡于都河',
    sourceId: 'S014',
    cardId: 46,
    era: 'longmarch',
  },
  {
    year: '1934',
    dateRaw: '1934年11月16日',
    title: '红二十五军启程长征',
    detail: '1934年11月16日，红二十五军在罗山县何家冲集结，发布宣言，正式启程长征。',
    quote: '在罗山县何家冲的银杏树下集结列阵',
    sourceId: 'S016',
    cardId: 59,
    era: 'longmarch',
  },
  {
    year: '1935',
    dateRaw: '1935年9月12日',
    title: '俄界会议',
    detail: '1935年9月12日，中共中央在甘肃迭部县俄界村召开政治局扩大会议，决定将中央红军等合编为陕甘支队。',
    quote: '抵达甘肃省迭部县俄界村（今高吉村）。12日，中央政治局召开扩大会议（即俄界会议）',
    sourceId: 'S018',
    cardId: 72,
    era: 'longmarch',
  },
  {
    year: '1935',
    dateRaw: '1935年9月15日',
    title: '红二十五军抵达陕北',
    detail: '1935年9月15日，红二十五军抵达陕西省延川县永坪镇，与陕甘红军会师。',
    quote: '1935年9月15日，历经10个月的浴血奋战，红二十五军冲破千难万险，顺利抵达陕西省延川县永坪镇',
    sourceId: 'S016',
    cardId: 63,
    era: 'longmarch',
  },
  {
    year: '1935',
    dateRaw: '1935年10月22日',
    title: '吴起镇会议',
    detail: '1935年10月22日，中共中央在陕西吴起镇举行政治局会议，宣告中央红军主力长征胜利结束。',
    quote: '22日，中共中央在吴起镇举行政治局会议',
    sourceId: 'S018',
    cardId: 75,
    era: 'longmarch',
  },
  {
    year: '1935',
    dateRaw: '1935年12月',
    title: '瓦窑堡会议',
    detail: '确立建立抗日民族统一战线的策略。',
    quote: '中共中央于1935年12月召开瓦窑堡会议',
    sourceId: 'S020',
    cardId: 99,
    era: 'resistance',
  },
  {
    year: '1936',
    dateRaw: '1936年8月5日',
    title: '发起《长征记》征稿',
    detail: '1936年8月5日，毛泽东与杨尚昆联名通电各部队发出征稿通知。',
    quote: '1936年8月5日，毛泽东与红军总政治部副主任杨尚昆联名通电各部队',
    sourceId: 'S019',
    cardId: 80,
    era: 'longmarch',
  },
  {
    year: '1936',
    dateRaw: '1936年10月9日',
    title: '会宁会师',
    detail: '红一、红四方面军在甘肃会宁胜利会师。',
    quote: '1936年10月9日，红一、红四方面军于甘肃会宁胜利会师',
    sourceId: 'S020',
    cardId: 85,
    era: 'longmarch',
  },
  {
    year: '1937',
    dateRaw: '1937年9月',
    title: '抗日民族统一战线正式形成',
    detail: '以国共合作为基础的抗日民族统一战线正式形成。',
    quote: '1937年9月，以国共合作为基础的抗日民族统一战线正式形成。',
    sourceId: 'S020',
    cardId: 105,
    era: 'resistance',
  },
  {
    year: '1939',
    dateRaw: '1939年10月',
    title: '创办《共产党人》',
    detail: '中共中央于1939年10月创办党内理论刊物《共产党人》，毛泽东撰写发刊词。',
    quote: '10月4日，毛泽东在陕西延安为该刊撰写8000余字的发刊词',
    sourceId: 'S017',
    cardId: 64,
    era: 'resistance',
  },
  {
    year: '1945',
    dateRaw: '1945年',
    title: '抗日战争伟大胜利',
    detail: '中国人民抗日战争暨世界反法西斯战争的伟大胜利。',
    quote: '最终在1945年中国人民抗日战争暨世界反法西斯战争的伟大胜利中成为现实。',
    sourceId: 'S020',
    cardId: 106,
    era: 'resistance',
  },
  {
    year: '1946',
    dateRaw: '1946年1月7日',
    title: '成立三人会议',
    detail: '1946年1月7日，国民党、共产党、美国三方代表组成“三人会议”。',
    quote: '1946年1月7日，由国民党政府代表张群、共产党代表周恩来、美国政府代表马歇尔组成“三人会议”',
    sourceId: 'S013',
    cardId: 28,
    era: 'civilwar',
  },
  {
    year: '1946',
    dateRaw: '1946年1月10日至31日',
    title: '政治协商会议在重庆召开',
    detail: '1946年1月10日至31日，政治协商会议在重庆召开，通过五项协议。',
    quote: '政治协商会议在重庆召开',
    sourceId: 'S013',
    cardId: 30,
    era: 'civilwar',
  },
  {
    year: '1946',
    dateRaw: '1946年5月3日',
    title: '中共代表团进驻梅园新村',
    detail: '1946年5月3日，周恩来率中共代表团由重庆飞抵南京，进驻梅园新村。',
    quote: '1946年5月3日，周恩来率中共代表团由重庆飞抵南京',
    sourceId: 'S013',
    cardId: 26,
    era: 'civilwar',
  },
]
