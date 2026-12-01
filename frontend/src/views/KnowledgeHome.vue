<script setup lang="ts">
// 知识首页 —— 可溯源的数字档案：编辑式排版（衬线大标题 + 等宽编号 + 细线分隔 + 引文 pull quote）。
// 设计依据：ui-ux-pro-max → Minimalism & Swiss Style + editorial-grid-magazine
// （排版层级即设计、单一朱砂强调色、细线分隔、衬线引文、等宽元数据、拒绝装饰堆砌）。
// 数据全部来自 GET /api/knowledge（实时查 redtrace.db）；浏览/筛选/检索为主，问答退到右下角辅助入口。
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { askApiStream, getKnowledge } from '../api/client'
import type { AnswerModel, CitationModel } from '../api/model'
import type { components } from '../api/types'
import { stageNarration } from '../lib/ask-stages'
import { askPending, askPrefill, askRequestId } from '../lib/ask-bridge'
import { AskAutoFollow } from '../lib/ask-auto-follow'
import RefusalNotice from '../components/RefusalNotice.vue'
import MarkdownAnswer from '../components/MarkdownAnswer.vue'
import {
  VIEW_LABELS, VIEW_MODES, buildGraph, displayTypeLabel, eventDateLabel,
  datedEntries, groupByProvince, groupByYear, provincePoints, typeForView, type ViewMode,
} from '../lib/knowledge-views'

type KnowledgeOut = components['schemas']['KnowledgeOut']
type KnowledgeItem = components['schemas']['KnowledgeItemOut']

/** 同一来源被多句引用时合并成一项，编号全部保留（[1][6]），折叠列表不再重复刷屏。 */
function groupSources(citations: CitationModel[]): Array<{ source: CitationModel['source']; indexes: number[] }> {
  const groups = new Map<string, { source: CitationModel['source']; indexes: number[] }>()
  for (const c of citations) {
    const key = c.source.sourceId || c.source.title
    const existing = groups.get(key)
    if (existing) existing.indexes.push(c.index)
    else groups.set(key, { source: c.source, indexes: [c.index] })
  }
  // 同一编号可能来自多句引用；编号也去重并升序，避免出现 [6][6][6] 这种噪音。
  return [...groups.values()].map((g) => ({
    source: g.source,
    indexes: [...new Set(g.indexes)].sort((a, b) => a - b),
  }))
}

const data = ref<KnowledgeOut | null>(null)
const items = ref<KnowledgeItem[]>([])
const loading = ref(true)
/** 刷新中：已有内容时保留旧列表并整体降低透明度，避免筛选切换时列表清空闪白 */
const isRefreshing = ref(false)
const loadingMore = ref(false)
const hasMore = ref(true)
const error = ref<string | null>(null)
const sentinel = ref<HTMLElement | null>(null)
const PAGE_SIZE = 24
let observer: IntersectionObserver | null = null
const searchInput = ref('')
const query = ref('')
const activeType = ref<string | null>(null)
/** 当前视图：方案 B 的六种看法。类型筛选与视图双向联动，保证卡片与模板匹配。 */
const view = ref<ViewMode>('ledger')
/** 点视图按钮 → 联动到对应类型筛选（双向映射互逆，不让人物模板套事件卡）。 */
function chooseView(mode: ViewMode): void {
  view.value = mode
  activeType.value = typeForView(mode)
}
/**
 * 目录视图按时间严格升序：有日期的按 datedEntries 的 key 排，无日期的置末尾。
 * 数据库里约 78% 事实没有 time_start，编年类列表出现乱序会直接损害权威感，
 * 故展示层统一按卡片名解析出的日期排序（与年表共用 dateParts 口径）。
 */
const displayItems = computed<KnowledgeItem[]>(() => {
  if (view.value !== 'ledger') return items.value
  const keys = new Map(datedEntries(items.value).map((row) => [row.item.cardId, row.key]))
  const undated = Number.MAX_SAFE_INTEGER
  return [...items.value].sort((a, b) => {
    const ka = keys.get(a.cardId) ?? undated
    const kb = keys.get(b.cardId) ?? undated
    return ka - kb || a.cardId - b.cardId
  })
})
/** 时间轴视图的年份分组。 */
const groupedByYear = computed(() => groupByYear(items.value))
/** 地图视图（无坐标降级）的省份分组。 */
const groupedByProvince = computed(() => groupByProvince(items.value))
/** 地理分布点阵：用省份中心点示意，圆点大小表示条目数，未标注地域单独计数。 */
const geoPoints = computed(() => provincePoints(items.value))
/** 精神图谱视图的图数据：来自卡片的真实事实三元组。 */
const graph = computed(() => buildGraph(items.value))
/** 年表行：所有带日期的条目按时间升序，图形（时间轴）与表格（年表）共用同一套日期口径。 */
const chronicleRows = computed(() => datedEntries(items.value))
/**
 * 图节点在 SVG 里的坐标：按事实里的角色分列——主体在左、取值在右，
 * 同一实体在主体位与取值位各出现一次（二分图），保证每条连线都从左画到右。
 */
const graphLayout = computed(() => {
  const { edges } = graph.value
  const Y_GAP = 42
  const pos = new Map<string, { x: number; y: number }>()
  const placed: { id: string; label: string; x: number; y: number; kind: 'left' | 'right' }[] = []
  const leftLabels = [...new Set(edges.map((e) => e.source))]
  const rightLabels = [...new Set(edges.map((e) => e.target))]
  leftLabels.forEach((label, i) => {
    const id = `L:${label}`
    const y = 40 + i * Y_GAP
    pos.set(id, { x: 120, y })
    placed.push({ id, label, x: 120, y, kind: 'left' })
  })
  rightLabels.forEach((label, i) => {
    const id = `R:${label}`
    const y = 40 + i * Y_GAP
    pos.set(id, { x: 620, y })
    placed.push({ id, label, x: 620, y, kind: 'right' })
  })
  const height = Math.max(leftLabels.length, rightLabels.length, 1) * Y_GAP + 40
  return {
    nodes: placed, edges, pos, height,
    lines: edges.map((e) => {
      const a = pos.get(`L:${e.source}`)
      const b = pos.get(`R:${e.target}`)
      return a && b ? { ...e, x1: a.x, y1: a.y, x2: b.x, y2: b.y } : null
    }).filter((l): l is NonNullable<typeof l> => l !== null),
  }
})
/** 检索台输入框：支持「/」全局聚焦，减少从浏览切到检索的鼠标往返。 */
const searchInputEl = ref<HTMLInputElement | null>(null)

async function load(reset = true): Promise<void> {
  if (reset) {
    // 首次加载才显示整页占位；已有内容时保留旧列表，只让它淡化，切换过程不闪白
    if (items.value.length) isRefreshing.value = true
    else loading.value = true
    hasMore.value = true
  } else {
    loadingMore.value = true
  }
  error.value = null
  // 年表汇总跨类型日期、地图要画全国分布：这两种视图一次取满上限，不能只看第一页
  const limit = view.value === 'chronicle' || view.value === 'atlas' ? 200 : PAGE_SIZE
  try {
    const res = await getKnowledge({
      q: query.value || undefined,
      type: activeType.value || undefined,
      limit,
      offset: reset ? 0 : items.value.length,
    })
    data.value = res
    items.value = reset ? res.items : [...items.value, ...res.items]
    hasMore.value = res.items.length === limit
    // 地图/年表要的是全量，接口单页上限 200：未取完就自动续页，不让分布图只画第一页
    if (hasMore.value && (view.value === 'atlas' || view.value === 'chronicle')) {
      await load(false)
    }
  } catch {
    error.value = '知识库暂时不可用，请稍后重试'
  } finally {
    loading.value = false
    isRefreshing.value = false
    loadingMore.value = false
    void nextTick(() => { setupObserver(); fitTitles() })
  }
}

function loadMore(): void {
  if (hasMore.value && !loading.value && !isRefreshing.value && !loadingMore.value && !error.value) void load(false)
}

/** 滚动哨兵进入视口前 400px 即预取下一页；不支持观察器时保留「加载更多」按钮兜底。 */
function setupObserver(): void {
  observer?.disconnect()
  if (typeof IntersectionObserver === 'undefined' || !sentinel.value) return
  observer = new IntersectionObserver(
    (entries) => { if (entries[0]?.isIntersecting) loadMore() },
    { rootMargin: '400px' },
  )
  observer.observe(sentinel.value)
}

function isEditableTarget(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null
  if (!el) return false
  return el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable
}
function onKeydown(e: KeyboardEvent): void {
  // 「/」聚焦检索台：与浏览器/搜索框原生输入不冲突（可编辑元素内不拦截）。
  if (e.key === '/' && !isEditableTarget(e.target)) {
    e.preventDefault()
    searchInputEl.value?.focus()
    return
  }
  if (e.key !== 'Escape') return
  // 详情优先：两个抽屉互斥，理论上不会同时开；这里仍以最上层为准逐层关闭。
  if (detailOpen.value) closeDetail()
  else if (askOpen.value) closeAsk()
}
/** 遮罩只负责视觉：pointer-events:none 让点击穿透到下面的浏览栏。
 *  「点击外部关闭」改由文档级监听决定；抽屉内部、浏览方式切换和顶栏提问入口都不算外部。 */
function onDocumentClick(e: MouseEvent): void {
  if (!askOpen.value && !detailOpen.value) return
  const target = e.target as HTMLElement | null
  if (!target) return
  if (target.closest('.ask-drawer') || target.closest('.detail-drawer')) return
  if (target.closest('.view-bar') || target.closest('.header-ask')) return
  if (detailOpen.value) closeDetail()
  else closeAsk()
}
onMounted(() => {
  void load()
  onViewportResize()
  window.addEventListener('keydown', onKeydown)
  window.addEventListener('resize', onViewportResize)
  // 捕获阶段：在卡片/按钮自己的 handler 之前判断。冒泡阶段会把「刚点开的详情」
  // 当成外部点击而立刻关掉——用户点条目就打不开详情了。
  document.addEventListener('click', onDocumentClick, true)
  // 请求若发生在页面挂载之前（顶栏/首页跳来，Transition 延迟挂载），watch 收不到 id 变化，
  // 挂载完成后由 pending 标记补上。放在这里而非 setup 顶层，避免提前访问尚未初始化的抽屉状态。
  if (askPending.value) {
    askPending.value = false
    consumeAskRequest()
  }
})
onUnmounted(() => {
  askFollow.detach()
  observer?.disconnect()
  observer = null
  window.removeEventListener('keydown', onKeydown)
  window.removeEventListener('resize', onViewportResize)
  document.removeEventListener('click', onDocumentClick, true)
  // 兜底清理抽屉标记，避免组件销毁后 body 停留在打开状态
  if (typeof document !== 'undefined') {
    document.body.classList.remove('drawer-open')
  }
})
watch([query, activeType, view], () => { void load() })

function doSearch(): void {
  query.value = searchInput.value.trim()
}
function clearSearch(): void {
  searchInput.value = ''
  query.value = ''
}
// ── 问答：检索条上的辅助入口，面板从右侧推入、主内容同步缩放让位 ──────
const askOpen = ref(false)
const askInput = ref('')
/** 对话消息：用户问题与知识库回答都以气泡呈现，发送后输入框立即清空。 */
type AskMessage = {
  id: number
  role: 'user' | 'assistant'
  text: string
  /** 当前阶段的叙事文案（仅生成中显示；答案/delta 到达后让位） */
  stage?: string
  answer?: AnswerModel
}
const askMessages = ref<AskMessage[]>([])
let askSeq = 0
const askLoading = ref(false)
const askError = ref<string | null>(null)

