<script setup lang="ts">
// 史料透视 —— 创新功能：不只回答史实，还展示「这批史料的形状」。
// 数据全部来自后端 /api/stats/historiography 的实时 SQL 聚合（无前端硬编码、无 mock）。
// 视觉沿用现有暖宣纸风格与 --dm-* token；纯 CSS 图表，零新依赖、零外链。
import { onMounted, ref } from 'vue'
import { getHistoriography } from '../api/client'
import type { components } from '../api/types'

type Stats = components['schemas']['StatsOut']

const stats = ref<Stats | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    stats.value = await getHistoriography()
  } catch (e) {
    error.value = e instanceof Error ? e.message : '统计接口不可用'
  } finally {
    loading.value = false
  }
})

const PREDICATE_LABEL: Record<string, string> = {
  参与事件: '参与事件', 职务: '担任职务', 事件时间: '事件时间',
  事件地点: '事件地点', 事件结果: '事件结果', 人物关系: '人物关系', 生卒年: '生卒年',
}
const labelOf = (p: string) => PREDICATE_LABEL[p] ?? p
function pct(n: number, total: number): string {
  return total ? `${Math.round((n / total) * 100)}%` : '0%'
}
</script>

<template>
  <section class="stats-page" aria-labelledby="stats-title">
    <header class="page-head">
      <p class="eyebrow">HISTORIOGRAPHY · 史料透视</p>
      <h1 id="stats-title" class="page-title">史料透视</h1>
      <p class="page-sub">
        这个页面不回答某条史实，而是回答「我们手里这批史料长什么样」：
        覆盖度、来源贡献、说法分歧与提问热点。所有数字均由数据库实时统计得出。
      </p>
    </header>

    <div v-if="loading" class="notice" role="status">正在统计知识库…</div>
    <div v-else-if="error" class="notice error" role="alert">{{ error }}</div>

    <template v-else-if="stats">
      <!-- ① 覆盖概览 -->
      <section class="panel" aria-labelledby="overview-title">
        <h2 id="overview-title" class="section-title">覆盖概览</h2>
        <div class="kpi-grid">
          <div class="kpi">
            <span class="kpi-value tabular">{{ stats.overview.sources }}</span>
            <span class="kpi-label">登记来源</span>
          </div>
          <div class="kpi">
            <span class="kpi-value tabular">{{ stats.overview.cards }}</span>
            <span class="kpi-label">结构化卡片</span>
          </div>
          <div class="kpi">
            <span class="kpi-value tabular">{{ stats.overview.claims }}</span>
            <span class="kpi-label">事实条目</span>
          </div>
          <div class="kpi">
            <span class="kpi-value tabular">{{ pct(stats.overview.refused, stats.overview.qa_logs) }}</span>
            <span class="kpi-label">拒答率（{{ stats.overview.refused }}/{{ stats.overview.qa_logs }} 次提问）</span>
          </div>
        </div>
      </section>

      <!-- ② 事实维度覆盖 -->
      <section class="panel" aria-labelledby="pred-title">
        <h2 id="pred-title" class="section-title">事实维度覆盖</h2>
        <p class="section-hint">按谓词统计，条形长度 = 该类事实占全部事实的比例。</p>
        <ul class="bar-list">
          <li v-for="p in stats.predicates" :key="p.predicate" class="bar-row">
            <span class="bar-label">{{ labelOf(p.predicate) }}</span>
            <span class="bar-track" role="img" :aria-label="`${labelOf(p.predicate)} ${p.count} 条`">
              <span class="bar-fill" :style="{ width: pct(p.count, stats.overview.claims) }"></span>
            </span>
            <span class="bar-value tabular">{{ p.count }} <small>/ {{ p.subjects }} 主体</small></span>
          </li>
        </ul>
      </section>

      <!-- ③ 来源贡献 -->
      <section class="panel" aria-labelledby="src-title">
        <h2 id="src-title" class="section-title">来源贡献</h2>
        <p class="section-hint">哪些来源支撑了最多事实条目；点击来源编号可回看其卡片。</p>
        <ul class="source-list">
          <li v-for="s in stats.sources" :key="s.source_id" class="source-row">
            <div class="source-head">
              <RouterLink class="source-title" :to="{ name: 'cards' }" :title="s.title">{{ s.title }}</RouterLink>
              <span class="source-num tabular">{{ s.claims }} 条事实 · {{ s.cards }} 张卡</span>
            </div>
            <span class="source-track" role="img" :aria-label="`${s.title} 贡献 ${s.claims} 条事实`">
              <span class="source-fill" :style="{ width: pct(s.claims, stats.sources[0]?.claims ?? 1) }"></span>
            </span>
          </li>
        </ul>
      </section>

      <!-- ④ 说法分歧（原创：同主谓多值） -->
      <section class="panel" aria-labelledby="div-title">
        <h2 id="div-title" class="section-title">说法分歧</h2>
        <p class="section-hint">
          同一「主体 + 谓词」存在多个不同取值。这里只并列展示，不判定谁对——与问答页的冲突红线一致。
        </p>
        <ul class="div-list">
          <li v-for="(d, i) in stats.divergences" :key="`${d.subject}-${d.predicate}-${i}`" class="div-item">
            <p class="div-head">
              <strong>{{ d.subject }}</strong>
              <span class="div-predicate">{{ labelOf(d.predicate) }}</span>
              <span class="div-count">{{ d.values.length }} 说并存</span>
            </p>
            <div class="div-values">
              <span v-for="(v, j) in d.values" :key="j" class="div-value" :title="v">{{ v }}</span>
            </div>
          </li>
        </ul>
      </section>

      <!-- ⑤ 提问热点 -->
      <section class="panel" aria-labelledby="hot-title">
        <h2 id="hot-title" class="section-title">提问热点</h2>
        <p class="section-hint">来自问答日志的真实提问分布；「拒」表示该系统当时未能作答。</p>
        <ul class="hot-list">
          <li v-for="(q, i) in stats.hot_questions" :key="`${q.question}-${i}`" class="hot-row">
            <RouterLink
              class="hot-question"
              :to="{ name: 'ask', query: { q: q.question } }"
            >{{ q.question }}</RouterLink>
            <span class="hot-count tabular">{{ q.count }} 次</span>
            <span v-if="q.refused > 0" class="hot-refused">拒 {{ q.refused }}</span>
          </li>
        </ul>
      </section>
    </template>
  </section>
