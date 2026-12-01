<script setup lang="ts">
// 红色足迹地图：两条真实行军轨迹（中央红军 / 红二十五军）按时间连线播放，
// 支持自动播放、时间滑杆、键盘快捷键、统计面板、独立地标分层、点击回链出处引文。
// 数据逐字取自 backend/data/redtrace.db（src/data/red-history.ts），坐标为示意位置。
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { createReveal, motionContext } from '../lib/motion'
import {
  ERA_LABELS,
  RED_SITES,
  RED_TRAILS,
  type Era,
  type MapSite,
  type TrailStop,
} from '../data/red-history'

const router = useRouter()
const mapRef = ref<HTMLElement | null>(null)
const selectedSite = ref<MapSite | null>(null)
let ctx: ReturnType<typeof motionContext> = null

// ── 播放状态 ────────────────────────────────────────────────────────────────
// allStops 按时间排序，是播放与统计的唯一真源；轨迹线只画当前 trail 的 stops。
interface RankedStop extends TrailStop { trailId: string; trailName: string; colorToken: string }
const allStops: RankedStop[] = RED_TRAILS.flatMap((t) =>
  t.stops.map((s) => ({ ...s, trailId: t.id, trailName: t.name, colorToken: t.colorToken })),
).sort((a, b) => a.year - b.year || a.date.localeCompare(b.date, 'zh-CN'))

const cursor = ref(0) // 当前已播放到的站点索引（含），-1 表示尚未开始
const playing = ref(false)
const activeTrail = ref<string | null>(null) // null = 全部轨迹
let timer: ReturnType<typeof setInterval> | null = null

const PLAY_INTERVAL_MS = 1600

const visibleStops = computed(() =>
  cursor.value < 0 ? [] : allStops.slice(0, cursor.value + 1),
)
const currentStop = computed<RankedStop | null>(() =>
  cursor.value >= 0 ? allStops[cursor.value] ?? null : null,
)
const stats = computed(() => {
  const reached = visibleStops.value
  const provinces = new Set(reached.map((s) => provinceOf(s.name)))
  return {
    reached: reached.length,
    total: allStops.length,
    provinces: provinces.size,
    year: currentStop.value?.year ?? '—',
  }
})

function provinceOf(name: string): string {
  if (name.includes('于都') || name.includes('何家冲') || name.includes('独树镇')) return '赣豫'
  if (name.includes('会宁') || name.includes('吴起') || name.includes('俄界') || name.includes('榜罗')) return '甘陕'
  if (name.includes('永坪') || name.includes('延安')) return '陕'
  if (name.includes('兴隆')) return '宁'
  if (name.includes('泾川') || name.includes('龙驹寨')) return '甘'
  return name.slice(0, 2)
}

function stopActive(stop: RankedStop): boolean {
  return cursor.value >= allStops.findIndex((s) => s.id === stop.id)
}

// ── 播放控制 ────────────────────────────────────────────────────────────────
function play() {
  if (cursor.value >= allStops.length - 1) cursor.value = -1
  playing.value = true
}
function pause() {
  playing.value = false
}
function toggle() {
  playing.value ? pause() : play()
}
function step(delta: number) {
  pause()
  cursor.value = Math.max(0, Math.min(allStops.length - 1, cursor.value + delta))
}
function seek(value: number) {
  pause()
  cursor.value = value
}
function onSlider(e: Event) {
  seek(Number((e.target as HTMLInputElement).value))
}
function onKey(e: KeyboardEvent) {
  const tag = (e.target as HTMLElement)?.tagName
  if (tag === 'INPUT' || tag === 'TEXTAREA') return
  if (e.code === 'Space') { e.preventDefault(); toggle() }
  else if (e.code === 'ArrowRight') { e.preventDefault(); step(1) }
  else if (e.code === 'ArrowLeft') { e.preventDefault(); step(-1) }
  else if (e.code === 'Home') { e.preventDefault(); seek(0) }
  else if (e.code === 'End') { e.preventDefault(); seek(allStops.length - 1) }
}

watch(playing, (v) => {
  if (timer) { clearInterval(timer); timer = null }
  if (!v) return
  timer = setInterval(() => {
    if (cursor.value >= allStops.length - 1) { pause(); return }
    cursor.value += 1
  }, PLAY_INTERVAL_MS)
})

function askAbout(stop: { question: string }) {
  router.push({ name: 'ask', query: { q: stop.question } })
}

// ── SVG 坐标与轨迹路径 ───────────────────────────────────────────────────────
function px(x: number): number { return (x / 100) * 800 }
function py(y: number): number { return (y / 100) * 600 }

