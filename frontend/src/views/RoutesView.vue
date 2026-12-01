<script setup lang="ts">
// 研学路线页：滚动驱动的 SVG 路径绘制 + 站点叙事。
// 减法改造：砍掉镜头跟随圆点、展开全图转场与 450ms 缓动回落——它们是纯视觉炫技，
// 单页曾达 640 行动画数学。保留「路线随滚动逐段绘制 + 站点高亮」这条有信息量的主线。
// 站点高亮改由 ScrollTrigger 的进度映射到站点索引，无需再按路径长度采样求最近点。
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { createPathDraw, createStagger, motionContext, prefersReducedMotion } from '../lib/motion'
import { ROUTE_STOPS, SAMPLE_SOURCES, SOURCE_ARCHIVE } from '../data/samples'

const pageRef = ref<HTMLElement | null>(null)
const mapRef = ref<HTMLElement | null>(null)
const storyRef = ref<HTMLElement | null>(null)
let routePathEl: SVGPathElement | null = null

const activeIndex = ref(0)
const isStatic = ref(false)

const sourceById = new Map(SAMPLE_SOURCES.map((s) => [s.sourceId, s]))
const archiveById = new Map(SOURCE_ARCHIVE.map((a) => [a.sourceId, a]))
const stops = ROUTE_STOPS.map((s, i) => ({ ...s, index: i, tier: archiveById.get(s.sourceId)?.corpusTier ?? '补充' }))

function px(x: number): number { return (x / 100) * 800 }
function py(y: number): number { return (y / 100) * 600 }

// 路线 path：依次穿过各站点，用二次贝塞尔平滑转角。
const routeD = computed(() => {
  const pts = stops.map((s) => [px(s.x), py(s.y)] as const)
  if (pts.length === 0) return ''
  let d = `M ${pts[0][0]} ${pts[0][1]}`
  for (let i = 1; i < pts.length; i++) {
    const [px0, py0] = pts[i - 1]
    const [px1, py1] = pts[i]
    const mx = (px0 + px1) / 2
    const my = (py0 + py1) / 2
    d += ` Q ${px0} ${py0} ${mx} ${my}`
    if (i === pts.length - 1) d += ` T ${px1} ${py1}`
  }
  return d
})

let ctx: ReturnType<typeof motionContext> = null
let drawTween: ReturnType<typeof createPathDraw> = null
let observer: IntersectionObserver | null = null

function setRoutePath(el: unknown) {
  // jsdom 无 SVGPathElement 全局构造器，用能力检测代替 instanceof
  routePathEl = el && typeof (el as SVGPathElement).getTotalLength === 'function'
    ? (el as SVGPathElement)
    : null
}

onMounted(() => {
  const path = routePathEl
  if (!path || !storyRef.value || !mapRef.value) return

  // reduced-motion / 测试环境：路径完整显示，站点卡片保持可读
  if (prefersReducedMotion()) {
    isStatic.value = true
    return
  }

  // 站点高亮：观察站点卡片进入视口，取最靠上的可见卡片；不依赖路径长度采样或 ScrollTrigger 回调。
  if (typeof IntersectionObserver !== 'undefined') {
    observer = new IntersectionObserver(
      (entries) => {
        const visible = entries.filter((e) => e.isIntersecting)
        if (!visible.length) return
        visible.sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top)
        activeIndex.value = Number((visible[0].target as HTMLElement).dataset.index ?? 0)
      },
      { threshold: 0.4, rootMargin: '0px 0px -20% 0px' },
    )
    storyRef.value?.querySelectorAll('.stop-card').forEach((el, i) => {
      ;(el as HTMLElement).dataset.index = String(i)
      observer?.observe(el)
    })
  }

  ctx = motionContext(pageRef.value ?? mapRef.value)
  if (!ctx) {
    isStatic.value = true
    return
  }

  ctx.add(() => {
    const cards = Array.from(storyRef.value?.querySelectorAll('.stop-card') ?? [])
    createStagger(cards, { y: 24, stagger: 0.12 })
    // 叙事区很长，用工厂的 end 参数让路径绘制贯穿各段故事
    drawTween = createPathDraw(path, { trigger: storyRef.value!, end: 'bottom bottom' })
  })
})

