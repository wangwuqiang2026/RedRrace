<script setup lang="ts">
// 一师专区：把「湖南第一师范学院红色文化资料汇编」逐字结构化呈现。
// 板块快捷跳转 + 全文检索 + 条目卡片；正文末尾挂 CitationMark [n] 上标回链出处卡（A2 红线）。
// 编制说明/口径差异/来源索引属编写过程说明，收进「关于本汇编」折叠区；检索命中时自动展开。
// 原文 **加粗** 与裸 URL 由 richParts 渲染。
// 色值全部走 --dm-* token；入场动画沿用 motionContext，reduced-motion 下内容照常显示。
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { COMPILATION, type YishiSection, type YishiSource, type YishiTable as TableData } from '../data/yishi-college'
import { richParts } from '../lib/yishi-rich'
import { createStagger, motionContext } from '../lib/motion'
import CitationMark from '../components/CitationMark.vue'
import YishiTable from '../components/YishiTable.vue'

const query = ref('')
const sectionCount = COMPILATION.sections.length
const entryCount = COMPILATION.sections.reduce((sum, s) => sum + s.entries.length, 0)
const sourceCount = COMPILATION.sections.reduce(
  (sum, s) => sum + s.entries.reduce((n, e) => n + e.sources.length, 0),
  0,
)

// 独立出处链接数：条目出处 + 各表格单元格中的裸 URL，去重。
const sourceLinkCount = (() => {
  const urls = new Set<string>()
  for (const section of COMPILATION.sections) {
    for (const entry of section.entries) {
      for (const src of entry.sources) if (src.url) urls.add(src.url)
    }
    const tables: TableData[] = [
      ...(section.table ? [section.table] : []),
      ...section.entries.flatMap((e) => (e.table ? [e.table] : [])),
    ]
    for (const table of tables) {
      for (const row of table.rows) {
        for (const cell of row) {
          for (const part of richParts(cell)) if (part.url) urls.add(part.url)
        }
      }
    }
  }
  return urls.size
})()

// 锚点用原始板块索引生成，检索过滤后仍保持稳定。
const anchors = new Map(
  COMPILATION.sections.map((section, index) => [section.title, `yishi-sec-${index}`]),
)

// 出处锚点：与全量出处表一一对应，CitationMark 通过 #source-{id} 回链到来源卡。
const sourceIds = new Map<YishiSource, string>()
let sourceSeq = 0
for (const section of COMPILATION.sections) {
  for (const entry of section.entries) {
    for (const src of entry.sources) sourceIds.set(src, `yishi-${sourceSeq++}`)
  }
}

// 汇编自身的编写过程说明不算专题正文，收进「关于本汇编」折叠区。
const META_TITLES = new Set(['〇、编制说明', '十、口径差异与待核验事项', '附录：来源索引'])
const isMetaSection = (section: YishiSection): boolean => META_TITLES.has(section.title)

function tableMatches(table: TableData, q: string): boolean {
  return (
    table.headers.some((h) => h.toLowerCase().includes(q)) ||
    table.rows.some((row) => row.some((cell) => cell.toLowerCase().includes(q)))
  )
}

const visibleSections = computed<YishiSection[]>(() => {
  const q = query.value.trim().toLowerCase()
  if (!q) return COMPILATION.sections
  return COMPILATION.sections.map((section) => ({
    ...section,
    entries: section.entries.filter((entry) =>
      [entry.id, entry.title, entry.body, ...entry.sources.flatMap((s) => [s.org, s.title, s.verify])]
        .join(' ')
        .toLowerCase()
        .includes(q),
    ),
    table: section.table && tableMatches(section.table, q) ? section.table : null,
  })).filter((section) => section.entries.length > 0 || section.table !== null)
})

const visibleContentSections = computed(() => visibleSections.value.filter((s) => !isMetaSection(s)))
const visibleMetaSections = computed(() => visibleSections.value.filter(isMetaSection))

// 检索命中只落在折叠区时自动展开，避免结果藏在关闭的 <details> 里。
const aboutOpen = ref(false)
watch(query, (q) => {
  if (q.trim() && visibleMetaSections.value.length) aboutOpen.value = true
})

