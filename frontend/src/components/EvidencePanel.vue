<script setup lang="ts">
// EvidencePanel —— 问答页右侧「溯源说明」面板。
// 三块：检索概况（命中数，纯文字）、证据强度（引文/定位/出处三维，可解释）、证据链（点击回链出处卡）。
// 减法改造：砍掉检索雷达动画与闸门分数条——它们只把一个数字包装成动画，无信息增量；
// 改为展示用户能读懂的证据信号（依据均为现有 CitationModel 字段，不新增契约）。
// 纪律：所有色值走 --dm-* token；loading 时用 shimmer 骨架；reduced-motion 由 motion.css 全局兜底。
import { computed } from 'vue'
import type { AnswerModel } from '../api/model'

const props = defineProps<{ answer: AnswerModel | null; loading: boolean }>()

const retrievedCount = computed(() => props.answer?.retrievedCount ?? 0)

const REASON_LABEL: Record<string, string> = {
  not_covered: '未收录',
  no_evidence: '无可用证据',
  all_claims_rejected: '逐句校验未通过',
}

/** 判定说明：拒答时给出原因，正常回答时给出命中概况——用自然语言替代不可解释的分数条。 */
const verdictText = computed(() => {
  const a = props.answer
  if (!a) return '等待检索'
  if (a.refusal) return REASON_LABEL[a.refusalReason ?? ''] ?? '未找到可用证据'
  if (!a.citations.length) return '证据不足，暂不作答'
  return `依据 ${a.citations.length} 条出处作答，均可回链原文`
})

/** 证据强度三维：统计每条引用中真实引文/定位/链接的覆盖情况，用百分比呈现，避免单一不可解释的分数。 */
type Strength = { label: string; count: number; total: number }
const strengths = computed<Strength[]>(() => {
  const list = props.answer?.citations ?? []
  const total = list.length
  return [
    { label: '逐字引文', count: list.filter((c) => (c.source.quote?.trim() ?? '').length > 0 && !c.source.quote.startsWith('〔契约样例')).length, total },
    { label: '出处定位', count: list.filter((c) => !!c.source.locatorText?.trim()).length, total },
    { label: '来源链接', count: list.filter((c) => !!c.source.url).length, total },
  ]
})
function strengthPercent(s: Strength): string {
  return s.total ? `${Math.round((s.count / s.total) * 100)}%` : '—'
}

// 证据链节点点击：回链到 SourceCard 自身携带的 #source-{id}（SourceCard.vue 内部已定义 id），
// 并加全局 .dm-flash 让目标卡短暂闪烁，1.2s 后移除。
function focusEvidence(sourceId: string): void {
  const el = document.getElementById(`source-${sourceId}`)
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'center' })
  el.classList.add('dm-flash')
  window.setTimeout(() => el.classList.remove('dm-flash'), 1200)
}

function clip(text: string, max = 28): string {
  return text.length > max ? `${text.slice(0, max)}…` : text
}
</script>

<template>
  <aside class="evidence-panel" aria-label="溯源控制台">
    <h2 class="panel-title">溯源控制台</h2>

    <!-- ① 检索概况：命中数直接给数字，不再用旋转雷达包装 -->
    <section class="panel-block" aria-label="检索概况">
      <p class="block-eyebrow">检索概况</p>
      <div v-if="loading" class="line-skeleton dm-shimmer" aria-hidden="true"></div>
      <p v-else class="retrieve-line" aria-live="polite">
        命中 <b class="tabular">{{ retrievedCount }}</b> 条来源单元
      </p>
    </section>

    <!-- ② 证据强度：三维可解释信号（引文/定位/链接），替代不可解释的单一分数条 -->
    <section class="panel-block" aria-label="证据强度">
      <p class="block-eyebrow">证据强度</p>
      <template v-if="loading">
        <div class="line-skeleton dm-shimmer" aria-hidden="true"></div>
      </template>
      <template v-else>
        <p class="verdict-line">{{ verdictText }}</p>
        <div v-for="s in strengths" :key="s.label" class="strength-row">
          <span class="strength-label">{{ s.label }}</span>
          <span class="strength-track" role="img" :aria-label="`${s.label} ${s.count}/${s.total}`">
            <span class="strength-fill" :style="{ width: strengthPercent(s) }"></span>
          </span>
          <span class="strength-value tabular">{{ strengthPercent(s) }}</span>
        </div>
      </template>
    </section>

    <!-- ③ 证据链 -->
    <section class="panel-block chain-block" aria-label="证据链">
      <p class="block-eyebrow">证据链</p>
      <template v-if="loading">
        <div class="chain-skeleton dm-shimmer" aria-hidden="true"></div>
      </template>
      <ol v-else-if="answer?.citations.length" class="chain-list" role="list">
        <li v-for="c in answer.citations" :key="c.source.sourceId" class="chain-item">
          <button type="button" class="chain-node" @click="focusEvidence(c.source.sourceId)">
            <span class="chain-dot" aria-hidden="true"></span>
            <span class="chain-text">
              <span class="chain-source">{{ c.source.title }}</span>
              <span class="chain-claim">{{ clip(c.claim) }}</span>
            </span>
          </button>
        </li>
      </ol>
      <p v-else class="chain-empty">当前无可展示的证据链。</p>
    </section>
  </aside>
