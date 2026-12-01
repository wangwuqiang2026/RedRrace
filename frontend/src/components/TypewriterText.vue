<script setup lang="ts">
// AnswerText —— 答案正文渲染 + 句末上标引用。
// 文本来自后端 SSE 逐句 delta：句子到一段就直接显示一段（流式，不做逐字动画）。
// 文件名沿用 TypewriterText.vue 以免牵动引用链；segments/citations 契约与 e2e 选择器不变。
import type { CitationModel } from '../api/model'
import CitationMark from './CitationMark.vue'

export type Seg = { kind: 'text'; value: string } | { kind: 'cite'; index: number }

defineProps<{ text: string; segments: Seg[]; citations: CitationModel[] }>()

function citationFor(index: number, citations: CitationModel[]): CitationModel | null {
  return citations.find((c) => c.index === index) ?? null
}
</script>

<template>
  <p class="answer-text" :aria-label="text">
    <template v-for="(s, i) in segments" :key="i">
      <template v-if="s.kind === 'text'">{{ s.value }}</template>
      <CitationMark
        v-else-if="citationFor(s.index, citations)"
        :index="s.index"
        :source-id="citationFor(s.index, citations)!.source.sourceId"
        :source-title="citationFor(s.index, citations)!.source.title"
      />
    </template>
  </p>
</template>

<style scoped>
.answer-text {
  margin: 0;
  font-size: var(--text-body);
  line-height: var(--line-height-body);
  color: var(--dm-ink);
}
</style>
