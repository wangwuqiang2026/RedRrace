<script setup lang="ts">
// 红色党史时间轴：按史实发生时间排序（数据源 src/data/red-history.ts，逐字取自数据库），
// 节点带逐字引文与出处徽标，可按阶段筛选；保留 SVG 曲线描绘 + 逐个点亮 + 数字滚动。
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  createPathDraw,
  motionContext,
  prefersReducedMotion,
} from '../lib/motion'
import { ERA_LABELS, RED_TIMELINE_EVENTS, type Era } from '../data/red-history'

const router = useRouter()
const containerRef = ref<HTMLElement | null>(null)
const pathRef = ref<SVGPathElement | null>(null)
const nodeRefs = ref<HTMLElement[]>([])
const activeIndex = ref<number>(-1)
const activeEra = ref<Era | null>(null)
let ctx: ReturnType<typeof motionContext> = null
let observer: IntersectionObserver | null = null

const events = computed(() =>
  activeEra.value ? RED_TIMELINE_EVENTS.filter((e) => e.era === activeEra.value) : RED_TIMELINE_EVENTS,
)

function setNodeRef(el: HTMLElement | null, i: number) {
  if (el) nodeRefs.value[i] = el
}
function askAbout(title: string) {
  router.push({ name: 'ask', query: { q: `${title}的史实依据是什么？` } })
}

function setupMotion() {
  const container = containerRef.value
  if (!container) return
  ctx?.revert()
  ctx = motionContext(container)
  if (!ctx) return

  const path = pathRef.value
  if (path) ctx.add(() => { createPathDraw(path, { trigger: container }) })

  observer?.disconnect()
  const lit = new Set<number>()
  if (typeof IntersectionObserver !== 'undefined' && !prefersReducedMotion()) {
    observer = new IntersectionObserver(
      (entries) => {
        for (const entry of entries) {
          const idx = Number((entry.target as HTMLElement).dataset.index)
          if (!entry.isIntersecting || lit.has(idx)) continue
          lit.add(idx)
          activeIndex.value = Math.max(activeIndex.value, idx)
          ;(entry.target as HTMLElement).classList.add('is-lit')
          observer?.unobserve(entry.target)
        }
      },
      { threshold: 0.35, rootMargin: '0px 0px -8% 0px' },
    )
    nodeRefs.value.forEach((node) => observer?.observe(node))
  } else {
    nodeRefs.value.forEach((node) => node.classList.add('is-lit'))
    activeIndex.value = events.value.length - 1
  }
}

watch(activeEra, () => {
  activeIndex.value = -1
  nodeRefs.value = []
  requestAnimationFrame(() => setupMotion())
})