</template>

<style scoped>
.evidence-panel {
  position: sticky;
  top: 80px;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  padding: var(--space-4);
  background: var(--dm-bg-glass);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  backdrop-filter: blur(18px);
  -webkit-backdrop-filter: blur(18px);
  box-shadow: var(--dm-shadow);
  color: var(--dm-ink);
}
.panel-title {
  margin: 0;
  font-family: var(--dm-font-display);
  font-size: var(--text-h2);
  font-weight: var(--fw-semibold);
  letter-spacing: 0.06em;
  color: var(--dm-red-deep);
}
.panel-block {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-3);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  background: var(--dm-bg-elev);
}
.block-eyebrow {
  margin: 0;
  font-family: var(--font-mono);
  font-size: var(--text-caption);
  letter-spacing: 0.14em;
  color: var(--dm-gold);
}
/* ① 检索概况 */
.retrieve-line {
  margin: 0;
  font-size: var(--text-meta);
  color: var(--dm-ink-dim);
}
.retrieve-line b {
  font-size: var(--text-h2);
  color: var(--dm-ink);
}
/* ② 证据强度 */
.verdict-line {
  margin: 0;
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
  color: var(--dm-ink);
}
.strength-row {
  display: grid;
  grid-template-columns: 5em 1fr 3em;
  align-items: center;
  gap: var(--space-2);
  font-size: var(--text-caption);
  color: var(--dm-ink-dim);
}
.strength-track {
  height: 6px;
  border-radius: 999px;
  background: var(--dm-bg);
  border: 1px solid var(--dm-line);
  overflow: hidden;
}
.strength-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--dm-red);
  transition: width 0.3s ease;
}
.strength-value {
  text-align: right;
  color: var(--dm-ink);
}
.line-skeleton,
.chain-skeleton {
  height: 28px;
  border-radius: var(--dm-radius);
}
/* ③ 证据链 */
.chain-list {
  list-style: none;
  margin: 0;
  padding: 0;
}
.chain-item {
  position: relative;
  padding-left: var(--space-4);
}
/* CSS 竖线连接：除最后一项外，左侧竖线贯穿 */
.chain-item:not(:last-child)::before {
  content: '';
  position: absolute;
  left: 5px;
  top: 18px;
  bottom: -6px;
  width: 1px;
  background: var(--dm-line);
}
.chain-node {
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
  width: 100%;
  padding: var(--space-2) 0;
  background: none;
  border: none;
  color: var(--dm-ink);
  text-align: left;
  cursor: pointer;
}
.chain-dot {
  position: absolute;
  left: 0;
  top: 10px;
  width: 11px;
  height: 11px;
  border-radius: 50%;
  border: 2px solid var(--dm-red);
  background: var(--dm-bg-elev);
}
.chain-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.chain-source {
  font-family: var(--font-mono);
  font-size: var(--text-caption);
  color: var(--dm-gold);
}
.chain-claim {
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chain-node:hover .chain-source,
.chain-node:hover .chain-claim {
  color: var(--dm-amber);
}
.chain-empty {
  margin: 0;
  font-size: var(--text-meta);
  color: var(--dm-ink-dim);
}
@media (max-width: 1024px) {
  .evidence-panel {
    position: static;
  }
}
</style>