onUnmounted(() => {
  observer?.disconnect()
  observer = null
  drawTween?.scrollTrigger?.kill()
  drawTween?.kill()
  drawTween = null
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <section ref="pageRef" class="routes-page" aria-labelledby="routes-title">
    <header class="page-head">
      <p class="eyebrow">溯源叙事 · 滚动长卷</p>
      <h1 id="routes-title" class="page-title">重走长征路</h1>
      <p class="page-sub">
        沿登记语料中真实出现的地名，逐站展开一段可滚动阅读的长征叙事。
        地图为程序化 SVG 示意图（非精确测绘），坐标为示意落点；每条记录均附来源档案编号。
      </p>
      <p class="progress-figures tabular">{{ activeIndex + 1 }} / {{ stops.length }} 站</p>
    </header>

    <div class="route-layout">
      <!-- 左侧 sticky 地图 -->
      <div ref="mapRef" class="map-frame">
        <div class="map-caption">
          <span class="caption-kicker">路线轨迹</span>
          <strong>{{ stops[activeIndex]?.name }}</strong>
        </div>
        <svg viewBox="0 0 800 600" class="map-svg" role="img" aria-label="长征叙事路线示意图：路线随右侧滚动逐段绘制">
          <path
            class="land"
            d="M138 150 L196 104 L262 120 L318 92 L372 116 L430 96 L492 118 L548 96 L604 132 L652 150 L676 196 L640 224 L666 262 L628 300 L650 344 L604 372 L586 420 L540 452 L508 500 L466 486 L430 518 L390 488 L346 508 L304 470 L262 452 L226 410 L184 386 L160 340 L132 300 L150 258 L116 220 L138 150 Z"
          />
          <path class="land-ridge" d="M196 104 L262 120 L318 92 L372 116 L430 96 L492 118 L548 96" fill="none" />
          <path class="land-ridge" d="M226 410 L262 452 L304 470 L346 508 L390 488 L430 518" fill="none" />
          <path class="route-ghost" :d="routeD" fill="none" />
          <path
            :ref="setRoutePath"
            class="route-line"
            :class="{ 'is-static': isStatic }"
            :d="routeD"
            fill="none"
          />
          <g
            v-for="stop in stops"
            :key="stop.sourceId + stop.name"
            class="stop-dot"
            :class="{ active: stop.index === activeIndex, reached: stop.index <= activeIndex, supplementary: stop.tier === '补充' }"
            :transform="`translate(${px(stop.x)} ${py(stop.y)})`"
          >
            <circle class="stop-halo" r="16" />
            <circle class="stop-core" r="5" />
            <text class="stop-label" x="11" y="-9">{{ stop.name }}</text>
          </g>
        </svg>
        <p class="map-foot">路线按语料原文出现的地名顺序绘制；绘制进度与右侧阅读进度同步。</p>
      </div>

      <!-- 右侧滚动叙事 -->
      <div ref="storyRef" class="story">
        <article
          v-for="stop in stops"
          :key="stop.sourceId + stop.name"
          class="stop-card"
          :class="{ current: stop.index === activeIndex }"
          :aria-current="stop.index === activeIndex ? 'step' : undefined"
        >
          <div class="stop-body">
            <span class="source-badge">{{ stop.tier }}语料</span>
            <h2 class="stop-title">{{ stop.name }}</h2>
            <p class="stop-detail">{{ stop.detail }}</p>
            <a
              v-if="sourceById.get(stop.sourceId)?.url"
              :href="sourceById.get(stop.sourceId)?.url ?? ''"
              target="_blank"
              rel="noopener noreferrer"
              class="source-link"
            >核验来源原文 →</a>
          </div>
        </article>
        <p class="story-end">— 路线终 — 数据来源：登记语料 S001–S005；郴州为当代档案归集地，非当年行军途经点。</p>
      </div>
    </div>
  </section>
</template>

<style scoped>
.routes-page { display: flex; flex-direction: column; gap: var(--space-8); }
.page-head { display: flex; flex-direction: column; gap: var(--space-3); }
.eyebrow { margin: 0; font-size: var(--text-caption); letter-spacing: 0.24em; color: var(--dm-cyan); }
.page-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-display); line-height: var(--line-height-display); font-weight: var(--fw-bold); color: var(--dm-ink); text-shadow: 0 0 18px var(--dm-glow-red); }
.page-sub { margin: 0; max-width: 68ch; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink-dim); }
.progress-figures { font-size: var(--text-caption); color: var(--dm-cyan); }