function jumpTo(section: YishiSection): void {
  const id = anchors.get(section.title)
  if (id) document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
}

function verifyClass(verify: string): string {
  if (verify.includes('已打开核验') || verify.includes('已访问')) return 'verify-pass'
  if (verify.includes('线索')) return 'verify-clue'
  return 'verify-pending'
}

const contentRef = ref<HTMLElement | null>(null)
let ctx: ReturnType<typeof motionContext> = null

onMounted(() => {
  const el = contentRef.value
  if (!el) return
  ctx = motionContext(el)
  if (!ctx) return
  const items = Array.from(el.querySelectorAll('.yishi-entry'))
  if (items.length) ctx.add(() => createStagger(items, { y: 18, stagger: 0.04 }))
})

onUnmounted(() => {
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <section class="yishi-page" aria-labelledby="yishi-title">
    <header class="page-head">
      <p class="eyebrow">专题资料 · 湖南第一师范学院</p>
      <h1 id="yishi-title" class="page-title">一师专区</h1>
      <p class="page-sub">{{ COMPILATION.title }}</p>

      <div class="intro-grid">
        <div class="intro-card">
          <h2 class="intro-label">主题</h2>
          <p class="intro-text"><template v-for="(p, i) in richParts(COMPILATION.topic)" :key="i">{{ p.text }}</template></p>
        </div>
        <div class="intro-card">
          <h2 class="intro-label">检索与编制</h2>
          <p class="intro-text">{{ COMPILATION.retrieved }}</p>
          <p class="intro-text">编制完成：{{ COMPILATION.compiled }}</p>
        </div>
        <details class="intro-card intro-details">
          <summary class="intro-label">收录口径（展开）</summary>
          <p class="intro-text"><template v-for="(p, i) in richParts(COMPILATION.scope)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template></p>
        </details>
        <details class="intro-card intro-details">
          <summary class="intro-label">来源分级（展开）</summary>
          <p class="intro-text"><template v-for="(p, i) in richParts(COMPILATION.grading)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template></p>
        </details>
      </div>

      <p class="stats" role="status">
        <span><strong>{{ sectionCount }}</strong> 个板块</span>
        <span><strong>{{ entryCount }}</strong> 条专题条目</span>
        <span><strong>{{ sourceCount }}</strong> 条出处</span>
        <span><strong>{{ sourceLinkCount }}</strong> 个独立链接</span>
      </p>
    </header>

    <div class="toolbar">
      <label class="search">
        <span class="sr-only">检索资料</span>
        <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
        <input v-model="query" type="search" placeholder="检索条目、人物、出处…" />
      </label>
      <nav class="chip-nav" aria-label="板块快捷跳转">
        <button v-for="section in visibleContentSections" :key="section.title" type="button" class="chip" @click="jumpTo(section)">
          {{ section.num ? `${section.num}、` : '' }}{{ section.title.replace(/^[^、]+、/, '') }}
        </button>
      </nav>
    </div>

    <div ref="contentRef" class="sections">
      <article
        v-for="section in visibleContentSections"
        :key="section.title"
        :id="anchors.get(section.title)"
        class="yishi-section"
      >
        <header class="section-head">
          <span v-if="section.num" class="section-num" aria-hidden="true">{{ section.num }}</span>
          <h2 class="section-title">{{ section.title }}</h2>
        </header>
        <p v-if="section.quote" class="section-quote">{{ section.quote }}</p>
        <p v-if="section.intro" class="section-intro"><template v-for="(p, i) in richParts(section.intro)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template></p>
        <YishiTable v-if="section.table" :table="section.table" />

        <div v-for="entry in section.entries" :key="entry.id || entry.title" class="yishi-entry">
          <h3 class="entry-title">
            <span v-if="entry.id" class="entry-id">{{ entry.id }}</span>
            <template v-for="(p, i) in richParts(entry.title)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template>
          </h3>
          <p v-if="entry.body" class="entry-body"><template v-for="(p, i) in richParts(entry.body)" :key="i"><a v-if="p.url" :href="p.url" target="_blank" rel="noopener noreferrer">{{ p.text }}</a><strong v-else-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template><CitationMark v-for="(src, si) in entry.sources" :key="si" :index="si + 1" :source-id="sourceIds.get(src)!" :source-title="src.title" /></p>
          <YishiTable v-if="entry.table" :table="entry.table" />

          <div v-if="entry.sources.length" class="sources">
            <p class="sources-label">出处 · {{ entry.sources.length }} 条</p>
            <div v-for="(src, si) in entry.sources" :key="si" :id="`source-${sourceIds.get(src)}`" class="source">
              <span class="grade" :class="`grade-${src.grade}`">{{ src.grade }}</span>
              <div class="source-body">
                <p class="source-org">
                  {{ src.org }}
                  <span v-if="src.date" class="source-date">{{ src.date }}</span>
                </p>
                <a v-if="src.url" :href="src.url" target="_blank" rel="noopener noreferrer" class="source-title">{{ src.title }}</a>
                <p v-else class="source-title">{{ src.title }}</p>
                <p v-if="src.verify" class="source-verify" :class="verifyClass(src.verify)">{{ src.verify }}</p>
              </div>
            </div>
          </div>
        </div>
      </article>

      <details
        v-if="visibleMetaSections.length"
        :open="aboutOpen"
        @toggle="aboutOpen = ($event.target as HTMLDetailsElement).open"
        class="about-details"
      >
        <summary class="about-summary">关于本汇编 · 编制说明 / 口径差异 / 来源索引</summary>
        <div class="about-body">
          <article
            v-for="section in visibleMetaSections"
            :key="section.title"
            :id="anchors.get(section.title)"
            class="yishi-section"
          >
            <header class="section-head">
              <span v-if="section.num" class="section-num" aria-hidden="true">{{ section.num }}</span>
              <h2 class="section-title">{{ section.title }}</h2>
            </header>
            <p v-if="section.quote" class="section-quote">{{ section.quote }}</p>
            <p v-if="section.intro" class="section-intro"><template v-for="(p, i) in richParts(section.intro)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template></p>
            <YishiTable v-if="section.table" :table="section.table" />
            <div v-for="entry in section.entries" :key="entry.id || entry.title" class="yishi-entry">
              <h3 class="entry-title">
                <span v-if="entry.id" class="entry-id">{{ entry.id }}</span>
                <template v-for="(p, i) in richParts(entry.title)" :key="i"><strong v-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template>
              </h3>
              <p v-if="entry.body" class="entry-body"><template v-for="(p, i) in richParts(entry.body)" :key="i"><a v-if="p.url" :href="p.url" target="_blank" rel="noopener noreferrer">{{ p.text }}</a><strong v-else-if="p.strong">{{ p.text }}</strong><template v-else>{{ p.text }}</template></template><CitationMark v-for="(src, si) in entry.sources" :key="si" :index="si + 1" :source-id="sourceIds.get(src)!" :source-title="src.title" /></p>
              <YishiTable v-if="entry.table" :table="entry.table" />
              <div v-if="entry.sources.length" class="sources">
                <p class="sources-label">出处 · {{ entry.sources.length }} 条</p>
                <div v-for="(src, si) in entry.sources" :key="si" :id="`source-${sourceIds.get(src)}`" class="source">
                  <span class="grade" :class="`grade-${src.grade}`">{{ src.grade }}</span>
                  <div class="source-body">
                    <p class="source-org">{{ src.org }}<span v-if="src.date" class="source-date">{{ src.date }}</span></p>
                    <a v-if="src.url" :href="src.url" target="_blank" rel="noopener noreferrer" class="source-title">{{ src.title }}</a>
                    <p v-else class="source-title">{{ src.title }}</p>
                    <p v-if="src.verify" class="source-verify" :class="verifyClass(src.verify)">{{ src.verify }}</p>
                  </div>
                </div>
              </div>
            </div>
          </article>
        </div>
      </details>

      <p v-if="!visibleSections.length" class="empty-state">没有匹配「{{ query }}」的资料条目。</p>
    </div>
  </section>
</template>

<style scoped>
.yishi-page {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}
.page-head {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.eyebrow {
  margin: 0;
  font-size: var(--text-caption);
  letter-spacing: 0.18em;
  color: var(--dm-gold);
}
.page-title {
  margin: 0;
  font-family: var(--dm-font-display);
  font-size: var(--text-display);
  line-height: var(--line-height-display);
  font-weight: var(--fw-bold);
  color: var(--dm-ink);
  text-shadow: 0 0 18px var(--dm-glow-red);
}
.page-sub {
  margin: 0;
  font-size: var(--text-body);
  color: var(--dm-red);
}
.intro-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: var(--space-3);
}
.intro-card {
  padding: var(--space-4);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-glass);
}
.intro-label {
  margin: 0 0 var(--space-2);
  font-size: var(--text-meta);
  font-weight: var(--fw-semibold);
  color: var(--dm-gold);
}
.intro-text {
  margin: 0 0 var(--space-1);
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
  color: var(--dm-ink-dim);
}
.intro-text strong {
  color: var(--dm-ink);
  font-weight: var(--fw-semibold);
}
.intro-details summary {
  cursor: pointer;
  list-style: none;
}
.intro-details summary::-webkit-details-marker {
  display: none;
}
.intro-details summary::after {
  content: ' ＋';
  color: var(--dm-red);
}
.intro-details[open] summary::after {
  content: ' －';
}
.stats {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-5);
  margin: 0;
  font-size: var(--text-meta);
  color: var(--dm-ink-dim);
}
.stats strong {
  color: var(--dm-gold);
  font-size: var(--text-body);
  font-weight: var(--fw-bold);
}