onMounted(setupMotion)
onUnmounted(() => {
  observer?.disconnect()
  observer = null
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <section ref="containerRef" class="timeline-page" aria-labelledby="timeline-title">
    <header class="page-head">
      <p class="console-eyebrow" aria-label="党史脉络"></p>
      <h1 id="timeline-title" class="page-title">红色历史脉络</h1>
      <p class="page-sub">按史实发生年份排列，逐条附逐字引文与出处；节点可回链登记来源并跳转问答。</p>
    </header>

    <div class="era-tabs" role="group" aria-label="阶段筛选">
      <button type="button" class="era-tab" :class="{ active: activeEra === null }" @click="activeEra = null">全部</button>
      <button
        v-for="(label, era) in ERA_LABELS"
        :key="era"
        type="button"
        class="era-tab"
        :class="[`era-${era}`, { active: activeEra === era }]"
        @click="activeEra = era"
      >{{ label }}</button>
    </div>

    <div class="timeline-body">
      <svg class="timeline-spine" viewBox="0 0 120 1000" preserveAspectRatio="none" aria-hidden="true">
        <path ref="pathRef" class="spine-path" d="M60 10 C 40 110, 86 210, 64 320 C 42 430, 90 540, 60 650 C 30 760, 84 870, 60 990" fill="none" stroke="var(--dm-line)" stroke-width="2" />
        <path class="spine-glow" d="M60 10 C 40 110, 86 210, 64 320 C 42 430, 90 540, 60 650 C 30 760, 84 870, 60 990" fill="none" stroke="var(--dm-red)" stroke-width="1" stroke-dasharray="2 10" opacity="0.55" />
      </svg>

      <ol class="event-list">
        <li
          v-for="(ev, i) in events"
          :key="`${ev.sourceId}-${ev.cardId}-${i}`"
          :ref="(el) => setNodeRef(el as HTMLElement | null, i)"
          class="event-node"
          :class="[`era-${ev.era}`, { 'is-lit': i === 0 }]"
          :data-index="i"
        >
          <span class="node-dot" aria-hidden="true"></span>
          <article class="event-card">
            <div class="event-top">
              <span class="year-badge tabular">{{ ev.year }}</span>
              <span class="event-date tabular">{{ ev.dateRaw }}</span>
            </div>
            <h2 class="event-title">{{ ev.title }}</h2>
            <p class="event-detail">{{ ev.detail }}</p>
            <blockquote class="event-quote">“{{ ev.quote }}”</blockquote>
            <button type="button" class="ask-link" @click="askAbout(ev.title)">就此事提问 →</button>
          </article>
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.timeline-page { display: flex; flex-direction: column; gap: var(--space-6); }
.page-head { display: flex; flex-direction: column; gap: var(--space-2); }
.console-eyebrow { margin: 0; font-size: var(--text-caption); letter-spacing: 0.3em; color: var(--dm-gold); }
.console-eyebrow::before { content: 'RED CHRONICLE'; }
.page-title { font-family: var(--dm-font-display); font-size: var(--text-display); line-height: var(--line-height-display); font-weight: var(--fw-bold); color: var(--dm-ink); margin: 0; text-shadow: 0 0 18px var(--dm-glow-red); }
.page-sub { margin: 0; font-size: var(--text-meta); color: var(--dm-ink-dim); }

.era-tabs { display: flex; gap: var(--space-2); }
.era-tab { font-size: var(--text-meta); padding: var(--space-2) var(--space-4); min-height: 36px; background: transparent; border: 1px solid var(--dm-line); border-radius: 999px; color: var(--dm-ink-dim); cursor: pointer; transition: color var(--dm-transition), border-color var(--dm-transition), background var(--dm-transition); }
.era-tab:hover { color: var(--dm-ink); border-color: var(--dm-red); background: var(--dm-red-wash); }
.era-tab.active { color: var(--dm-ink); background: var(--dm-red-deeper); border-color: var(--dm-red); }
.era-tab.era-resistance.active { background: var(--dm-amber-dim); border-color: var(--dm-amber); }
.era-tab:focus-visible, .ask-link:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }

.timeline-body { position: relative; padding-left: var(--space-8); }
.timeline-spine { position: absolute; left: 26px; top: 0; bottom: 0; width: 68px; height: 100%; pointer-events: none; }
.spine-path { transition: stroke 0.4s ease; }
.spine-glow { animation: dm-float 6s ease-in-out infinite; }

.event-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-8); }
/* 未滚动到的节点也保持可读（设计系统：叙事不依赖滚动动画才能理解）；
 * is-lit 只做边框/节点发光增强，不再把内容灰掉。 */
.event-node { position: relative; opacity: 1; transform: none; transition: opacity 0.6s ease; }
.event-node.is-lit { opacity: 1; }
.node-dot { position: absolute; left: calc(-1 * var(--space-8) + 21px); top: 22px; width: 12px; height: 12px; border-radius: 50%; background: var(--dm-red); box-shadow: 0 0 14px var(--dm-glow-red); }
.event-node.era-resistance .node-dot { background: var(--dm-amber); }
.event-node.era-civilwar .node-dot { background: var(--dm-red); }
.event-node.is-lit .node-dot { animation: dm-pulse 2s ease-in-out infinite; }
.event-card { background: var(--dm-bg-glass); backdrop-filter: blur(14px); -webkit-backdrop-filter: blur(14px); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); padding: var(--space-6); box-shadow: var(--dm-shadow); display: flex; flex-direction: column; gap: var(--space-3); }
.event-node.is-lit .event-card { border-color: var(--dm-red-dim); }
.event-top { display: flex; align-items: center; justify-content: space-between; gap: var(--space-3); }
.year-badge { font-family: var(--dm-font-display); font-size: var(--text-h2); font-weight: var(--fw-bold); color: var(--dm-red); text-shadow: 0 0 12px var(--dm-glow-red); }
.event-node.era-resistance .year-badge { color: var(--dm-amber); }
.event-date { font-size: var(--text-caption); color: var(--dm-ink-dim); }
.event-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-body); font-weight: var(--fw-semibold); color: var(--dm-ink); line-height: var(--line-height-h2); }
.event-detail { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink-dim); }
.event-quote { margin: 0; font-size: var(--text-meta); line-height: var(--line-height-meta); color: var(--dm-ink); border-left: 3px solid var(--dm-red); padding-left: var(--space-3); font-family: var(--dm-font-display); }
.ask-link { align-self: flex-start; font-size: var(--text-caption); color: var(--dm-gold); background: transparent; border: none; padding: 0; cursor: pointer; }
.ask-link:hover { color: var(--dm-ink); }

@keyframes dm-pulse { 0%, 100% { transform: scale(1); opacity: 0.55; } 50% { transform: scale(1.6); opacity: 0.1; } }
@keyframes dm-float { 0%, 100% { opacity: 0.35; } 50% { opacity: 0.7; } }
@media (max-width: 767px) {
  .timeline-body { padding-left: var(--space-6); }
  .timeline-spine { left: 18px; }
  .node-dot { left: calc(-1 * var(--space-6) + 13px); }
  .event-card { padding: var(--space-4); }
}
</style>