function trailPath(trailId: string): string {
  const trail = RED_TRAILS.find((t) => t.id === trailId)
  if (!trail) return ''
  return trail.stops.map((s, i) => `${i === 0 ? 'M' : 'L'} ${px(s.x)} ${py(s.y)}`).join(' ')
}

function trailReachedCount(trailId: string): number {
  if (cursor.value < 0) return 0
  return visibleStops.value.filter((s) => s.trailId === trailId).length
}

function isTrailVisible(trailId: string): boolean {
  return activeTrail.value === null || activeTrail.value === trailId
}
function siteEraClass(era: Era): string { return `site-${era}` }

onMounted(() => {
  window.addEventListener('keydown', onKey)
  const map = mapRef.value
  if (!map) return
  ctx = motionContext(map)
  ctx?.add(() => { createReveal(map, { y: 16 }) })
})
onUnmounted(() => {
  window.removeEventListener('keydown', onKey)
  if (timer) clearInterval(timer)
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <section ref="mapRef" class="map-page" aria-labelledby="map-title">
    <header class="page-head">
      <p class="console-eyebrow" aria-label="红色足迹地图"></p>
      <h1 id="map-title" class="page-title">红色足迹地图</h1>
      <p class="page-sub">依据已登记来源中的史实条目，按时间顺序重走中央红军与红二十五军的长征路线。点位与连线为示意位置，可点击回链逐字引文与出处。</p>
    </header>

    <!-- 播放控制条 -->
    <div class="player" role="group" aria-label="时间轴播放控制">
      <button type="button" class="play-btn" :aria-label="playing ? '暂停时间轴' : '播放时间轴'" :aria-pressed="playing" @click="toggle">
        <svg v-if="playing" viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
          <rect x="5" y="4" width="5" height="16" rx="1" /><rect x="14" y="4" width="5" height="16" rx="1" />
        </svg>
        <svg v-else viewBox="0 0 24 24" width="18" height="18" fill="currentColor" aria-hidden="true">
          <path d="M7 4.5v15a1 1 0 0 0 1.54.84l11-7.5a1 1 0 0 0 0-1.68l-11-7.5A1 1 0 0 0 7 4.5Z" />
        </svg>
      </button>
      <input
        class="timeline-range"
        type="range"
        min="0"
        :max="allStops.length - 1"
        step="1"
        :value="Math.max(0, cursor)"
        :aria-valuenow="Math.max(0, cursor)"
        aria-label="时间轴定位"
        @input="onSlider"
      />
      <span class="player-progress tabular" aria-live="polite">
        {{ cursor < 0 ? '未开始' : `${currentStop?.date ?? ''} · ${cursor + 1}/${allStops.length}` }}
      </span>
      <span class="player-hint">空格播放 / ←→ 切换</span>
    </div>

    <!-- 统计面板 -->
    <div class="stats" aria-label="实时统计">
      <div class="stat"><span class="stat-value tabular">{{ stats.reached }}</span><span class="stat-label">已到达站点</span></div>
      <div class="stat"><span class="stat-value tabular">{{ stats.provinces }}</span><span class="stat-label">涉及区域</span></div>
      <div class="stat"><span class="stat-value tabular">{{ stats.total }}</span><span class="stat-label">史实站点总数</span></div>
      <div class="stat"><span class="stat-value tabular">{{ stats.year }}</span><span class="stat-label">当前年份</span></div>
    </div>

    <!-- 轨迹切换 -->
    <div class="trail-tabs" role="group" aria-label="轨迹筛选">
      <button type="button" class="trail-tab" :class="{ active: activeTrail === null }" @click="activeTrail = null">全部轨迹</button>
      <button
        v-for="t in RED_TRAILS"
        :key="t.id"
        type="button"
        class="trail-tab"
        :class="{ active: activeTrail === t.id }"
        @click="activeTrail = t.id"
      >
        {{ t.name }}
      </button>
    </div>

    <div class="map-layout">
      <div class="map-frame">
        <svg viewBox="0 0 800 600" class="map-svg" role="img" aria-label="中国示意轮廓与红色足迹轨迹">
          <path
            class="land"
            d="M138 150 L196 104 L262 120 L318 92 L372 116 L430 96 L492 118 L548 96 L604 132 L652 150 L676 196 L640 224 L666 262 L628 300 L650 344 L604 372 L586 420 L540 452 L508 500 L466 486 L430 518 L390 488 L346 508 L304 470 L262 452 L226 410 L184 386 L160 340 L132 300 L150 258 L116 220 L138 150 Z"
          />
          <path class="land-ridge" d="M196 104 L262 120 L318 92 L372 116 L430 96 L492 118 L548 96" fill="none" />
          <path class="land-ridge" d="M226 410 L262 452 L304 470 L346 508 L390 488 L430 518" fill="none" />

          <!-- 轨迹线：暗底 + 已到达高亮 -->
          <g v-for="t in RED_TRAILS" :key="`line-${t.id}`" :class="{ 'trail-muted': !isTrailVisible(t.id) }">
            <path class="trail-base" :d="trailPath(t.id)" fill="none" :stroke="`var(${t.colorToken})`" />
            <path
              class="trail-progress"
              :d="trailPath(t.id)"
              fill="none"
              :stroke="`var(${t.colorToken})`"
              :stroke-dasharray="1000"
              :stroke-dashoffset="1000 - (trailReachedCount(t.id) / Math.max(1, t.stops.length - 1)) * 1000"
            />
          </g>

          <!-- 轨迹站点 -->
          <g
            v-for="stop in allStops"
            :key="`stop-${stop.id}`"
            class="point"
            :class="[`trail-${stop.trailId}`, { reached: stopActive(stop), active: currentStop?.id === stop.id, muted: !isTrailVisible(stop.trailId) }]"
            :transform="`translate(${px(stop.x)} ${py(stop.y)})`"
            tabindex="0"
            role="button"
            :aria-label="`${stop.name}，${stop.date}，${stop.detail}`"
            @click="cursor = allStops.findIndex((s) => s.id === stop.id)"
            @keydown.enter.prevent="cursor = allStops.findIndex((s) => s.id === stop.id)"
          >
            <circle class="pulse pulse-outer" r="20" />
            <circle class="pulse pulse-inner" r="13" />
            <circle class="dot" r="6" :fill="`var(${stop.colorToken})`" />
            <!-- 标签交替上下错开，缓解西北密集区重叠 -->
            <text class="point-label" :x="12" :y="allStops.indexOf(stop) % 2 === 0 ? -12 : 20">{{ stop.name }}</text>
          </g>

          <!-- 独立地标 -->
          <g
            v-for="site in RED_SITES"
            :key="`site-${site.id}`"
            class="point site-point"
            :class="[siteEraClass(site.era)]"
            :transform="`translate(${px(site.x)} ${py(site.y)})`"
            tabindex="0"
            role="button"
            :aria-label="`${site.name}，${site.date}，${site.detail}`"
            @click="cursor = -1; selectedSite = site"
            @keydown.enter.prevent="cursor = -1; selectedSite = site"
          >
            <circle class="site-diamond" r="5" />
            <text class="point-label" x="11" y="-9">{{ site.name }}</text>
          </g>
        </svg>
        <div class="map-note">轮廓与坐标均为示意，非精确测绘；史实文本逐字取自已登记来源。</div>
      </div>

      <aside class="detail-pane" aria-live="polite">
        <h2 class="pane-title">史实详情</h2>
        <template v-if="currentStop">
          <article class="detail-card">
            <div class="card-top">
              <span class="era-badge">{{ ERA_LABELS.longmarch }}</span>
            </div>
            <h3>{{ currentStop.name }} <span class="detail-date tabular">{{ currentStop.date }}</span></h3>
            <p class="detail-desc">{{ currentStop.detail }}</p>
            <blockquote class="quote">“{{ currentStop.quote }}”</blockquote>
            <div class="card-actions">
              <button type="button" class="ask-btn" @click="askAbout(currentStop)">就此事提问 →</button>
              <span class="card-id tabular">card #{{ currentStop.cardId }}</span>
            </div>
          </article>
        </template>
        <template v-else-if="selectedSite">
          <article class="detail-card">
            <div class="card-top">
              <span class="era-badge">{{ ERA_LABELS[selectedSite.era] }}</span>
            </div>
            <h3>{{ selectedSite.name }} <span class="detail-date tabular">{{ selectedSite.date }}</span></h3>
            <p class="detail-desc">{{ selectedSite.detail }}</p>
            <blockquote class="quote">“{{ selectedSite.quote }}”</blockquote>
            <div class="card-actions">
              <button type="button" class="ask-btn" @click="askAbout(selectedSite)">就此事提问 →</button>
              <span class="card-id tabular">card #{{ selectedSite.cardId }}</span>
            </div>
          </article>
        </template>
        <p v-else class="pane-empty">点击播放或地图上的点位，查看对应史实与逐字引文。</p>

        <div class="legend">
          <h3 class="legend-title">图例</h3>
          <p class="legend-row"><span class="legend-line red"></span>中央红军长征</p>
          <p class="legend-row"><span class="legend-line amber"></span>红二十五军长征</p>
          <p class="legend-row"><span class="legend-diamond"></span>独立地标（按阶段着色）</p>
        </div>
      </aside>
    </div>
  </section>
</template>

<style scoped>
.map-page { display: flex; flex-direction: column; gap: var(--space-6); }
.page-head { display: flex; flex-direction: column; gap: var(--space-2); }
.console-eyebrow { margin: 0; font-size: var(--text-caption); letter-spacing: 0.3em; color: var(--dm-gold); text-transform: uppercase; }
.console-eyebrow::before { content: 'RED FOOTPRINT ATLAS'; }
.page-title { font-family: var(--dm-font-display); font-size: var(--text-display); line-height: var(--line-height-display); font-weight: var(--fw-bold); color: var(--dm-ink); margin: 0; text-shadow: 0 0 22px var(--dm-glow-red); }
.page-sub { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink-dim); }

.player { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-3) var(--space-4); background: var(--dm-bg-glass); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); }
.play-btn { flex: none; width: 44px; height: 44px; display: grid; place-items: center; border-radius: 50%; border: 1px solid var(--dm-red); background: var(--dm-red-deeper); color: var(--dm-ink); cursor: pointer; box-shadow: 0 0 18px var(--dm-glow-red); transition: background var(--dm-transition), transform var(--dm-transition), box-shadow var(--dm-transition); }
.play-btn:hover { background: var(--dm-red); transform: scale(1.06); box-shadow: 0 0 26px var(--dm-glow-red); }
.play-btn:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 3px; }
.timeline-range { flex: 1; min-width: 80px; height: 6px; accent-color: var(--dm-red); cursor: pointer; }
.timeline-range:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 4px; }
.player-progress { font-size: var(--text-meta); color: var(--dm-ink); min-width: 160px; text-align: right; }
.player-hint { font-size: var(--text-caption); color: var(--dm-ink-dim); white-space: nowrap; }

.stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: var(--space-3); }
.stat { display: flex; flex-direction: column; align-items: center; gap: var(--space-1); padding: var(--space-4); background: var(--dm-bg-glass); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); }
.stat-value { font-family: var(--dm-font-display); font-size: var(--text-h1); font-weight: var(--fw-bold); color: var(--dm-gold); text-shadow: 0 0 12px var(--dm-glow-gold); }
.stat-label { font-size: var(--text-caption); color: var(--dm-ink-dim); }

.trail-tabs { display: flex; gap: var(--space-2); }
.trail-tab { font-size: var(--text-meta); padding: var(--space-2) var(--space-4); min-height: 36px; background: transparent; border: 1px solid var(--dm-line); border-radius: 999px; color: var(--dm-ink-dim); cursor: pointer; transition: color var(--dm-transition), border-color var(--dm-transition), background var(--dm-transition); }
.trail-tab:hover { color: var(--dm-ink); border-color: var(--dm-red); background: var(--dm-red-wash); }
.trail-tab:focus-visible, .era-tab:focus-visible, .ask-btn:focus-visible, .ask-link:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
.trail-tab.active { color: var(--dm-ink); border-color: var(--dm-red); background: var(--dm-red-deeper); }

.map-layout { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: var(--space-6); align-items: start; }
.map-frame { position: relative; background: var(--dm-bg-glass); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); box-shadow: var(--dm-shadow); overflow: hidden; }
.map-svg { width: 100%; height: auto; display: block; }
.map-note { position: absolute; left: var(--space-3); bottom: var(--space-3); font-size: var(--text-caption); color: var(--dm-ink-dim); background: var(--dm-bg-glass); padding: var(--space-1) var(--space-2); border-radius: var(--radius-1); }
.land { fill: var(--dm-bg-elev); stroke: var(--dm-line); stroke-width: 2; filter: drop-shadow(0 12px 32px var(--dm-glow-red)); }
.land-ridge { stroke: var(--dm-line); stroke-width: 1; stroke-dasharray: 4 6; opacity: 0.6; }
.trail-muted { opacity: 0.12; }
.trail-base { stroke-width: 2; opacity: 0.28; stroke-dasharray: 6 8; }
.trail-progress { stroke-width: 3.5; stroke-linecap: round; opacity: 0.95; filter: drop-shadow(0 0 6px currentColor); transition: stroke-dashoffset 0.7s ease; }
.point { cursor: pointer; }
.point:focus-visible .dot { stroke: var(--dm-focus); stroke-width: 3.5; }
.point .pulse { transform-box: fill-box; transform-origin: center; }
.point.reached .pulse { animation: dm-pulse 2s ease-in-out infinite; }
.point .pulse-outer { fill: var(--dm-glow-red); }
.point .pulse-inner { fill: var(--dm-glow-gold); }
.point:not(.reached) .pulse { opacity: 0; }
.point .dot { stroke: var(--dm-ink); stroke-width: 1.5; opacity: 0.35; transition: opacity 0.4s; }
.point.reached .dot { opacity: 1; }
.point.active .dot { stroke-width: 3; filter: drop-shadow(0 0 10px var(--dm-glow-red)); }
.point.muted { opacity: 0.15; }
.site-point .site-diamond { fill: var(--dm-gold); transform: rotate(45deg); transform-box: fill-box; transform-origin: center; }
.site-point.site-civilwar .site-diamond { fill: var(--dm-red); }
.site-point.site-resistance .site-diamond { fill: var(--dm-amber); }
.site-point.site-contemporary .site-diamond { fill: var(--dm-cyan); }
.point-label { fill: var(--dm-ink); font-size: 14px; font-family: var(--dm-font-display); pointer-events: none; }
.point.active .point-label { fill: var(--dm-gold); }