const drawerInput = ref<HTMLInputElement | null>(null)
/** 对话区滚动容器与自动跟随：回答增长时跟住最新内容，用户上滑看历史时让位。 */
const askBody = ref<HTMLElement | null>(null)
const askFollow = new AskAutoFollow()

// 面板宽度：可在 [320px, 视口宽度 40%] 间调整。拖拽、键盘、按钮共用同一套 clamp。
// 依据 ui-ux-pro-max：WCAG 2.2「Dragging Movements」要求拖拽必须有单指针与键盘替代。
const ASK_MIN_WIDTH = 320
function maxAskWidth(): number {
  return Math.max(ASK_MIN_WIDTH, Math.round(window.innerWidth * 0.4))
}
function minAskWidth(): number {
  return Math.min(ASK_MIN_WIDTH, maxAskWidth())
}
/** 每次打开都取可调范围中点，而不是一打开就占满上限或停留在上次拖动的宽度 */
function defaultAskWidth(): number {
  if (typeof window === 'undefined') return 480
  return Math.round((minAskWidth() + maxAskWidth()) / 2)
}
const askWidth = ref(defaultAskWidth())
const askResizing = ref(false)
let dragStartX = 0
let dragStartWidth = 0

function clampAskWidth(w: number): number {
  return Math.min(maxAskWidth(), Math.max(minAskWidth(), Math.round(w)))
}
// 详情与问答共用同一套面板宽度：两种抽屉弹出的尺寸完全一致
const panelStyle = computed(() => ({ '--ask-panel-width': `${askWidth.value}px` }))

/** 三列窄卡里，长标题按实际可用宽度收缩字号：既不换行，也不截断文字。 */
function fitTitles(): void {
  if (typeof document === 'undefined') return
  document.querySelectorAll<HTMLElement>('.record-name').forEach((el) => {
    el.style.fontSize = ''
    let size = parseFloat(getComputedStyle(el).fontSize) || 18
    while (el.scrollWidth > el.clientWidth && size > 12) {
      size -= 1
      el.style.fontSize = `${size}px`
    }
  })
}
function onViewportResize(): void {
  askWidth.value = clampAskWidth(askWidth.value)
  fitTitles()
}
function onResizeStart(e: PointerEvent): void {
  e.preventDefault()
  askResizing.value = true
  dragStartX = e.clientX
  dragStartWidth = askWidth.value
  ;(e.currentTarget as HTMLElement).setPointerCapture?.(e.pointerId)
}
function onResizeMove(e: PointerEvent): void {
  if (!askResizing.value) return
  // 手柄在面板左缘：向左拖（clientX 变小）→ 面板变宽
  askWidth.value = clampAskWidth(dragStartWidth + dragStartX - e.clientX)
}
function onResizeEnd(e: PointerEvent): void {
  if (!askResizing.value) return
  askResizing.value = false
  ;(e.currentTarget as HTMLElement).releasePointerCapture?.(e.pointerId)
}
function onResizeKey(e: KeyboardEvent): void {
  const step = 40
  let next = askWidth.value
  if (e.key === 'ArrowLeft' || e.key === 'ArrowUp') next += step
  else if (e.key === 'ArrowRight' || e.key === 'ArrowDown') next -= step
  else if (e.key === 'Home') next = maxAskWidth()
  else if (e.key === 'End') next = minAskWidth()
  else return
  e.preventDefault()
  askWidth.value = clampAskWidth(next)
}
function openAsk(): void {
  // 与详情抽屉互斥：打开问答时先收起详情，避免两个面板叠在一起。
  if (detailOpen.value) {
    detailOpen.value = false
    detailItem.value = null
  }
  askInput.value = ''
  askMessages.value = []
  askError.value = null
  // 每次弹出都回到可调范围中点，不延续上次拖动后的宽度。
  askWidth.value = defaultAskWidth()
  askOpen.value = true
  // 面板挂载完成后把焦点交给输入框，关闭时再把焦点还给触发按钮（键盘可达）。
  void nextTick(() => {
    drawerInput.value?.focus()
    askFollow.attach(askBody.value)
    askFollow.reset()
  })
}

function closeAsk(): void {
  if (!askOpen.value) return
  askOpen.value = false
  askFollow.detach()
}

// 顶栏「AI 提问」通过桥接请求展开本页抽屉；每个实例记录自己的起点，避免跨页/测试间状态串扰
let lastAskRequestId = askRequestId.value
function consumeAskRequest(): void {
  if (askOpen.value) return
  openAsk()
  const question = askPrefill.value.trim()
  if (question) {
    askInput.value = question
    void doAsk(question)
  }
}
watch(askRequestId, (id) => {
  if (id === lastAskRequestId) return
  lastAskRequestId = id
  askPending.value = false
  consumeAskRequest()
})
async function doAsk(q?: string): Promise<void> {
  const question = (q ?? askInput.value).trim()
  if (!question) return
  // 发送即从输入框移除，转为对话区里的用户气泡（同聊天界面）
  askInput.value = ''
  askMessages.value.push({ id: ++askSeq, role: 'user', text: question })
  // 新一轮提问：清除上次「用户已接管」的状态，重新跟住新回答。
  askFollow.reset()
  // 先建一条空的 assistant 气泡：delta 一到就把已校验句子流式填进去，result 再补齐引用。
  const replyId = ++askSeq
  askMessages.value.push({ id: replyId, role: 'assistant', text: '' })
  askLoading.value = true
  askError.value = null
  try {
    const answer = await askApiStream(question, (event) => {
      const msg = askMessages.value.find((m) => m.id === replyId)
      if (!msg) return
      if (event.type === 'stage') {
        // 后端每个真实处理阶段推一句叙事文案；答案句子到达后清掉，让位给答案。
        msg.stage = stageNarration(event.stage.key)
      } else if (event.type === 'delta') {
        // 后端只推送通过三层校验的句子；直接逐句累积显示，不做逐字动画。
        msg.text += event.text
        msg.stage = undefined
        void nextTick(() => askFollow.follow())
      }
    })
    const msg = askMessages.value.find((m) => m.id === replyId)
    if (msg) {
      msg.text = answer.answer
      msg.answer = answer
      msg.stage = undefined
      void nextTick(() => askFollow.follow())
    }
  } catch {
    // 失败时移除空气泡，错误以独立提示呈现，不留一条空白回答。
    askMessages.value = askMessages.value.filter((m) => m.id !== replyId)
    askError.value = '问答工具暂时不可用，请稍后重试'
  } finally {
    askLoading.value = false
  }
}

function locateSource(sourceTitle: string): void {
  // 用来源标题定位而非内部编号：后端 knowledge 检索支持 s.title LIKE，
  // 这样编号不会在搜索框与结果标题里再次暴露给用户（ux Content 规范）。
  searchInput.value = sourceTitle
  query.value = sourceTitle
  activeType.value = null
  view.value = 'ledger'
  closeAsk()
}

function citeOf(index: number, answer: AnswerModel | null): AnswerModel['citations'][number] | null {
  return answer?.citations.find((c) => c.index === index) ?? null
}

function locatorText(raw: string): string {
  try {
    const loc = JSON.parse(raw) as {
      page?: number | null
      paragraph?: number | null
      heading_path?: string[] | null
    }
    const parts: string[] = []
    if (loc.page != null) parts.push(`第 ${loc.page} 页`)
    if (loc.paragraph != null) parts.push(`第 ${loc.paragraph} 段`)
    if (loc.heading_path?.length) parts.push(loc.heading_path.join(' · '))
    return parts.length ? parts.join(' · ') : '出处详见来源'
  } catch {
    return raw
  }
}

// ── 条目详情：列表只给概览，点击后右侧滑出详情抽屉（复用问答抽屉的交互骨架）──
const detailOpen = ref(false)
const detailItem = ref<KnowledgeItem | null>(null)
const detailCloseBtn = ref<HTMLButtonElement | null>(null)
const detailBody = ref<HTMLElement | null>(null)
/** 触发详情的概览元素：关闭抽屉后把焦点还给它，保证键盘可达。 */
let detailTrigger: HTMLElement | null = null

function openDetail(item: KnowledgeItem, e: Event): void {
  if (askOpen.value) closeAsk()
  detailItem.value = item
  detailTrigger = (e.currentTarget as HTMLElement) ?? null
  detailOpen.value = true
  void nextTick(() => detailCloseBtn.value?.focus())
}
/** 节点文案是否为当前批次里某张卡片的名称（卡片节点高亮）。 */
function isCardNode(label: string): boolean {
  return items.value.some((it) => stripTitleDate(it.name) === label)
}
/** 图谱节点点击：卡片节点直接开详情；取值节点沿关联边找到来源卡片再开。 */
function openGraphNode(node: { id: string; kind: 'card' | 'value' }): void {
  if (node.kind === 'card') {
    const item = items.value.find((it) => stripTitleDate(it.name) === node.id)
    if (item) openDetail(item, { currentTarget: null } as unknown as Event)
    return
  }
  const edge = graph.value.edges.find((e) => e.target === node.id || e.source === node.id)
  const item = items.value.find((it) => it.cardId === edge?.cardId)
  if (item) openDetail(item, { currentTarget: null } as unknown as Event)
}
function closeDetail(): void {
  if (!detailOpen.value) return
  detailOpen.value = false
  void nextTick(() => detailTrigger?.focus())
}
/** 详情里的「就此事提问」：收起详情、打开问答并预填问题，用户仍可改后再发。 */
function askAboutDetail(): void {
  const name = detailItem.value?.name ?? ''
  closeDetail()
  openAsk()
  askInput.value = `请介绍「${name}」`
}

/** 相关条目：同来源或同主体的其他卡片；详情里可连续浏览，不必关掉抽屉回列表。 */
const relatedItems = computed<KnowledgeItem[]>(() => {
  const cur = detailItem.value
  if (!cur) return []
  const subjects = new Set(cur.facts.map((f) => f.subject))
  return items.value
    .filter((it) =>
      it.cardId !== cur.cardId &&
      (it.source.sourceId === cur.source.sourceId ||
        it.source.publisher === cur.source.publisher ||
        it.facts.some((f) => subjects.has(f.subject))),
    )
    .slice(0, 4)
})
function switchDetail(item: KnowledgeItem): void {
  detailItem.value = item
  void nextTick(() => { if (detailBody.value) detailBody.value.scrollTop = 0 })
}

/** 概览做概要：按完整句子提取（至少主题句），不切半句、不补省略号；全文留在详情。 */
function previewText(text: string, max = 140): string {
  const clean = text.replace(/\s+/g, ' ').trim()
  const sentences = clean.split(/(?<=[。！？；])/).filter(Boolean)
  if (!sentences.length) return clean
  let out = sentences[0]
  for (const s of sentences.slice(1)) {
    if (out.length + s.length > max) break
    out += s
  }
  return out
}

/**
 * 目录行摘要：按完整句截到约两行（约 88 字），不放宽到断句；
 * 同时告诉模板是否还有后文，以便给出「展开/收起」原位切换。
 */