.toolbar {
  position: sticky;
  top: var(--header-height);
  z-index: 2;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-3) 0;
  background: var(--dm-bg-glass);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
}
.search {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  color: var(--dm-ink-dim);
  background: var(--dm-bg-elev);
}
.search:focus-within {
  border-color: var(--dm-red);
  box-shadow: 0 0 0 1px var(--dm-red);
}
.search input {
  flex: 1;
  min-width: 0;
  border: none;
  outline: none;
  background: transparent;
  color: var(--dm-ink);
  font: inherit;
  font-size: var(--text-meta);
}
.search input::placeholder {
  color: var(--dm-ink-dim);
}
.chip-nav {
  display: flex;
  gap: var(--space-2);
  overflow-x: auto;
  scrollbar-width: none;
  padding-bottom: 2px;
}
.chip-nav::-webkit-scrollbar {
  display: none;
}
.chip {
  flex-shrink: 0;
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--dm-line);
  border-radius: 999px;
  background: var(--dm-bg-elev);
  color: var(--dm-ink-dim);
  font: inherit;
  font-size: var(--text-caption);
  cursor: pointer;
  transition: color var(--dm-transition), border-color var(--dm-transition);
}
.chip:hover {
  color: var(--dm-gold);
  border-color: var(--dm-red);
}
.chip:focus-visible {
  outline: 2px solid var(--dm-focus);
  outline-offset: 2px;
}