.detail-pane { display: flex; flex-direction: column; gap: var(--space-4); background: var(--dm-bg-glass); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); padding: var(--space-6); }
.pane-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); color: var(--dm-ink); }
.detail-card { display: flex; flex-direction: column; gap: var(--space-3); padding: var(--space-4); border: 1px solid var(--dm-red-dim); border-radius: var(--dm-radius); background: var(--dm-bg-elev); }
.card-top { display: flex; justify-content: space-between; gap: var(--space-2); }
.era-badge { font-size: var(--text-caption); border: 1px solid var(--dm-line); border-radius: var(--radius-1); padding: var(--space-1) var(--space-2); }
.era-badge { color: var(--dm-gold); }
.detail-card h3 { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); color: var(--dm-ink); }
.detail-date { font-size: var(--text-caption); color: var(--dm-ink-dim); font-weight: var(--fw-normal); margin-left: var(--space-2); }
.detail-desc { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink-dim); }
.quote { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink); border-left: 3px solid var(--dm-red); padding-left: var(--space-3); font-family: var(--dm-font-display); }
.card-actions { display: flex; align-items: center; justify-content: space-between; gap: var(--space-2); border-top: 1px solid var(--dm-line); padding-top: var(--space-3); }
.ask-btn { font-size: var(--text-meta); color: var(--dm-ink); background: var(--dm-red-deeper); border: 1px solid var(--dm-red); border-radius: var(--radius-1); padding: var(--space-2) var(--space-3); min-height: 36px; cursor: pointer; transition: background var(--dm-transition), transform var(--dm-transition); }
.ask-btn:hover { background: var(--dm-red); transform: translateY(-1px); }
.card-id { font-size: var(--text-caption); color: var(--dm-ink-dim); }
.pane-empty { margin: 0; font-size: var(--text-meta); color: var(--dm-ink-dim); }
.legend { display: flex; flex-direction: column; gap: var(--space-2); border-top: 1px solid var(--dm-line); padding-top: var(--space-4); }
.legend-title { margin: 0; font-size: var(--text-meta); font-weight: var(--fw-semibold); color: var(--dm-ink); }
.legend-row { margin: 0; display: flex; align-items: center; gap: var(--space-2); font-size: var(--text-caption); color: var(--dm-ink-dim); }
.legend-line { width: 22px; height: 3px; border-radius: 2px; }
.legend-line.red { background: var(--dm-red); }
.legend-line.amber { background: var(--dm-amber); }
.legend-diamond { width: 10px; height: 10px; background: var(--dm-gold); transform: rotate(45deg); }

@keyframes dm-pulse { 0%, 100% { transform: scale(1); opacity: 0.55; } 50% { transform: scale(1.6); opacity: 0.1; } }
@media (max-width: 1023px) { .map-layout { grid-template-columns: 1fr; } }
@media (max-width: 767px) {
  .stats { grid-template-columns: repeat(2, 1fr); }
  .player-hint { display: none; }
  .player-progress { min-width: 0; font-size: var(--text-caption); }
  .detail-pane { padding: var(--space-4); }
  .point-label { font-size: 18px; }
}
</style>