function summaryPreview(text: string, max = 88): { text: string; more: boolean } {
  const preview = previewText(text, max)
  return { text: preview, more: preview.length < text.replace(/\s+/g, ' ').trim().length }
}
/** 展开态：只记录被展开的 cardId，收起后回到句末截断的预览。 */
const expandedIds = ref<Set<number>>(new Set())
function isExpanded(id: number): boolean { return expandedIds.value.has(id) }
function toggleExpand(id: number): void {
  const next = new Set(expandedIds.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  expandedIds.value = next
}

/** 日期在摘要里已经写明：标题只去掉末尾的时间括号，保留「二七惨案」这类补充名。 */
function stripTitleDate(name: string): string {
  return name.replace(/（([^）]*)）$/, (whole, inner: string) => {
    if (!/\d/.test(inner)) return whole
    const before = inner.split(/[，,]/)[0]?.trim() ?? ''
    return before && !/\d/.test(before) ? `（${before}）` : ''
  })
}

/** 图谱取值节点只取第一句短语，完整三元组留在 SVG title 与详情抽屉里。 */
function shortGraphLabel(text: string): string {
  const clean = text.trim()
  const phrase = clean.split(/[，,。；;：:\n]/)[0]?.trim() || clean
  return phrase.length > 16 ? `${phrase.slice(0, 15)}…` : phrase
}

/** 目录卡片的类型眉标：侧栏删除后，类型必须在卡片自己身上可见。 */
function entryKind(item: KnowledgeItem): string {
  const date = eventDateLabel(item.name, item.facts)
  return `${displayTypeLabel(item.typeLabel)}${date === '未标注时间' ? '' : ` · ${date}`}`
}

// ── 人物头像 ──────────────────────────────────────────────────────────
// 只映射经过来源核验的头像；缺失者显示占位，绝不拿不确定图片填充。
// 依据 ui-ux-pro-max：描述性 alt + loading="lazy" + 固定宽高防 CLS；
// 头像默认灰度、hover 恢复彩色（240ms），reduced-motion 下由 CSS 统一降级。
const portraitModules = import.meta.glob('../assets/portraits/*.jpg', {
  eager: true,
  query: '?url',
  import: 'default',
}) as Record<string, string>
const portraitMap: Record<string, string> = {}
for (const [path, url] of Object.entries(portraitModules)) {
  const file = path.split('/').pop() ?? ''
  portraitMap[file.replace(/_方形头像\.jpg$/, '')] = url
}
/** 卡片标题与头像文件名不完全一致时的少量别名（如「朱德总司令」→「朱德」）。 */
const PORTRAIT_ALIASES: Record<string, string> = { 朱德总司令: '朱德' }
function portraitUrl(item: KnowledgeItem): string | null {
  const raw = stripTitleDate(item.name)
  return portraitMap[PORTRAIT_ALIASES[raw] ?? raw] ?? null
}
/** 从卡片标题末尾括号里取出生卒/年份，作为人物卡副标题。 */
function lifeSpan(name: string): string {
  const matches = name.match(/（([^）]*)）/g)
  if (!matches?.length) return ''
  const last = matches[matches.length - 1].slice(1, -1)
  return /\d/.test(last) ? last : ''
}

// 展示层去重：导入档案的 summary / value / quote 大量为同一段原文（实测 505 条），
// 逐字并排会重复三次。比较时忽略空白与标点差异，避免数据微小出入导致去重失效。
function sameText(a: string, b: string): boolean {
  const norm = (s: string) => s.replace(/\s+/g, '').replace(/[，。、；：""''（）()]/g, '')
  return norm(a) === norm(b)
}
/** 摘要与任一事实引文同文时不再单独展示摘要，引文块（带出处定位）作为唯一正文 */
function summaryIsRedundant(item: KnowledgeItem): boolean {
  return item.facts.some((f) => sameText(item.summary, f.quote))
}
/** 事实取值与引文同文时不再重复 display，只保留谓词 + 引文 */
function valueIsRedundant(fact: KnowledgeItem['facts'][number]): boolean {
  return sameText(fact.value, fact.quote)
}

/** 抽屉打开时背景知识库仍可滚动：只标记状态，不再锁 body。
 *  抽屉内部滚动用 .drawer-body 的 overscroll-behavior 隔离，避免滚到底带动背景。 */
watch([askOpen, detailOpen], ([ask, detail]) => {
  if (typeof document === 'undefined') return
  document.body.classList.toggle('drawer-open', ask || detail)
})
</script>

<template>
  <section
    class="archive"
    :class="{ 'is-resizing': askResizing }"
    :style="panelStyle"
    aria-labelledby="explore-title"
  >
    <!-- 主内容舞台：抽屉打开时整体缩放并让出右侧空间，而非被面板盖住 -->
    <div class="page-body" :class="{ 'is-pushed': askOpen || detailOpen }">
    <!-- 页面直接进入浏览与检索：主标题只保留给无障碍，视觉焦点是内容区顶部的搜索框 -->
    <h1 id="explore-title" class="visually-hidden">红色文化知识库</h1>

    <!-- 只在首次无数据时用整页占位；检索/视图切换保留旧列表与工具条，避免卸载重建造成闪动 -->
    <div v-if="loading && !data" class="notice" role="status">正在载入知识库…</div>
    <div v-else-if="error && !data" class="notice error" role="alert">{{ error }}</div>

    <template v-if="data">
      <p v-if="error" class="notice error" role="alert">{{ error }}</p>
      <!-- 两层导航：第一行是全站顶栏（App.vue），这里是本栏目工具条。
           搜索独占一行靠右；视图切换另起一行，用下划线选中态与全站导航统一。 -->
      <div class="archive-stage">
        <div class="stage-toolbar">
          <form class="search-bar" @submit.prevent="doSearch">
            <label class="visually-hidden" for="knowledge-search">搜索知识库</label>
            <svg class="search-icon" viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
              <circle cx="11" cy="11" r="7" />
              <path d="m20 20-3.5-3.5" />
            </svg>
            <input
              id="knowledge-search"
              ref="searchInputEl"
              v-model="searchInput"
              type="search"
              placeholder="搜索知识库"
              autocomplete="off"
            />
            <button type="submit" class="search-btn">搜索</button>
            <button v-if="query" type="button" class="clear-btn" @click="clearSearch">清除</button>
          </form>
          <div class="view-bar">
            <span class="view-bar-label" aria-hidden="true">浏览方式</span>
            <div class="view-switch" role="group" aria-label="展示视图">
              <button
                v-for="mode in VIEW_MODES"
                :key="mode"
                type="button"
                class="view-btn"
                :class="{ active: view === mode }"
                :aria-pressed="view === mode"
                @click="chooseView(mode)"
              >{{ VIEW_LABELS[mode] }}</button>
            </div>
          </div>
        </div>

        <div class="results">
          <!-- 档案目录：时间轴驱动的统一列表行，编号 01 起全程可见；整块可点开详情 -->
          <ol v-if="items.length && view === 'ledger'" class="ledger" :class="{ 'is-refreshing': isRefreshing }">
        <li
          v-for="(item, index) in displayItems"
          :key="item.cardId"
          class="record record-row"
          :style="{ '--i': index % PAGE_SIZE }"
        >
          <!-- 人物卡：编辑式档案版式（左头像 + 右身份），与普通资料条目明显区分 -->
          <div
            v-if="item.type === 'person'"
            class="record-body record-overview person-card"
            role="button"
            tabindex="0"
            :aria-label="`查看「${stripTitleDate(item.name)}」详情`"
            @click="openDetail(item, $event)"
            @keydown.enter.prevent="openDetail(item, $event)"
            @keydown.space.prevent="openDetail(item, $event)"
          >
            <span class="record-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
            <div class="person-head">
              <div class="person-portrait">
                <img
                  v-if="portraitUrl(item)"
                  :src="portraitUrl(item)!"
                  :alt="`${stripTitleDate(item.name)}头像`"
                  width="76"
                  height="96"
                  loading="lazy"
                  decoding="async"
                />
                <span v-else class="person-placeholder" aria-hidden="true">
                  <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.6">
                    <circle cx="12" cy="8" r="4" />
                    <path d="M4.5 21a7.5 7.5 0 0 1 15 0" />
                  </svg>
                </span>
              </div>
              <div class="person-identity">
                <span class="type-badge type-person">人物</span>
                <h2 class="record-name person-name" :title="stripTitleDate(item.name)">{{ stripTitleDate(item.name) }}</h2>
                <p v-if="lifeSpan(item.name)" class="person-lifespan">{{ lifeSpan(item.name) }}</p>
              </div>
            </div>
            <p class="record-summary person-summary">{{ summaryPreview(item.summary).text }}</p>
            <button
              v-if="summaryPreview(item.summary).more"
              type="button"
              class="summary-toggle"
              @click.stop="toggleExpand(item.cardId)"
            >{{ isExpanded(item.cardId) ? '收起' : '展开' }}</button>
            <span class="row-arrow" aria-hidden="true">→</span>
          </div>

          <!-- 其他类型：保持统一档案行版式 -->
          <div
            v-else
            class="record-body record-overview"
            role="button"
            tabindex="0"
            :aria-label="`查看「${stripTitleDate(item.name)}」详情`"
            @click="openDetail(item, $event)"
            @keydown.enter.prevent="openDetail(item, $event)"
            @keydown.space.prevent="openDetail(item, $event)"
          >
            <span class="record-index" aria-hidden="true">{{ String(index + 1).padStart(2, '0') }}</span>
            <span class="entry-kind">{{ entryKind(item) }}</span>
            <h2 class="record-name" :title="stripTitleDate(item.name)">{{ stripTitleDate(item.name) }}</h2>
            <p class="record-summary" :class="{ 'is-expanded': isExpanded(item.cardId) }">{{ isExpanded(item.cardId) ? item.summary : summaryPreview(item.summary).text }}</p>
            <button
              v-if="summaryPreview(item.summary).more"
              type="button"
              class="summary-toggle"
              @click.stop="toggleExpand(item.cardId)"
            >{{ isExpanded(item.cardId) ? '收起' : '展开' }}</button>
            <span class="row-arrow" aria-hidden="true">→</span>
          </div>
        </li>
      </ol>
          <!-- 时间轴：一条贯穿全部年份的主轴；年份是大节点，事件挂在轴上的小刻度 -->
          <div v-else-if="items.length && view === 'timeline'" class="timeline-groups">
            <div class="timeline-axis" aria-hidden="true"></div>
            <section
              v-for="group in groupedByYear"
              :key="group.year ?? 'undated'"
              class="year-group"
              :data-year="group.year ?? ''"
            >
              <h3 class="year-heading">
                <span class="year-value tabular">{{ group.label }}</span>
                <span class="year-count">{{ group.items.length }} 条</span>
              </h3>
              <div class="year-rail" aria-hidden="true"><span class="year-tick"></span></div>
              <ol class="year-items">
                <li v-for="item in group.items" :key="item.cardId" class="year-item">
                  <button type="button" class="year-card" @click="openDetail(item, $event)">
                    <span class="year-date">{{ eventDateLabel(item.name, item.facts) }}</span>
                    <span class="year-card-name">{{ stripTitleDate(item.name) }}</span>
                    <span v-if="item.facts[0]" class="year-card-fact">
                      <b>{{ item.facts[0].predicate }}</b> {{ previewText(item.facts[0].value, 70) }}
                    </span>
                    <span class="year-card-source">{{ item.source.title }}</span>
                  </button>
                </li>
              </ol>
            </section>
          </div>
          <!-- 人物墙：有头像的卡片用档案照排版，生卒与摘要同屏；点整块开详情 -->
          <div v-else-if="items.length && view === 'people'" class="people-wall">
            <article
              v-for="item in items"
              :key="item.cardId"
              class="person-tile"
              role="button"
              tabindex="0"
              :aria-label="`查看「${stripTitleDate(item.name)}」详情`"
              @click="openDetail(item, $event)"
              @keydown.enter.prevent="openDetail(item, $event)"
              @keydown.space.prevent="openDetail(item, $event)"
            >
              <div class="person-tile-portrait">
                <img
                  v-if="portraitUrl(item)"
                  :src="portraitUrl(item)!"
                  :alt="`${stripTitleDate(item.name)}头像`"
                  width="80"
                  height="80"
                  loading="lazy"
                  decoding="async"
                />
                <span v-else class="person-placeholder" aria-hidden="true">
                  <svg viewBox="0 0 24 24" width="28" height="28" fill="none" stroke="currentColor" stroke-width="1.6">
                    <circle cx="12" cy="8" r="4" />
                    <path d="M4.5 21a7.5 7.5 0 0 1 15 0" />
                  </svg>
                </span>
              </div>
              <h3 class="person-tile-name">{{ stripTitleDate(item.name) }}</h3>
              <p v-if="lifeSpan(item.name)" class="person-tile-life tabular">{{ lifeSpan(item.name) }}</p>
              <p class="person-tile-summary">{{ previewText(item.summary, 90) }}</p>
            </article>
          </div>
          <!-- 地图（无坐标降级）：按名称中明确写出的省份分组的地理索引，不臆测归属 -->
          <div v-else-if="items.length && view === 'atlas'" class="atlas-view">
            <p class="atlas-note">按卡片名称中的地域词归类；未写出省份的归入「未标注地域」，不做臆测。</p>
            <div class="geo-panel">
              <svg class="geo-map" viewBox="0 0 1000 680" role="img" aria-label="省份地理分布示意，圆点大小表示条目数量">
                <g v-for="p in geoPoints.points" :key="p.province" class="geo-point">
                  <circle :cx="p.x" :cy="p.y" :r="8 + Math.min(18, p.count * 3)" />
                  <text :x="p.x" :y="p.y - 14 - Math.min(18, p.count * 3)">{{ p.province }}</text>
                </g>
              </svg>
              <p class="geo-legend">
                圆点大小表示条目数量 · 覆盖 {{ geoPoints.points.length }} 个省份 ·
                {{ geoPoints.unknown }} 条未标注地域（未参与定位）
              </p>
            </div>
            <section
              v-for="group in groupedByProvince"
              :key="group.province"
              class="province-group"
            >
              <h3 class="province-head">
                <span class="province-name">{{ group.province }}</span>
                <span class="province-count">{{ group.items.length }} 处</span>
              </h3>
              <div class="province-items">
                <button
                  v-for="item in group.items"
                  :key="item.cardId"
                  type="button"
                  class="atlas-card"
                  @click="openDetail(item, $event)"
                >
                  <span class="atlas-card-name">{{ stripTitleDate(item.name) }}</span>
                  <span class="atlas-card-source">{{ item.source.title }}</span>
                </button>
              </div>
            </section>
          </div>
          <!-- 精神图谱：真实三元组连成的图，主体→谓词→取值，节点可开详情 -->
          <div v-else-if="items.length && view === 'graph'" class="graph-view">
            <p class="graph-note">节点为事实主体与取值，连线标注谓词；点击卡片节点查看逐字引文与出处。</p>
            <svg
              class="graph-svg"
              :viewBox="`0 0 740 ${graphLayout.height}`"
              :style="{ height: graphLayout.height + 'px' }"
              role="img"
              aria-label="精神图谱关系图"
            >
              <defs>
                <marker id="graph-arrow" markerWidth="8" markerHeight="8" refX="7" refY="3" orient="auto">
                  <path d="M0,0 L0,6 L7,3 z" fill="var(--dm-red)" />
                </marker>
              </defs>
              <!-- 隔行淡底：把同一精神卡的多条事实读成一组，不再是一整片等距表格 -->
              <rect
                v-for="(line, i) in graphLayout.lines" :key="`band-${line.id}`"
                class="graph-band" :class="{ alt: i % 2 === 1 }"
                x="0" :y="line.y1 - 18" width="740" height="36"
              />
              <g
                v-for="line in graphLayout.lines" :key="line.id"
                class="graph-edge-group" tabindex="0"
                :aria-label="`${line.source} ${line.label} ${line.target}`"
              >
                <path
                  class="graph-edge"
                  :d="`M ${line.x1} ${line.y1} C ${(line.x1 + line.x2) / 2} ${line.y1}, ${(line.x1 + line.x2) / 2} ${line.y2}, ${line.x2} ${line.y2}`"
                  marker-end="url(#graph-arrow)"
                />
                <text class="graph-edge-label" :x="(line.x1 + line.x2) / 2" :y="(line.y1 + line.y2) / 2 - 6">{{ line.label }}</text>
              </g>
              <g
                v-for="node in graphLayout.nodes"
                :key="node.id"
                class="graph-node"
                :class="{ 'is-card': isCardNode(node.label) }"
                :transform="`translate(${node.x}, ${node.y})`"
                @click="openGraphNode({ id: node.label, kind: isCardNode(node.label) ? 'card' : 'value' })"
              >
                <title>{{ node.label }}</title>
                <rect x="-108" y="-13" width="216" height="26" rx="3" />
                <text x="0" y="5">{{ shortGraphLabel(node.label) }}</text>
              </g>
            </svg>
          </div>
          <!-- 年表：表格形态，时间值 + 记载 + 出处 -->
          <div v-else-if="items.length && view === 'chronicle'" class="chronicle-view">
            <p class="chronicle-note">汇集全部带日期的条目，按时间升序；与时间轴共用同一套日期口径。</p>
            <table class="chronicle-table">
              <caption class="visually-hidden">时间年表</caption>
              <thead>
                <tr><th scope="col">时间</th><th scope="col">记载</th><th scope="col">出处</th></tr>
              </thead>
              <tbody>
                <tr
                  v-for="row in chronicleRows"
                  :key="row.item.cardId"
                  class="chronicle-row"
                  role="button"
                  tabindex="0"
                  @click="openDetail(row.item, $event)"
                  @keydown.enter.prevent="openDetail(row.item, $event)"
                >
                  <td class="chronicle-date tabular">{{ row.date }}</td>
                  <td class="chronicle-text">
                    <strong class="chronicle-name">{{ stripTitleDate(row.item.name) }}</strong>
                    {{ previewText(row.item.summary, 120) }}
                  </td>
                  <td class="chronicle-source">{{ row.item.source.title }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="items.length" ref="sentinel" class="scroll-sentinel" aria-hidden="true"></div>
      <p v-if="loadingMore" class="load-note" role="status">正在载入更多…</p>
      <button v-else-if="hasMore && items.length" type="button" class="load-more" @click="loadMore">加载更多</button>
      <div v-else-if="!items.length" class="notice empty" role="status">
        没有找到相关条目。换个关键词，或清除筛选后浏览全部知识。
      </div>
        </div><!-- /.results -->
      </div><!-- /.archive-stage -->
    </template>
    </div><!-- /.page-body -->

    <!-- 问答抽屉：右侧推入，主内容同步缩放；可随时关闭（Esc / 遮罩 / 关闭按钮） -->
    <Transition name="ask-scrim">
      <div v-if="askOpen" class="ask-scrim"></div>
    </Transition>
    <Transition name="ask-panel">
      <aside v-if="askOpen" class="ask-drawer" aria-label="知识库提问">
        <!-- 左缘拖拽手柄：44px 命中区；方向键与头部 ± 按钮是 WCAG 2.2 拖拽替代操作 -->
        <div
          class="drawer-resizer"
          role="separator"
          aria-orientation="vertical"
          aria-label="调整问答面板宽度"
          :aria-valuenow="askWidth"
          :aria-valuemin="minAskWidth()"
          :aria-valuemax="maxAskWidth()"
          :aria-valuetext="`${askWidth} 像素`"
          tabindex="0"
          @pointerdown="onResizeStart"
          @pointermove="onResizeMove"
          @pointerup="onResizeEnd"
          @pointercancel="onResizeEnd"
          @keydown="onResizeKey"
        ><span class="resizer-grip" aria-hidden="true"></span></div>
        <div class="drawer-scroll">
          <div class="drawer-pane">
            <div class="drawer-head">
              <h2>就知识库提问</h2>
              <div class="drawer-head-actions">
                <button type="button" class="drawer-close" aria-label="关闭" @click="closeAsk">×</button>
              </div>
            </div>
            <p class="drawer-hint">回答基于已登记来源，引用编号可点回知识条目。</p>
          </div>
          <div ref="askBody" class="drawer-body">
            <p v-if="!askMessages.length && !askLoading && !askError" class="drawer-empty">输入问题后，对话会显示在这里。</p>
            <ol class="ask-thread" role="log" aria-label="问答对话">
              <li
                v-for="msg in askMessages"
                :key="msg.id"
                class="ask-msg"
                :class="msg.role === 'user' ? 'is-user' : 'is-assistant'"
                :aria-label="msg.role === 'user' ? '你的提问' : '知识库回答'"
              >
                <div class="ask-bubble">
                  <template v-if="msg.role === 'user'">{{ msg.text }}</template>
                  <!-- 流式进行中、answer 未到：先逐句显示已校验文本（无引用跳转，result 到后补齐） -->
                  <MarkdownAnswer v-else-if="!msg.answer && msg.text" :text="msg.text" :citations="[]" />
                  <!-- 生成中、答案未到：呼吸点 + 一句叙事进度，让"正在做什么"可见（不再是静止画面） -->
                  <span v-else-if="!msg.answer" class="ask-pending" role="status" aria-live="polite">
                    <span class="ask-breath" aria-hidden="true"><i></i><i></i><i></i></span>
                    <Transition name="stage-copy" mode="out-in">
                      <span :key="msg.stage ?? ''" class="stage-copy">{{ msg.stage ?? '正在准备回答…' }}</span>
                    </Transition>
                  </span>
                  <template v-else>
                    <RefusalNotice
                      v-if="msg.answer.refusal"
                      :reason="msg.answer.refusalReason"
                      :source-count="null"
                      :references="[]"
                      :suggestions="msg.answer.suggestions"
                      :gate-note="msg.answer.gateNote"
                      @suggest="doAsk"
                    />
                    <template v-else>
                      <MarkdownAnswer
                        :text="msg.answer.answer"
                        :citations="msg.answer.citations"
                        :on-cite="(i: number) => locateSource(citeOf(i, msg.answer!)!.source.title)"
                      />
                      <details v-if="msg.answer.citations.length" class="answer-sources">
                        <summary class="answer-sources-title">引用来源（点击查看该来源的知识条目）</summary>
                        <button
                          v-for="g in groupSources(msg.answer.citations)"
                          :key="g.source.sourceId || g.source.title"
                          type="button"
                          class="answer-source"
                          @click="locateSource(g.source.title)"
                        >
                          {{ g.indexes.map((i) => `[${i}]`).join('') }} {{ g.source.title }}
                        </button>
                      </details>
                      <div v-if="msg.answer.suggestions.length" class="suggestions">
                        <button v-for="s in msg.answer.suggestions" :key="s" type="button" class="hot-chip" @click="doAsk(s)">{{ s }}</button>
                      </div>
                    </template>
                  </template>
                </div>
              </li>
            </ol>
            <div v-if="askError" class="drawer-error" role="alert">{{ askError }}</div>
          </div><!-- /.drawer-body -->
          <form class="drawer-form" @submit.prevent="doAsk()">
            <label class="visually-hidden" for="drawer-input">提问</label>
            <input id="drawer-input" ref="drawerInput" v-model="askInput" type="search" placeholder="输入与已登记来源相关的问题" autocomplete="off" />
            <button type="submit" :disabled="askLoading || !askInput.trim()">{{ askLoading ? '处理中' : '提问' }}</button>
          </form>
        </div><!-- /.drawer-scroll -->
      </aside>
    </Transition>

    <!-- 条目详情抽屉：列表概览点击后右侧推入，完整展示引文/出处/来源；与问答抽屉互斥。
         骨架复用问答抽屉（遮罩、滑入动画、三段式布局），只补详情专有的排版。 -->
    <Transition name="ask-scrim">
      <div v-if="detailOpen" class="ask-scrim"></div>
    </Transition>
    <Transition name="ask-panel">
      <aside v-if="detailOpen" class="ask-drawer detail-drawer" aria-label="知识条目详情">
        <div class="drawer-scroll">
          <div class="drawer-pane">
            <div class="drawer-head">
              <h2>{{ detailItem?.name }}</h2>
              <div class="drawer-head-actions">
                <button ref="detailCloseBtn" type="button" class="drawer-close" aria-label="关闭详情" @click="closeDetail">×</button>
              </div>
            </div>
            <p class="drawer-hint detail-hint">
              <span class="type-badge" :class="`type-${detailItem?.type}`">{{ displayTypeLabel(detailItem?.typeLabel ?? '') }}</span>
            </p>
          </div>
          <div ref="detailBody" class="drawer-body">
            <p v-if="detailItem && !summaryIsRedundant(detailItem)" class="detail-summary">{{ detailItem.summary }}</p>
            <p v-if="detailItem?.facts.length" class="detail-section-title">逐字引文与出处 · 仅详情页可见</p>
            <ul v-if="detailItem?.facts.length" class="fact-rows detail-facts">
              <li v-for="fact in detailItem?.facts ?? []" :key="fact.claimId" class="fact-row">
                <p class="fact-meta">
                  <span class="predicate">{{ fact.predicate }}</span>
                  <span v-if="!valueIsRedundant(fact)" class="fact-value">{{ fact.value }}</span>
                </p>
                <blockquote class="fact-quote">{{ fact.quote }}</blockquote>
                <p class="fact-locator"><span class="locator-mark" aria-hidden="true">↳</span> 出处定位：{{ locatorText(fact.locator) }}</p>
                <p class="fact-confidence tabular">置信度 {{ (fact.confidence * 100).toFixed(0) }}%</p>
              </li>
            </ul>
            <p v-if="detailItem" class="record-source detail-source">
              来源 {{ detailItem.source.title }}
              <span class="src-sep" aria-hidden="true">·</span>{{ detailItem.source.publisher }}
              <span class="src-sep" aria-hidden="true">·</span><span class="tabular">{{ detailItem.source.publishDate }}</span>
              <span v-if="detailItem.source.verified" class="verified">已核验</span>
            </p>
            <div v-if="relatedItems.length" class="detail-related">
              <p class="aside-label">相关条目 · 同来源或同主体</p>
              <ul>
                <li v-for="rel in relatedItems" :key="rel.cardId">
                  <button type="button" class="related-link" @click="switchDetail(rel)">
                    <span class="type-badge" :class="`type-${rel.type}`">{{ displayTypeLabel(rel.typeLabel) }}</span>
                    <span class="related-name">{{ rel.name }}</span>
                    <span class="related-arrow" aria-hidden="true">→</span>
                  </button>
                </li>
              </ul>
            </div>
            <button type="button" class="detail-ask-btn" @click="askAboutDetail">就此事提问</button>
          </div>
        </div>
      </aside>
    </Transition>
  </section>
</template>

<style scoped>
.archive {
  position: relative;
  /* main 的 --container-width 被测试锁定为 1440px；这里外扩到 1600px 并在视口居中。
     改用相对定位 + 负 margin 而不是 transform，避免给 fixed 的提问按钮造成新的包含块。 */
  width: min(var(--dm-archive-width), calc(100vw - var(--space-6) * 2));
  left: 50%;
  margin-left: calc(-1 * min(calc(var(--dm-archive-width) / 2), calc((100vw - var(--space-6) * 2) / 2)));
}
/* 主内容舞台：抽屉打开时右侧留出面板宽度并轻微缩小，内容始终完整可见而非被覆盖。
 * margin-right 负责真实让位（重排），transform 负责缩放观感；两者同曲线同时长，避免错位。 */
.page-body {
  display: flex; flex-direction: column; gap: var(--space-6);
  padding-bottom: var(--space-12); min-width: 0;
  transform-origin: top left;
  transition: transform 300ms var(--dm-ease), margin-right 300ms var(--dm-ease);
}
.page-body.is-pushed {
  /* 让位宽度要扣掉居中容器在宽屏上多出的左右留白，否则内容右缘与面板之间会出现大片空带 */
  margin-right: calc(
    var(--ask-panel-width) + var(--space-4)
    - max(0px, (100vw - var(--dm-archive-width)) / 2)
    - var(--space-6)
  );
  transform: scale(0.95) translateY(var(--space-2));
  transition-duration: 380ms; /* 打开略慢、关闭略快，切换保持跟手 */
}
/* 拖动过程中关掉过渡，宽度实时跟手；松手后恢复平滑 */
.archive.is-resizing .page-body,
.archive.is-resizing .ask-drawer { transition: none; }


.search-bar {
  display: flex; align-items: center; gap: var(--space-3);
  padding: var(--space-2) var(--space-2) var(--space-2) var(--space-4);
  background: var(--dm-bg-elev);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  transition: box-shadow var(--dm-transition), border-color var(--dm-transition);
}
.search-bar:focus-within {
  border-color: var(--dm-red);
  box-shadow: 0 0 0 3px var(--dm-red-wash);
}
.search-icon { color: var(--dm-ink-dim); flex-shrink: 0; }
.search-bar:focus-within .search-icon { color: var(--dm-red); }
.search-bar input {
  flex: 1; min-width: 0; border: 0; outline: 0; background: transparent;
  color: var(--dm-ink); font-size: var(--text-body);
  padding: var(--space-3) 0;
}
.search-bar input::placeholder { color: var(--dm-ink-dim); }
.search-btn {
  flex-shrink: 0; border: 1px solid var(--dm-red); border-radius: var(--radius-1);
  padding: var(--space-2) var(--space-5);
  background: var(--dm-red); color: var(--dm-bg-elev);
  font-size: var(--text-meta); font-weight: var(--fw-medium); cursor: pointer;
  transition: background var(--dm-transition), transform var(--dm-transition);
}
.search-btn:hover { background: var(--dm-red-dim); }
.search-btn:active { transform: translateY(1px); }
/* 工具条内的搜索框：在 column 工具条里靠右，宽度用 width 控制（flex-basis 在纵轴会撑高） */
.stage-toolbar .search-bar {
  flex: 0 0 auto; width: 360px; max-width: 100%; min-width: 220px;
  gap: var(--space-2);
  padding: var(--space-2);
}
.stage-toolbar .search-icon { width: 16px; height: 16px; }
.stage-toolbar .search-bar input { padding: var(--space-2) 0; font-size: var(--text-meta); }
.stage-toolbar .search-btn { padding: var(--space-2) var(--space-3); font-size: var(--text-caption); }
.clear-btn { flex-shrink: 0; border: 0; background: transparent; color: var(--dm-ink-dim); font-size: var(--text-caption); cursor: pointer; }
.clear-btn:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }

.notice { padding: var(--space-5); text-align: center; color: var(--dm-ink-dim); border: 1px dashed var(--dm-line); background: var(--dm-bg-elev); }
.notice.error { color: var(--dm-red); }
.notice.empty { color: var(--dm-ink-dim); }

/* —— 舞台：工具条在上、结果在下；左侧不再有吸附筛选栏 —— */
.archive-stage {
  display: flex; flex-direction: column;
  gap: var(--space-5); min-width: 0;
}
/* 两层导航的视觉区分：搜索独占第一行靠右，视图切换独占第二行靠左，
   通过「浏览方式」眉标 + 下划线选中态，与全站顶栏形成不同语言但同一套选中规则。 */
.stage-toolbar {
  display: flex; flex-direction: column; align-items: stretch;
  gap: var(--space-3); min-width: 0;
}
.stage-toolbar .search-bar { align-self: flex-end; }
.view-bar {
  display: flex; align-items: center; flex-wrap: wrap;
  gap: var(--space-3); min-width: 0;
}
.view-bar-label {
  font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.1em; color: var(--dm-ink-dim); white-space: nowrap;
}
.view-bar .view-switch {
  margin-bottom: 0; padding-bottom: 0; border-bottom: 0;
}
.results { min-width: 0; }

/* —— 档案目录：数字档案馆式紧凑索引。纸白卡面 + 浅边框，不靠印章等装饰抢视线。 —— */
.ledger {
  list-style: none; margin: 0; padding: 0;
  display: flex; flex-direction: column; gap: var(--space-3);
  transition: opacity 180ms var(--dm-ease);
}
/* 筛选/检索刷新时旧列表淡出、新数据到达后淡入；DOM 不卸载，消除闪白 */
.ledger.is-refreshing { opacity: 0.42; }
/* 入场只动外层 li，内层卡片的 hover 位移互不覆盖；错峰上限 11，长列表不会越等越久 */
.record {
  min-width: 0;
  animation: record-rise 520ms var(--dm-ease) both;
  animation-delay: calc(min(var(--i, 0), 11) * 45ms);
}
@keyframes record-rise {
  from { opacity: 0; transform: translate3d(0, 18px, 0) scale(0.99); }
  to { opacity: 1; transform: none; }
}
.record-body { min-width: 0; }
/* 类型/日期眉标与序号：侧栏删除后，卡片自己交代「这是什么、发生在哪一年」 */
.entry-kind {
  display: inline-flex; align-items: center;
  font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.1em; color: var(--dm-red-deeper);
}
.record-index {
  font-family: var(--font-mono); font-size: var(--text-caption);
  color: var(--dm-ink-dim); opacity: 0.7;
}
/* 索引行：序号 / 标题 / 摘要 / 箭头，四列一行一个条目（首条与其余完全同构，编号 01 起可见） */
.record-row .record-overview {
  display: grid;
  grid-template-columns: 44px minmax(0, 0.95fr) minmax(0, 1.05fr) 24px;
  align-items: start; column-gap: var(--space-4);
  padding: var(--space-4) var(--space-5);
}
.record-row .record-index {
  grid-column: 1; grid-row: 1 / span 4; padding-top: 2px;
  font-variant-numeric: tabular-nums; opacity: 1;
}
.record-row .entry-kind { grid-column: 2; grid-row: 1; }
.record-row .record-name {
  grid-column: 2; grid-row: 2;
  white-space: normal; overflow: visible; text-overflow: clip;
  font-size: var(--text-h2);
}
.record-row .record-summary {
  grid-column: 3; grid-row: 1 / span 3;
  margin: 0; height: auto; -webkit-line-clamp: 2;
}
.record-row .record-summary.is-expanded { -webkit-line-clamp: unset; height: auto; }
.record-row .summary-toggle { grid-column: 3; grid-row: 4; }
.record-row .row-arrow { grid-column: 4; grid-row: 1 / span 4; }
/* 人物卡用头像作锚点，编号仍在首列；其余排两列（内容 + 箭头） */
.record-row .person-card {
  grid-template-columns: 44px minmax(0, 1fr) 24px;
  grid-template-rows: auto auto auto;
  column-gap: var(--space-4);
  padding: var(--space-4) var(--space-5);
}
.record-row .person-card .record-index { grid-column: 1; grid-row: 1 / span 3; padding-top: 2px; font-variant-numeric: tabular-nums; opacity: 1; }
.record-row .person-card .person-head { grid-column: 2; grid-row: 1; }
.record-row .person-card .record-summary { grid-column: 2; grid-row: 2; margin: var(--space-2) 0 0; height: auto; -webkit-line-clamp: 2; }
.record-row .person-card .summary-toggle { grid-column: 2; grid-row: 3; }
.record-row .person-card .row-arrow { grid-column: 3; grid-row: 1 / span 3; }
.type-badge {
  display: inline-flex; align-items: center;
  padding: 2px var(--space-2);
  border: 1px solid var(--dm-red); border-radius: var(--radius-1);
  background: var(--dm-red-wash);
  font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.1em; color: var(--dm-red-deeper);
}
.type-person { color: var(--dm-gold); border-color: var(--dm-gold); background: var(--dm-amber-dim); }
.record-name {
  position: relative; z-index: 1;
  margin: 0;
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  font-family: var(--dm-font-display); font-size: var(--text-h2);
  line-height: 1.4; font-weight: var(--fw-semibold); color: var(--dm-ink);
}
/* 摘要按句截断到两行，行高 1.75 与正文一致；展开后放开行数限制、原位显示全文 */
.record-summary {
  position: relative; z-index: 1;
  margin: var(--space-2) 0 0;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2;
  overflow: hidden;
  font-size: var(--dm-card-body); line-height: var(--line-height-body);
  color: var(--dm-ink-dim);
}
.summary-toggle {
  justify-self: start; align-self: start;
  border: 0; background: transparent; padding: var(--space-1) 0;
  font-size: var(--text-caption); color: var(--dm-red-deeper); cursor: pointer;
}
.summary-toggle:hover { text-decoration: underline; text-underline-offset: 3px; }
.summary-toggle:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
.row-arrow {
  color: var(--dm-red-deeper); font-size: var(--text-h2); line-height: 1;
  opacity: 0; transition: opacity var(--dm-transition), transform var(--dm-transition);
}
.record-overview:hover .row-arrow,
.record-overview:focus-visible .row-arrow { opacity: 1; transform: translateX(3px); }
.fact-rows { list-style: none; margin: var(--space-6) 0 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-5); }
.fact-row { padding-top: var(--space-4); border-top: 1px solid var(--dm-line); }
.fact-meta { display: flex; align-items: baseline; gap: var(--space-3); flex-wrap: wrap; margin: 0; }
/* 事实小标题：去掉原先悬空的「 / 」，改为统一赭红小标题 + 字左侧极小竖线，
   与下方引文 .fact-quote 的竖线呼应，强化系列感并明确引导正文。
   ui-ux-pro-max「Font Size Scale」：14px 介于 12px 元信息与 16px 正文之间，层级清晰、利于扫读。 */