.sections {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
}
.about-details {
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-glass);
}
.about-summary {
  padding: var(--space-4);
  cursor: pointer;
  list-style: none;
  font-size: var(--text-meta);
  color: var(--dm-gold);
}
.about-summary::-webkit-details-marker {
  display: none;
}
.about-summary::after {
  content: ' ＋';
  color: var(--dm-red);
}
.about-details[open] .about-summary::after {
  content: ' －';
}
.about-body {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  padding: 0 var(--space-4) var(--space-4);
}
.about-body .yishi-section {
  box-shadow: none;
}
.yishi-section {
  scroll-margin-top: calc(var(--header-height) + 120px);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-5);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-glass);
  box-shadow: var(--dm-shadow);
}
.section-head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding-bottom: var(--space-3);
  border-bottom: 1px solid var(--dm-line);
}
.section-num {
  display: grid;
  place-items: center;
  min-width: 38px;
  height: 38px;
  padding: 0 var(--space-1);
  border: 1px solid var(--dm-red);
  border-radius: var(--radius-1);
  background: var(--dm-red-wash);
  color: var(--dm-red-deeper);
  font-family: var(--dm-font-display);
  font-size: var(--text-body);
  font-weight: var(--fw-bold);
}
.section-title {
  margin: 0;
  font-family: var(--dm-font-display);
  font-size: var(--text-h2);
  line-height: var(--line-height-h2);
  font-weight: var(--fw-semibold);
  color: var(--dm-ink);
}
.section-quote {
  margin: 0;
  padding: var(--space-2) var(--space-4);
  border-left: 3px solid var(--dm-red);
  background: var(--dm-red-wash);
  color: var(--dm-ink-dim);
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
}
.section-intro {
  margin: 0;
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
  color: var(--dm-ink-dim);
  white-space: pre-line;
}