.route-layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(320px, 420px);
  gap: var(--space-8);
  align-items: start;
}
.map-frame {
  position: sticky;
  top: calc(var(--header-height) + var(--space-6));
  background: var(--dm-bg-glass);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  box-shadow: var(--dm-shadow);
  padding: var(--space-4);
  overflow: hidden;
  z-index: var(--z-base);
}
.map-caption { display: flex; align-items: baseline; gap: var(--space-3); margin-bottom: var(--space-2); font-family: var(--dm-font-display); }
.caption-kicker { font-size: var(--text-caption); letter-spacing: 0.18em; color: var(--dm-ink-dim); }
.map-caption strong { font-size: var(--text-h2); color: var(--dm-ink); }
.map-svg { width: 100%; height: auto; display: block; }
.map-foot { margin: var(--space-2) 0 0; font-size: var(--text-caption); color: var(--dm-ink-dim); }
.land { fill: var(--dm-bg-elev); stroke: var(--dm-line); stroke-width: 2; filter: drop-shadow(0 12px 32px var(--dm-glow-red)); }
.land-ridge { stroke: var(--dm-line); stroke-width: 1; stroke-dasharray: 4 6; opacity: 0.6; }
.route-ghost { stroke: var(--dm-line); stroke-width: 2; stroke-dasharray: 6 8; fill: none; }
.route-line { stroke: var(--dm-red); stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; filter: drop-shadow(0 0 8px var(--dm-glow-red)); }
.route-line.is-static { stroke-dasharray: none; stroke-dashoffset: 0; }
.stop-halo { fill: var(--dm-glow-red); opacity: 0.35; }
.stop-core { fill: var(--dm-red); stroke: var(--dm-ink); stroke-width: 1.5; }
.stop-dot.supplementary .stop-core { fill: var(--dm-cyan); }
.stop-dot.reached .stop-halo { fill: var(--dm-glow-amber); opacity: 0.55; }
.stop-dot.active .stop-core { stroke-width: 3; filter: drop-shadow(0 0 8px var(--dm-glow-red)); }
.stop-label { fill: var(--dm-ink); font-size: 14px; font-family: var(--dm-font-display); pointer-events: none; }
.stop-dot.active .stop-label { fill: var(--dm-red); }

.story { display: flex; flex-direction: column; gap: var(--space-12); padding-bottom: var(--space-16); }
.stop-card {
  display: block;
  min-height: 56vh;
  padding: var(--space-6);
  background: var(--dm-bg-glass);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  opacity: 0.62;
  transition: opacity 300ms ease, border-color 300ms ease, box-shadow 300ms ease, background 300ms ease;
}
.stop-card.current { opacity: 1; border-color: var(--dm-red); background: var(--dm-bg-elev); box-shadow: 0 0 24px var(--dm-glow-red); }
.stop-body { display: flex; flex-direction: column; gap: var(--space-3); }
.source-badge { align-self: flex-start; font-size: var(--text-caption); color: var(--dm-cyan); border: 1px solid var(--dm-line); border-radius: var(--radius-1); padding: var(--space-1) var(--space-2); }
.stop-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); line-height: var(--line-height-h2); color: var(--dm-ink); }
.stop-detail { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink-dim); }
.source-link { align-self: flex-start; font-size: var(--text-meta); color: var(--dm-red); text-decoration: none; }
.source-link:hover { color: var(--dm-ink); }
.story-end { margin: 0; font-size: var(--text-caption); color: var(--dm-ink-dim); border-top: 1px solid var(--dm-line); padding-top: var(--space-4); }

@media (max-width: 1024px) {
  .route-layout { grid-template-columns: 1fr; }
  .map-frame { position: relative; top: auto; height: 46vh; min-height: 320px; display: flex; flex-direction: column; justify-content: center; }
  .map-svg { max-height: 100%; }
  .stop-card { min-height: 40vh; }
}
@media (max-width: 767px) {
  .routes-page { gap: var(--space-6); }
  .route-layout { gap: var(--space-6); }
  .map-frame { height: 34vh; min-height: 240px; padding: var(--space-2); }
  .map-foot { display: none; }
  .stop-card { min-height: 0; padding: var(--space-4); }
  .story { gap: var(--space-4); }
  .stop-label { font-size: 18px; }
}
</style>