.predicate {
  display: inline-flex; align-items: center; gap: var(--space-2);
  font-family: var(--font-mono); font-size: var(--text-meta); font-weight: var(--fw-medium);
  letter-spacing: 0.08em; color: var(--dm-red);
}
.predicate::before { content: ''; flex: 0 0 auto; width: 2px; height: 11px; background: var(--dm-red); }
.fact-value { font-size: var(--text-meta); font-weight: var(--fw-medium); color: var(--dm-ink); }
.fact-quote {
  position: relative; margin: var(--space-3) 0 0; padding: var(--space-2) 0 var(--space-2) var(--space-6);
  max-width: 72ch; border-left: 2px solid var(--dm-gold);
  font-family: var(--dm-font-display); font-size: var(--text-h2); line-height: var(--line-height-h2);
  color: var(--dm-ink); font-style: normal;
}
.fact-quote::before { content: '“'; position: absolute; left: var(--space-2); top: 0; font-size: var(--text-display); line-height: 1; color: var(--dm-gold); opacity: 0.6; }
.fact-locator { margin: var(--space-2) 0 0; padding-left: var(--space-6); font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.locator-mark { color: var(--dm-red); }
.record-source { margin: var(--space-6) 0 0; padding-top: var(--space-3); border-top: 1px solid var(--dm-line); font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.record-source b { color: var(--dm-red); font-weight: var(--fw-medium); }
.src-sep { margin: 0 var(--space-1); color: var(--dm-gold); }
.verified { margin-left: var(--space-2); padding: 0 var(--space-2); border: 1px solid var(--dm-green); color: var(--dm-green); }

/* —— 档案卡：纸白卡面 + 浅边框，摘要占固定三行，同行卡片底部自然对齐。 —— */
.record-overview {
  position: relative; overflow: hidden;
  display: flex; flex-direction: column; height: 100%;
  padding: var(--space-4) var(--space-5);
  background: var(--dm-bg-elev);
  border: 1px solid var(--dm-line);
  border-radius: var(--radius-1);
  cursor: pointer;
  transition: transform var(--dm-transition), box-shadow var(--dm-transition), border-color var(--dm-transition);
}
.record-overview:hover,
.record-overview:focus-visible {
  transform: translateY(var(--dm-card-lift));
  border-color: var(--dm-red-deeper);
  box-shadow: var(--dm-shadow);
}
.record-overview:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 3px; }
.record-overview:hover .record-name,
.record-overview:focus-visible .record-name { color: var(--dm-red-deeper); }

/* —— 人物卡（编辑式档案）：左头像 + 右身份，区别于普通资料条目。
   依据 ui-ux-pro-max：editorial-grid-magazine 的大图冲击 + Museum/Gallery 高对比；
   头像默认灰度、hover/focus 恢复彩色（240ms），reduced-motion 下降级为静态。 —— */
.person-card { gap: 0; }
.person-head { display: flex; align-items: center; gap: var(--space-4); min-width: 0; }
.person-portrait {
  flex: 0 0 76px;
  width: 76px; height: 96px;
  border: 1px solid var(--dm-gold);
  border-radius: 6px;
  overflow: hidden;
  background: var(--dm-amber-dim);
}
.person-portrait img {
  display: block; width: 100%; height: 100%;
  object-fit: cover; object-position: center 20%;
  filter: grayscale(1) contrast(1.05);
  transition: filter 240ms var(--dm-ease), transform 240ms var(--dm-ease);
}
.person-card:hover .person-portrait img,
.person-card:focus-visible .person-portrait img {
  filter: none;
  transform: scale(1.05);
}
.person-placeholder {
  display: flex; align-items: center; justify-content: center;
  width: 100%; height: 100%;
  color: var(--dm-gold); opacity: 0.7;
}
.person-identity { min-width: 0; flex: 1; display: flex; flex-direction: column; align-items: flex-start; gap: 2px; }
/* 徽标沿用朱砂深字 + 淡底：暗金在琥珀淡底上实测不足 4.5:1，故此处覆盖为达标配色 */
.person-identity .type-badge {
  align-self: flex-start;
  color: var(--dm-red-deeper);
  background: var(--dm-red-wash);
  border-color: var(--dm-red);
}
.person-name { margin-top: 2px; width: 100%; max-width: 100%; }
.person-lifespan {
  margin: 0; width: 100%; max-width: 100%;
  font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.04em; color: var(--dm-gold);
  white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
}
.person-summary { margin-top: var(--space-4); }
@media (prefers-reduced-motion: reduce) {
  .person-portrait img { transition: none; }
  .person-card:hover .person-portrait img,
  .person-card:focus-visible .person-portrait img { transform: none; }
  .row-arrow { transition: none; }
}

/* —— 详情抽屉：复用问答抽屉骨架，只补详情专有排版 —— */
.detail-hint { display: flex; align-items: center; gap: var(--space-3); }
.detail-summary { margin: 0 0 var(--space-6); font-size: var(--text-body); line-height: var(--line-height-body); color: var(--dm-ink-dim); }
.detail-facts { margin-top: 0; }
.fact-confidence { margin: var(--space-2) 0 0; padding-left: var(--space-6); font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.detail-source { margin-top: var(--space-8); }
/* 明细区标题：明确告诉用户下面这段是概览看不到的完整内容 */
.detail-section-title {
  margin: 0 0 var(--space-4); padding-left: var(--space-3);
  border-left: 2px solid var(--dm-red);
  font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.08em; color: var(--dm-red-deeper);
}
/* 相关条目：抽屉内连续浏览，不必关掉详情回列表 */
.aside-label {
  margin: 0; font-family: var(--font-mono); font-size: var(--text-caption);
  letter-spacing: 0.14em; color: var(--dm-ink-dim);
}
.detail-related {
  margin-top: var(--space-8); padding-top: var(--space-4);
  border-top: 1px solid var(--dm-line);
}
.detail-related ul { list-style: none; margin: var(--space-3) 0 0; padding: 0; }
.related-link {
  display: flex; align-items: baseline; gap: var(--space-2); width: 100%;
  border: 0; border-bottom: 1px solid var(--dm-line); border-radius: 0;
  padding: var(--space-2) 0; background: transparent; text-align: left; cursor: pointer;
  transition: border-color var(--dm-transition);
}
.related-link:hover { border-bottom-color: var(--dm-red); }
.related-name { flex: 1; min-width: 0; font-size: var(--text-meta); color: var(--dm-ink); overflow-wrap: anywhere; }
.related-arrow { color: var(--dm-red); }
.detail-ask-btn {
  margin-top: var(--space-6); padding: var(--space-3) var(--space-5);
  border: 1px solid var(--dm-red); border-radius: 0; background: transparent;
  color: var(--dm-red-deeper); font-size: var(--text-meta); cursor: pointer;
  transition: background var(--dm-transition), color var(--dm-transition);
}
.detail-ask-btn:hover { background: var(--dm-red); color: var(--dm-bg-elev); }

.scroll-sentinel { height: 1px; }
.load-note { margin: var(--space-5) 0; text-align: center; font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.load-more { display: block; margin: var(--space-8) auto; padding: var(--space-3) var(--space-8); border: 1px solid var(--dm-red); border-radius: 0; background: transparent; color: var(--dm-red-deeper); font-size: var(--text-meta); cursor: pointer; transition: background var(--dm-transition), color var(--dm-transition); }
.load-more:hover { background: var(--dm-red); color: var(--dm-bg-elev); }

/* —— 问答抽屉：从右侧推入，轻量遮罩与宣纸底同色温 —— */
/* 遮罩与面板都从顶栏下方开始：顶栏横向贯通，面板读作同一页面的分栏而非另一个界面 */
.ask-scrim { position: fixed; inset: var(--header-height) 0 0 0; background: var(--dm-scrim); z-index: var(--z-overlay); pointer-events: none; }
.ask-drawer {
  position: fixed; top: var(--header-height); right: 0; bottom: 0; z-index: calc(var(--z-overlay) + 1);
  width: var(--ask-panel-width); overflow: visible; /* 让左缘手柄不被裁切 */
  /* 与 body 同款暖宣纸纹理 + fixed 定位：抽屉读作同一页面的分栏，不是贴上去的白板 */
  background: var(--dm-panel-surface);
  background-attachment: fixed;
  border-left: 1px solid var(--dm-line); box-shadow: var(--dm-panel-shadow);
}
/* 抽屉分三段：顶部标题固定、答案区独立滚动、输入框固定底部（不遮挡内容）。 */
.drawer-scroll { height: 100%; display: flex; flex-direction: column; overflow: hidden; }
.drawer-pane { flex: 0 0 auto; padding: var(--space-3) var(--space-6) 0; }
.drawer-body { flex: 1 1 auto; min-height: 0; overflow-y: auto; overscroll-behavior: contain; padding: var(--space-4) var(--space-6) var(--space-6); }
/* 详情正文收敛到 560–600px，避免长文拉成一条密集文字墙 */
.detail-drawer .drawer-body { padding-left: var(--space-8); padding-right: var(--space-8); }
.detail-drawer .drawer-body > * { max-width: 600px; }

/* 左缘拖拽手柄：命中区 44px（skill 触控尺寸红线），视觉仅一条细 grip */
.drawer-resizer {
  position: absolute; left: -22px; top: 0; bottom: 0; width: 44px;
  display: grid; place-items: center; cursor: col-resize; touch-action: none; z-index: 1;
}
.resizer-grip {
  width: 4px; height: 40px; border-radius: var(--radius-1);
  background: var(--dm-line);
  transition: background var(--dm-transition), box-shadow var(--dm-transition);
}
.drawer-resizer:hover .resizer-grip,
.drawer-resizer:focus-visible .resizer-grip,
.archive.is-resizing .resizer-grip {
  background: var(--dm-red); box-shadow: 0 0 0 3px var(--dm-red-wash);
}
.drawer-resizer:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: -2px; }

/* 面板滑入 / 遮罩淡入：入场 380ms、退场 300ms，缓动与主内容缩放一致。
 * 只动 transform / opacity，留在合成层；reduced-motion 由 base.css 全局兜底。 */
.ask-panel-enter-active, .ask-panel-leave-active { transition: transform 380ms var(--dm-ease); }
.ask-panel-leave-active { transition-duration: 300ms; }
.ask-panel-enter-from, .ask-panel-leave-to { transform: translateX(100%); }
.ask-scrim-enter-active, .ask-scrim-leave-active { transition: opacity 380ms var(--dm-ease); }
.ask-scrim-leave-active { transition-duration: 300ms; }
.ask-scrim-enter-from, .ask-scrim-leave-to { opacity: 0; }
.drawer-head { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); }
.drawer-head h2 { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); color: var(--dm-ink); }
.drawer-head-actions { display: flex; align-items: center; gap: var(--space-1); }
.drawer-close:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
.drawer-close { border: 0; background: transparent; color: var(--dm-ink-dim); font-size: var(--text-h2); line-height: 1; padding: 0 var(--space-1); cursor: pointer; }
.drawer-hint { margin: var(--space-1) 0 var(--space-2); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.drawer-form { display: flex; gap: var(--space-2); flex: 0 0 auto; padding: var(--space-4) var(--space-6); border-top: 1px solid var(--dm-line); background: var(--dm-panel-surface); background-attachment: fixed; }
.drawer-form input { flex: 1; min-width: 0; border: 1px solid var(--dm-line); border-radius: 0; padding: var(--space-2); background: var(--dm-bg); color: var(--dm-ink); font-size: var(--text-meta); }
/* 焦点环纳入朱砂体系，避免脚本聚焦输入框时出现浏览器默认蓝框，破坏红金色系 */
.drawer-form input:focus { outline: 2px solid var(--dm-focus); outline-offset: 1px; border-color: var(--dm-red); }
.drawer-form button { flex-shrink: 0; border: 0; border-radius: 0; padding: var(--space-2) var(--space-3); background: var(--dm-red); color: var(--dm-bg-elev); font-size: var(--text-meta); cursor: pointer; }
/* 禁用态用中性暖灰而非降透明度的红按钮，避免出现发粉的"半可用"观感 */
.drawer-form button:disabled { background: var(--dm-line); color: var(--dm-ink-dim); cursor: not-allowed; }
.drawer-error { padding: var(--space-3); color: var(--dm-red); border: 1px solid var(--dm-red); font-size: var(--text-meta); }

/* 生成中反馈：呼吸点 + 一句叙事进度，回答"此刻在做什么"（ui-ux-pro-max：
   Loading Status Natural Language Feedback / Continuous Animation 仅加载态无限动画 /
   Transform Performance 只动 transform 与 opacity）。 */
.ask-pending { display: inline-flex; align-items: center; gap: var(--space-2); min-height: 20px; padding: 2px 0; }
.stage-copy { font-size: var(--text-meta); color: var(--dm-ink-dim); }
.stage-copy-enter-active, .stage-copy-leave-active { transition: opacity 180ms var(--dm-ease); }
.stage-copy-enter-from, .stage-copy-leave-to { opacity: 0; }
.ask-breath {
  display: inline-flex; align-items: center; gap: 6px;
}
.ask-breath i {
  width: 7px; height: 7px; border-radius: 50%; background: var(--dm-red);
  animation: ask-breathe 1.2s ease-in-out infinite;
}
.ask-breath i:nth-child(2) { animation-delay: 0.18s; }
.ask-breath i:nth-child(3) { animation-delay: 0.36s; }
@keyframes ask-breathe {
  0%, 100% { transform: scale(0.72); opacity: 0.4; }
  50% { transform: scale(1); opacity: 1; }
}
@media (prefers-reduced-motion: reduce) {
  .ask-breath i { animation: none; opacity: 0.65; }
}
/* 对话气泡：用户问题用朱砂淡底（不用聊天软件常见的蓝色），知识库回答用纸白。
   对齐 + 角色文字标签双通道区分，不单靠颜色（ui-ux-pro-max 状态多通道原则）。 */
.drawer-empty { margin: 0; font-size: var(--text-meta); color: var(--dm-ink-dim); }
.ask-thread { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-5); }
.ask-msg { max-width: 86%; }
.ask-msg.is-user { align-self: flex-end; }
.ask-msg.is-assistant { align-self: flex-start; }
.ask-bubble {
  padding: var(--space-3) var(--space-4); border-radius: var(--dm-radius);
  font-size: var(--text-meta); line-height: 1.5; overflow-wrap: anywhere;
}
.ask-msg.is-user .ask-bubble {
  /* 问题气泡收紧上下留白，单行更紧凑；高度由内容决定，不设固定 height（Text Reflow 要求） */
  padding: var(--space-2) var(--space-4);
  background: var(--dm-red-wash); border: 1px solid var(--dm-red); color: var(--dm-red-deeper);
  border-top-right-radius: var(--space-1);
}
.ask-msg.is-assistant .ask-bubble {
  background: var(--dm-bg-elev); border: 1px solid var(--dm-line); color: var(--dm-ink);
  border-top-left-radius: var(--space-1);
}
.answer-text { margin: 0; font-size: var(--text-meta); color: var(--dm-ink); line-height: var(--line-height-meta); }
.cite-ref { color: var(--dm-red); text-decoration: none; font-weight: var(--fw-bold); }
.cite-ref:hover { text-decoration: underline; }
.answer-sources { margin-top: var(--space-2); }
.answer-sources-title {
  display: flex; align-items: center; gap: 6px; cursor: pointer; list-style: none;
  margin: 0 0 var(--space-1); font-family: var(--font-mono);
  font-size: var(--text-caption); color: var(--dm-ink-dim);
}
.answer-sources-title::-webkit-details-marker { display: none; }
.answer-sources-title::before { content: '▸'; font-size: var(--text-caption); transition: transform .15s ease; }
.answer-sources[open] .answer-sources-title::before { transform: rotate(90deg); }
.answer-source { display: block; width: 100%; text-align: left; border: 0; border-bottom: 1px solid var(--dm-line); border-radius: 0; background: transparent; padding: var(--space-2) 0; font-size: var(--text-caption); color: var(--dm-red-deeper); cursor: pointer; }
.answer-source:hover { border-color: var(--dm-red); }
.suggestions { display: flex; gap: var(--space-4); flex-wrap: wrap; }