</template>

<style scoped>
.stats-page { display: flex; flex-direction: column; gap: var(--space-6); }
.page-head { display: flex; flex-direction: column; gap: var(--space-2); }
.eyebrow { margin: 0; font-size: var(--text-caption); letter-spacing: 0.24em; color: var(--dm-red); }
.page-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-display); font-weight: var(--fw-bold); color: var(--dm-ink); }
.page-sub { margin: 0; max-width: 72ch; font-size: var(--text-meta); color: var(--dm-ink-dim); line-height: var(--line-height-meta); }
.notice { padding: var(--space-6); text-align: center; color: var(--dm-ink-dim); border: 1px dashed var(--dm-line); border-radius: var(--dm-radius); }
.notice.error { color: var(--dm-red); }

.panel { padding: var(--space-5); background: var(--dm-bg-elev); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); display: flex; flex-direction: column; gap: var(--space-3); }
.section-title { margin: 0; font-family: var(--dm-font-display); font-size: var(--text-h2); color: var(--dm-ink); }
.section-hint { margin: 0; font-size: var(--text-caption); color: var(--dm-ink-dim); }

.kpi-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: var(--space-3); }
.kpi { display: flex; flex-direction: column; gap: var(--space-1); padding: var(--space-4); background: var(--dm-bg); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); }
.kpi-value { font-family: var(--dm-font-display); font-size: var(--text-display); font-weight: var(--fw-bold); color: var(--dm-red); }
.kpi-label { font-size: var(--text-caption); color: var(--dm-ink-dim); }

.bar-list, .source-list, .div-list, .hot-list { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: var(--space-2); }
.bar-row { display: grid; grid-template-columns: 6em 1fr auto; align-items: center; gap: var(--space-3); font-size: var(--text-meta); }
.bar-label { color: var(--dm-ink); }
.bar-track { height: 10px; background: var(--dm-bg); border: 1px solid var(--dm-line); border-radius: 999px; overflow: hidden; }
.bar-fill { display: block; height: 100%; background: var(--dm-red); border-radius: 999px; }
.bar-value { color: var(--dm-ink-dim); font-size: var(--text-caption); }
.bar-value small { color: var(--dm-ink-dim); }

.source-row { display: flex; flex-direction: column; gap: var(--space-1); }
.source-head { display: flex; align-items: baseline; justify-content: space-between; gap: var(--space-3); min-width: 0; }
.source-title { color: var(--dm-red); text-decoration: none; font-size: var(--text-meta); min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.source-title:hover { text-decoration: underline; }
.source-track { display: block; height: 8px; background: var(--dm-bg); border: 1px solid var(--dm-line); border-radius: 999px; overflow: hidden; }
.source-fill { display: block; height: 100%; background: var(--dm-gold); border-radius: 999px; }
.source-num { font-size: var(--text-caption); color: var(--dm-ink-dim); }

.div-item { padding: var(--space-3); border: 1px solid var(--dm-line); border-radius: var(--dm-radius); background: var(--dm-bg); }
.div-head { display: flex; align-items: baseline; gap: var(--space-3); margin: 0 0 var(--space-2); flex-wrap: wrap; }
.div-head strong { color: var(--dm-ink); }
.div-predicate { font-size: var(--text-caption); color: var(--dm-red); }
.div-count { font-size: var(--text-caption); color: var(--dm-ink-dim); margin-left: auto; }
.div-values { display: flex; flex-wrap: wrap; gap: var(--space-2); }
.div-value { max-width: 100%; padding: var(--space-1) var(--space-2); font-size: var(--text-caption); background: var(--dm-bg-elev); border: 1px solid var(--dm-line); border-radius: var(--radius-1); color: var(--dm-ink-dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

.hot-row { display: flex; align-items: center; gap: var(--space-3); padding: var(--space-2) 0; border-bottom: 1px solid var(--dm-line); }
.hot-question { flex: 1; color: var(--dm-ink); text-decoration: none; font-size: var(--text-meta); }
.hot-question:hover { color: var(--dm-red); text-decoration: underline; }
.hot-count { font-size: var(--text-caption); color: var(--dm-ink-dim); }
.hot-refused { font-size: var(--text-caption); color: var(--dm-red); }

@media (max-width: 767px) {
  .bar-row { grid-template-columns: 5em 1fr; }
  .bar-value { grid-column: 1 / -1; text-align: right; }
  .source-head { flex-direction: column; align-items: flex-start; gap: 0; }
  .source-num { text-align: left; }
}
</style>