.yishi-entry {
  padding: var(--space-4);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-elev);
}
.entry-title {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: var(--space-2);
  margin: 0 0 var(--space-3);
  font-family: var(--dm-font-display);
  font-size: var(--text-body);
  font-weight: var(--fw-semibold);
  line-height: var(--line-height-h2);
  color: var(--dm-ink);
}
.entry-title strong {
  color: var(--dm-gold);
}
.entry-id {
  font-family: var(--dm-font-display);
  font-size: var(--text-meta);
  color: var(--dm-red);
  letter-spacing: 0.04em;
}
.entry-body {
  margin: 0;
  font-size: var(--text-meta);
  line-height: calc(var(--line-height-meta) + 0.25);
  color: var(--dm-ink);
  white-space: pre-line;
}
.entry-body strong,
.intro-text strong,
.section-intro strong {
  color: var(--dm-gold);
  font-weight: var(--fw-semibold);
}
.entry-body a {
  color: var(--dm-cyan);
  overflow-wrap: anywhere;
}

.sources {
  margin-top: var(--space-4);
  padding-top: var(--space-3);
  border-top: 1px dashed var(--dm-line);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.sources-label {
  margin: 0;
  font-size: var(--text-caption);
  letter-spacing: 0.1em;
  color: var(--dm-ink-dim);
}
.source {
  scroll-margin-top: calc(var(--header-height) + 140px);
  display: flex;
  gap: var(--space-3);
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--dm-line);
  border-left: 2px solid var(--dm-red);
  border-radius: var(--radius-1);
  background: var(--dm-bg-glass);
}
.grade {
  flex-shrink: 0;
  align-self: flex-start;
  min-width: 28px;
  padding: 2px var(--space-1);
  border: 1px solid currentColor;
  border-radius: var(--radius-1);
  font-size: var(--text-caption);
  font-weight: var(--fw-bold);
  text-align: center;
}
.grade-A {
  color: var(--dm-gold);
}
.grade-B {
  color: var(--dm-cyan);
}
.grade-线索 {
  color: var(--dm-amber);
}
.source-body {
  min-width: 0;
}
.source-org {
  margin: 0;
  font-size: var(--text-caption);
  color: var(--dm-ink-dim);
}
.source-date {
  margin-left: var(--space-2);
}
.source-title {
  display: block;
  margin: 2px 0;
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
  color: var(--dm-ink);
  text-decoration: none;
  overflow-wrap: anywhere;
}
a.source-title:hover {
  color: var(--dm-gold);
  text-decoration: underline;
}
.source-verify {
  margin: 0;
  font-size: var(--text-caption);
}
.verify-pass {
  color: var(--dm-green);
}
.verify-pending {
  color: var(--dm-amber);
}
.verify-clue {
  color: var(--dm-ink-dim);
}
.empty-state {
  padding: var(--space-6);
  text-align: center;
  color: var(--dm-ink-dim);
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 767px) {
  .yishi-section {
    padding: var(--space-4);
  }
  .yishi-entry {
    padding: var(--space-3);
  }
  .toolbar {
    top: calc(var(--header-height) - 8px);
  }
}
</style>