@media (max-width: 1023px) {
  /* 窄屏搜索框占满一行；索引行收成两列（内容 + 箭头） */
  .stage-toolbar .search-bar { align-self: stretch; width: 100%; }
  .record-row .record-overview { grid-template-columns: 36px minmax(0, 1fr) 24px; }
  .record-row .person-card { grid-template-columns: 36px minmax(0, 1fr) 24px; }
  .record-row .entry-kind, .record-row .record-name { grid-column: 2; }
  .record-row .record-summary, .record-row .summary-toggle { grid-column: 2; }
  .record-row .row-arrow { grid-column: 3; }
}
@media (max-width: 767px) {
  /* 窄屏改为接近全屏的抽屉，不再让主内容缩放让位（空间不足，沿用滑入 + 遮罩） */
  .ask-drawer { top: 0; width: min(100vw, 420px); }
  .ask-scrim { inset: 0; }
  .drawer-resizer { display: none; }
  .page-body.is-pushed { margin-right: 0; transform: none; }
  /* 窄屏：索引行收成单列，序号让位给内容，搜索框占满整行 */
  .record-row .record-overview { grid-template-columns: minmax(0, 1fr); }
  .record-row .record-index, .record-row .person-card .record-index { display: none; }
  .record-row .entry-kind, .record-row .record-name,
  .record-row .record-summary, .record-row .summary-toggle { grid-column: 1; grid-row: auto; }
  .record-row .row-arrow { display: none; }
  .fact-quote { font-size: var(--text-meta); }
}

  /* —— 本栏目视图切换：下划线选中态，与全站顶栏导航同一套语言；
     不再用朱砂实心块，避免与搜索 CTA 的强调方式混在一起 —— */
  .view-switch {
    display: flex; flex-wrap: wrap; gap: var(--space-2) var(--space-4);
    border-bottom: 1px solid var(--dm-line);
  }
  .view-btn {
    border: 0; border-bottom: 2px solid transparent;
    padding: var(--space-2) var(--space-1);
    background: transparent; color: var(--dm-ink-dim);
    font-size: var(--text-meta); cursor: pointer;
    transition: color var(--dm-transition), border-color var(--dm-transition);
  }
  .view-btn:hover { color: var(--dm-ink); }
  .view-btn.active {
    color: var(--dm-red-deeper); font-weight: var(--fw-semibold);
    border-bottom-color: var(--dm-red);
  }
  .view-btn:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; border-radius: var(--radius-1); }

  /* —— 时间轴：一条贯穿全部年份的主轴；年份是大节点，事件是挂在轴上的小刻度 —— */
  .timeline-groups {
    /* 轴与卡片的几何关系只在这组变量里定义，断点处改变量即可，连接线自动跟随 */
    --tl-label: 88px;
    --tl-gap: 12px;
    --tl-rail: 32px;
    --tl-card-x: calc(var(--tl-label) + var(--tl-gap) * 2 + var(--tl-rail));
    --tl-axis-x: calc(var(--tl-label) + var(--tl-gap) + var(--tl-rail) / 2);
    position: relative;
    display: flex; flex-direction: column; gap: var(--space-6);
    transition: opacity 180ms var(--dm-ease);
  }
  .timeline-axis {
    position: absolute; top: 10px; bottom: 10px;
    left: calc(var(--tl-axis-x) - 1px); width: 2px;
    background: var(--dm-line);
  }
  .year-group {
    position: relative; display: grid;
    grid-template-columns: var(--tl-label) var(--tl-rail) minmax(0, 1fr);
    column-gap: var(--tl-gap);
  }
  /* 年份水印：把右侧留白变成节奏，而不是一条拉满的文字行 */
  .year-group::after {
    content: attr(data-year);
    position: absolute; right: var(--space-4); top: var(--space-1);
    font-family: var(--dm-font-display); font-size: 88px; font-weight: var(--fw-bold);
    line-height: 1; color: var(--dm-red-wash); pointer-events: none; user-select: none;
  }
  .year-heading {
    display: flex; flex-direction: column; align-items: flex-end; gap: var(--space-1);
    margin: 0; padding-top: 2px;
  }
  .year-value { font-family: var(--font-mono); font-size: var(--text-h2); font-weight: var(--fw-bold); color: var(--dm-red-deeper); white-space: nowrap; }
  .year-count { font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
  .year-rail { display: flex; justify-content: center; padding-top: 6px; }
  .year-tick {
    width: 14px; height: 14px; border-radius: 50%;
    border: 3px solid var(--dm-red-deeper); background: var(--dm-bg-elev);
    box-shadow: 0 0 0 4px var(--dm-bg); /* 压住主轴，年份节点一眼可辨 */
  }
  /* 与年份大节点拉开距离，两个刻度点不叠在一起 */
  .year-items { list-style: none; margin: var(--space-5) 0 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-2); }
  .year-item { position: relative; min-width: 0; padding-top: 2px; }
  /* 事件刻度骑在主轴上，再用细连接线接到卡片；不靠颜色单独表意 */
  .year-item::before {
    content: ''; position: absolute;
    left: calc(var(--tl-axis-x) - var(--tl-card-x) - 4px); top: 24px;
    width: 8px; height: 8px; border-radius: 50%;
    background: var(--dm-red-deeper); box-shadow: 0 0 0 3px var(--dm-bg);
  }
  .year-item::after {
    content: ''; position: absolute;
    left: calc(var(--tl-axis-x) - var(--tl-card-x) + 4px); top: 27px;
    width: calc(var(--tl-card-x) - var(--tl-axis-x) - 4px); height: 1px;
    background: var(--dm-line);
  }
  .year-card {
    position: relative; z-index: 1;
    display: flex; flex-direction: column; gap: var(--space-1);
    width: 100%; max-width: 62ch; text-align: left;
    padding: var(--space-3) var(--space-4);
    background: var(--dm-bg-elev); border: 1px solid var(--dm-line);
    border-radius: var(--radius-1); cursor: pointer;
    transition: transform var(--dm-transition), border-color var(--dm-transition), box-shadow var(--dm-transition);
  }
  .year-card:hover, .year-card:focus-visible { transform: translateY(var(--dm-card-lift)); border-color: var(--dm-red-deeper); box-shadow: var(--dm-shadow); }
  .year-card:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
  .year-date {
    align-self: flex-start; font-family: var(--font-mono);
    font-size: var(--text-caption); letter-spacing: 0.04em;
    color: var(--dm-red-deeper); border-bottom: 1px solid var(--dm-red-wash);
  }
  .year-card-name { font-family: var(--dm-font-display); font-size: var(--text-h2); font-weight: var(--fw-semibold); color: var(--dm-ink); }
  .year-card-fact { font-size: var(--text-meta); color: var(--dm-ink-dim); line-height: 1.5; overflow-wrap: anywhere; }
  .year-card-fact b { color: var(--dm-red); font-weight: var(--fw-medium); }
  .year-card-source { font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }

  /* —— 人物墙：档案照网格，头像固定尺寸防 CLS，整块可点 —— */
  .people-wall {
    display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: var(--space-4);
    align-items: stretch;
    transition: opacity 180ms var(--dm-ease);
  }
  .person-tile {
    display: flex; flex-direction: column;
    min-width: 0; padding: var(--space-4);
    background: var(--dm-bg-elev); border: 1px solid var(--dm-line);
    border-radius: var(--radius-1); cursor: pointer;
    transition: transform var(--dm-transition), border-color var(--dm-transition), box-shadow var(--dm-transition);
  }
  .person-tile:hover, .person-tile:focus-visible { transform: translateY(var(--dm-card-lift)); border-color: var(--dm-red-deeper); box-shadow: var(--dm-shadow); }
  .person-tile:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
  /* 统一正方形档案照：原图比例各异，由固定画幅 + object-fit 统一，避免墙面上大小不一 */
  .person-tile-portrait { width: 80px; height: 80px; margin-bottom: var(--space-3); overflow: hidden; background: var(--paper-muted); border: 1px solid var(--dm-line); }
  .person-tile-portrait img { display: block; width: 80px; height: 80px; object-fit: cover; filter: grayscale(1); transition: filter 240ms var(--dm-transition); }
  .person-tile:hover .person-tile-portrait img, .person-tile:focus-visible .person-tile-portrait img { filter: none; }
  .person-tile .person-placeholder { width: 80px; height: 80px; }
  .person-tile-name { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); font-weight: var(--fw-semibold); color: var(--dm-ink); overflow-wrap: anywhere; }
  .person-tile-life { margin: var(--space-1) 0 0; font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-gold); }
  .person-tile-summary {
    margin: auto 0 0; padding-top: var(--space-2);
    font-size: var(--text-meta); line-height: 1.5; color: var(--dm-ink-dim);
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 3; overflow: hidden;
  }

  /* —— 地图降级：省份索引 —— */
  .atlas-note, .graph-note {
    margin: 0 0 var(--space-4); padding: var(--space-2) var(--space-3);
    border-left: 2px solid var(--dm-gold); background: var(--paper-muted);
    font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim);
  }
  .atlas-view { display: flex; flex-direction: column; gap: var(--space-6); }
  /* 地理分布示意：无坐标数据的诚实降级，中心点只表达相对方位与数量 */
  .geo-panel { margin-bottom: var(--space-2); }
  .geo-map {
    display: block; width: 100%; max-width: 900px; height: auto;
    border: 1px solid var(--dm-line); border-radius: var(--dm-radius);
    background:
      linear-gradient(to right, transparent calc(50% - 0.5px), var(--dm-line) 50%, transparent calc(50% + 0.5px)),
      linear-gradient(to bottom, transparent calc(50% - 0.5px), var(--dm-line) 50%, transparent calc(50% + 0.5px)),
      var(--paper-muted);
  }
  .geo-point circle { fill: var(--dm-red-wash); stroke: var(--dm-red-deeper); stroke-width: 1.5; }
  .geo-point text { font-family: var(--font-mono); font-size: 13px; fill: var(--dm-ink); text-anchor: middle; }
  .geo-legend { margin: var(--space-2) 0 0; font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
  .province-head {
    display: flex; align-items: baseline; gap: var(--space-3);
    margin: 0 0 var(--space-3); padding-bottom: var(--space-2);
    border-bottom: 1px solid var(--dm-line);
  }
  .province-name { font-family: var(--dm-font-display); font-size: var(--text-h2); font-weight: var(--fw-semibold); color: var(--dm-red-deeper); }
  .province-count { font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }
  .province-items { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: var(--space-2); }
  .atlas-card {
    display: flex; flex-direction: column; gap: var(--space-1); text-align: left;
    min-width: 0; padding: var(--space-3);
    background: var(--dm-bg-elev); border: 1px solid var(--dm-line); border-radius: var(--radius-1);
    cursor: pointer; transition: transform var(--dm-transition), border-color var(--dm-transition), box-shadow var(--dm-transition);
  }
  .atlas-card:hover, .atlas-card:focus-visible { transform: translateY(var(--dm-card-lift)); border-color: var(--dm-red-deeper); box-shadow: var(--dm-shadow); }
  .atlas-card:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
  .atlas-card-name { font-size: var(--text-meta); color: var(--dm-ink); font-weight: var(--fw-medium); overflow-wrap: anywhere; }
  .atlas-card-source { font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }

  /* —— 精神图谱：SVG 关系图 —— */
  .graph-view { overflow-x: auto; }
  .graph-svg { display: block; width: 100%; min-width: 720px; }
  .graph-band { fill: transparent; }
  .graph-band.alt { fill: var(--paper-muted); opacity: 0.5; }
  .graph-edge { fill: none; stroke: var(--dm-line); stroke-width: 1.5; transition: stroke var(--dm-transition), stroke-width var(--dm-transition); }
  /* 谓词全是「主要内容」，常显只会变成噪音：聚焦某条边时才显示，并用线宽变化保证不靠颜色单独表意 */
  .graph-edge-label { fill: var(--dm-red); font-family: var(--font-mono); font-size: 11px; text-anchor: middle; opacity: 0; transition: opacity var(--dm-transition); }
  .graph-edge-group:hover .graph-edge-label,
  .graph-edge-group:focus-visible .graph-edge-label { opacity: 1; }
  .graph-edge-group:focus-visible { outline: none; }
  .graph-edge-group:focus-visible .graph-edge { stroke: var(--dm-red-deeper); stroke-width: 3; }
  .graph-edge-group:hover .graph-edge { stroke: var(--dm-red); }
  .graph-node { cursor: pointer; }
  .graph-node rect { fill: var(--dm-bg-elev); stroke: var(--dm-line); stroke-width: 1.5; }
  .graph-node.is-card rect { fill: var(--dm-red-wash); stroke: var(--dm-red-deeper); }
  .graph-node text { fill: var(--dm-ink); font-size: 12px; text-anchor: middle; }
  .graph-node.is-card text { fill: var(--dm-red-deeper); font-weight: var(--fw-medium); }
  .graph-node:focus-visible rect { outline: 2px solid var(--dm-focus); outline-offset: 2px; }

  /* —— 年表：表格形态 —— */
  .chronicle-note {
    margin: 0 0 var(--space-4); padding: var(--space-2) var(--space-3);
    border-left: 2px solid var(--dm-gold); background: var(--paper-muted);
    font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim);
  }
  .chronicle-table { width: 100%; border-collapse: collapse; font-size: var(--text-meta); }
  .chronicle-table th {
    padding: var(--space-2) var(--space-3); text-align: left;
    border-bottom: 2px solid var(--dm-red-deeper); color: var(--dm-ink); font-weight: var(--fw-medium);
  }
  .chronicle-row { cursor: pointer; transition: background var(--dm-transition); }
  .chronicle-row:hover, .chronicle-row:focus-visible { background: var(--dm-red-wash); }
  .chronicle-row:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: -2px; }
  .chronicle-table td { padding: var(--space-3); border-bottom: 1px solid var(--dm-line); vertical-align: top; line-height: 1.5; }
  .chronicle-date { font-family: var(--font-mono); color: var(--dm-red-deeper); white-space: nowrap; }
  .chronicle-text { color: var(--dm-ink); }
  .chronicle-name { display: block; margin-bottom: var(--space-1); font-family: var(--dm-font-display); color: var(--dm-red-deeper); }
  .chronicle-source { font-family: var(--font-mono); font-size: var(--text-caption); color: var(--dm-ink-dim); }

  @media (max-width: 1023px) {
    .people-wall { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .province-items { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    /* 断点只改轴的几何变量，年份节点与事件连接线自动跟着移动 */
    .timeline-groups { --tl-label: 72px; --tl-gap: 8px; --tl-rail: 24px; }
  }
  @media (max-width: 767px) {
    .people-wall { grid-template-columns: 1fr; }
    .timeline-groups { --tl-label: 56px; --tl-gap: 6px; --tl-rail: 20px; }
    .year-value { font-size: var(--text-meta); }
    .province-items { grid-template-columns: 1fr; }
  }
</style>
