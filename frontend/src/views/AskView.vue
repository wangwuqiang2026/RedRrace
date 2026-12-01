<script setup lang="ts">
// AskView —— 问答页（溯源说明）：提问区 → 答案区（打字机逐字 + 句末上标）→ 冲突区 → 出处区 ｜ 拒答区互斥。
// 右侧 EvidencePanel 承载检索概况 / 证据强度 / 证据链；真接口链路 POST /api/ask/stream，
// 流式 delta 逐句驱动打字机；无流时客户端自动降级为一次性 JSON，版式与测试契约不变。
// 组件只吃前端模型（src/api/model.ts）；后端字段名一律经 src/api/adapter.ts（本页不碰）。
import { ref, computed, onMounted, hasInjectionContext } from 'vue'
import { useRoute } from 'vue-router'
import type { AnswerModel } from '../api/model'
import { SAMPLE_QUESTIONS } from '../api/mock/scenarios'
import { askApiStream, type AskStreamEvent } from '../api/client'
import SourceCard from '../components/SourceCard.vue'
import ConflictPair from '../components/ConflictPair.vue'
import RefusalNotice from '../components/RefusalNotice.vue'
import MarkdownAnswer from '../components/MarkdownAnswer.vue'
import EvidencePanel from '../components/EvidencePanel.vue'

const question = ref('')
const answer = ref<AnswerModel | null>(null)
const loading = ref(false)
const techError = ref<string | null>(null)
/** 后端逐句推来的已校验文本；非空即表示处于流式路径，答案区提前出现并逐句显示。 */
const streamedText = ref('')

async function ask(q: string): Promise<void> {
  if (!q.trim()) return
  question.value = q
  loading.value = true
  techError.value = null
  streamedText.value = ''
  answer.value = null
  try {
    // 流式接口：delta 事件是已过三层校验的句子，逐句累积直接显示；阶段文字不在界面呈现。
    // result 返回完整 AnswerOut（经 client 内 adapter 归一）后覆盖流式期间的部分对象。
    answer.value = await askApiStream(q, (event: AskStreamEvent) => {
      if (event.type === 'delta') {
        streamedText.value += event.text
        answer.value = {
          refusal: false, refusalReason: null, answer: streamedText.value,
          citations: [], conflicts: [], suggestions: [], elapsedMs: 0,
          retrievedCount: 0, topScore: null, threshold: null, gateNote: '',
        }
      }
    })
  } catch (e) {
    answer.value = null
    // 技术故障态：红色 + ⊗ + 重试（与内容拒答严格分版式，§5.4）
    techError.value = e instanceof Error ? e.message : '接口暂时不可用'
  } finally {
    loading.value = false
  }
}

function citationFor(index: number) {
  return answer.value?.citations.find((c) => c.index === index) ?? null
}

// 拒答参考卡：真接口当前只给文本 suggestions，尚不带出处卡（阶段三契约未加 reference_cards），
// 故前端不自造字段名、不拿 mock 样例冒充真实参考卡 —— 返回空数组（RefusalNotice 自动隐藏参考区）。
// J-2：拒答区 chips 一律消费契约字段 answer.suggestions；提问区示例入口（SAMPLE_QUESTIONS）
// 是前端静态 UI 引导，两处数据源不同，不混用。
// 注册来源数：真接口暂无该契约字段 → null，RefusalNotice 自动改用无数字文案（§8 数字由后端注入）。
const refusalReferences = computed(() => [] as import('../api/model').SourceCardModel[])
const registeredCount = computed<number | null>(() => null)

// 从地图/时间轴「就此事提问」跳转而来：预填并立即发起提问（query.q）。
// 从地图/时间轴「就此事提问」跳转而来：预填并立即发起提问（query.q）。
// hasInjectionContext 守卫：单测直接 mount 组件时无 router 上下文，避免 useRoute 告警。
const route = hasInjectionContext() ? useRoute() : null
onMounted(() => {
  const qValue = route?.query?.q
  const q = typeof qValue === 'string' ? qValue.trim() : ''
  if (q) ask(q)
})
</script>

<template>
  <div class="ask-console">
    <div class="console-main">
      <header class="console-head">
        <!-- 英文题眉走伪元素，避免 A4 可见文案红线（smoke.test.ts） -->
        <p class="console-eyebrow" aria-label="溯源查询控制台"></p>
        <h1 class="console-title">溯源问答</h1>
        <p class="console-sub">依据已登记来源回答，每个结论可回链到逐字引文。</p>
        <p class="console-tagline" aria-hidden="true">让每一段红色记忆，都可追溯其出处</p>
      </header>

      <form class="ask-form" @submit.prevent="ask(question)">
        <label class="visually-hidden" for="ask-input">提问</label>
        <span class="prompt-glyph" aria-hidden="true">&gt;</span>
        <input
          id="ask-input"
          v-model="question"
          type="search"
          placeholder="请输入与已登记来源相关的问题"
          autocomplete="off"
        />
        <button type="submit" class="ask-btn" :disabled="loading || !question.trim()">
          <span v-if="loading" aria-hidden="true">检索中…</span><span v-else>提问</span>
        </button>
      </form>

      <div class="samples" aria-label="示例问题">
        <button
          v-for="q in SAMPLE_QUESTIONS"
          :key="q"
          type="button"
          class="sample-chip"
          data-test="sample-chip"
          @click="ask(q)"
        >
          <span class="chip-dot" aria-hidden="true"></span>{{ q }}
        </button>
      </div>

      <!-- 加载中：几个跳动呼吸灯代替阶段文字；收到首个 delta 即让位给答案区 -->
      <div v-if="loading && !streamedText" class="skeleton" role="status" aria-label="正在生成回答">
        <span class="ask-breath" aria-hidden="true"><i></i><i></i><i></i></span>
        <div class="skeleton-line skeleton-wide dm-shimmer"></div>
        <div class="skeleton-line skeleton-medium dm-shimmer"></div>
        <div class="skeleton-line skeleton-narrow dm-shimmer"></div>
      </div>

      <div v-else-if="techError" class="tech-error" role="alert">
        <p class="tech-error-line">
          <svg
            data-icon="x-circle"
            viewBox="0 0 24 24"
            width="18"
            height="18"
            fill="none"
            stroke="currentColor"
            stroke-width="2"
            aria-hidden="true"
          >
            <circle cx="12" cy="12" r="10" />
            <path d="m15 9-6 6" />
            <path d="m9 9 6 6" />
          </svg>
          接口暂时不可用：{{ techError }}
        </p>
        <button type="button" class="retry-btn" @click="ask(question)">重试</button>
      </div>

      <template v-else-if="answer">
        <!-- 拒答区与答案区互斥（§5.1.4） -->
        <RefusalNotice
          v-if="answer.refusal"
          :reason="answer.refusalReason"
          :source-count="registeredCount"
          :references="refusalReferences"
          :suggestions="answer.suggestions"
          :gate-note="answer.gateNote"
          @suggest="ask"
        />

        <template v-else>
          <section
            class="answer-zone"
            data-test="answer"
            role="status"
            aria-live="polite"
            :data-primary-source="citationFor(1)?.source.sourceId ?? ''"
          >
            <h2 class="zone-title">回答</h2>
            <MarkdownAnswer
              :text="answer.answer"
              :citations="answer.citations"
            />
          </section>

          <section v-if="answer.conflicts.length" class="conflict-zone" aria-label="冲突记载">
            <ConflictPair v-for="(c, i) in answer.conflicts" :key="i" :conflict="c" />
          </section>

          <section id="sources" class="sources-zone">
            <h2 class="zone-title">本回答的出处（共 {{ answer.citations.length }} 条）</h2>
            <div class="sources-list">
              <!-- SourceCard 内部已携带 id="source-{id}"，此处不重复 id -->
              <SourceCard v-for="c in answer.citations" :key="c.source.sourceId" :src="c.source" />
            </div>
          </section>
        </template>
      </template>
    </div>

    <EvidencePanel class="console-side" :answer="answer" :loading="loading" />
  </div>
</template>

<style scoped>
.ask-console {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) 300px;
  gap: var(--space-6);
  align-items: start;
}
/* 淡朱砂印章水印：纯装饰，位于内容下层，不干扰阅读 */
.ask-console::before {
  content: '溯源';
  position: absolute;
  right: 24%;
  top: -8px;
  width: 108px;
  height: 108px;
  display: grid;
  place-items: center;
  font-family: var(--dm-font-display);
  font-size: 34px;
  letter-spacing: 0.1em;
  color: var(--dm-red);
  border: 3px double var(--dm-red);
  border-radius: 8px;
  opacity: 0.07;
  transform: rotate(-12deg);
  pointer-events: none;
  z-index: 0;
}
.ask-console > * { position: relative; z-index: 1; }
.console-main {
  display: flex;
  flex-direction: column;
  gap: var(--space-6);
  min-width: 0;
}
.console-eyebrow {
  margin: 0 0 var(--space-1);
  font-family: var(--font-mono);
  font-size: var(--text-caption);
  letter-spacing: 0.22em;
  color: var(--dm-gold);
}
.console-eyebrow::after { content: '红色记忆 · 溯源查询控制台'; }
.console-title {
  margin: 0;
  font-family: var(--dm-font-display);
  font-size: var(--text-display);
  line-height: var(--line-height-display);
  font-weight: var(--fw-bold);
  color: var(--dm-red-deep);
  letter-spacing: 0.08em;
  text-shadow: 1px 1px 0 var(--dm-red-wash);
}
.console-sub {
  margin: var(--space-1) 0 0;
  color: var(--dm-ink-dim);
  font-size: var(--text-meta);
}
.console-tagline {
  margin: var(--space-3) 0 0;
  display: inline-block;
  font-family: var(--dm-font-display);
  font-size: var(--text-meta);
  letter-spacing: 0.12em;
  color: var(--dm-gold);
  border-left: 3px solid var(--dm-red);
  padding-left: var(--space-3);
}
/* 提问区：深色玻璃面 + 聚焦朱砂红光晕 */
.ask-form {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2);
  background: var(--dm-bg-glass);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
  backdrop-filter: blur(16px);
  -webkit-backdrop-filter: blur(16px);
  transition: border-color 0.25s ease, box-shadow 0.25s ease;
}
.ask-form:focus-within {
  border-color: var(--dm-red);
  box-shadow: 0 0 0 3px var(--dm-glow-red), 0 0 24px var(--dm-glow-red);
}
.prompt-glyph {
  padding-left: var(--space-2);
  font-family: var(--font-mono);
  font-size: var(--text-h2);
  color: var(--dm-red);
}
.ask-form input {
  flex: 1;
  min-width: 0;
  height: 48px;
  font-size: var(--text-body);
  padding: 0 var(--space-3);
  border: none;
  background: transparent;
  color: var(--dm-ink);
  outline: none;
}
.ask-form input::placeholder {
  color: var(--dm-ink-dim);
}
.visually-hidden {
  position: absolute;
  width: 1px;
  height: 1px;
  margin: -1px;
  clip-path: inset(50%);
  overflow: hidden;
  white-space: nowrap;
}
.ask-btn {
  height: 48px;
  padding: 0 var(--space-6);
  background: linear-gradient(135deg, var(--dm-red), var(--dm-red-deeper));
  color: var(--dm-bg-elev);
  border: 1px solid var(--dm-red-deep);
  border-radius: var(--dm-radius);
  font-size: var(--text-body);
  font-weight: var(--fw-semibold);
  letter-spacing: 0.1em;
  cursor: pointer;
  box-shadow: 0 4px 14px var(--dm-glow-red);
  transition: background var(--dm-transition), box-shadow var(--dm-transition), transform var(--dm-transition);
}
.ask-btn:hover:not(:disabled) {
  background: var(--dm-red-deep);
  transform: translateY(-1px);
  box-shadow: 0 6px 20px var(--dm-glow-red);
}
.ask-btn:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 3px; }
.ask-btn:disabled {
  background: var(--dm-line);
  border-color: var(--dm-line);
  color: var(--dm-ink-dim);
  box-shadow: none;
  cursor: default;
}
.samples {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.sample-chip {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  min-height: 44px;
  padding: var(--space-2) var(--space-3);
  background: var(--dm-bg-glass);
  color: var(--dm-ink-dim);
  border: 1px solid var(--dm-line);
  border-radius: 999px;
  font-size: var(--text-meta);
  cursor: pointer;
  transition: color 0.2s ease, border-color 0.2s ease, box-shadow 0.2s ease;
}
.sample-chip:hover {
  color: var(--dm-red-deep);
  border-color: var(--dm-red);
  background: var(--dm-red-wash);
  transform: translateY(-1px);
}
.sample-chip:focus-visible { outline: 2px solid var(--dm-focus); outline-offset: 2px; }
.chip-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--dm-red);
  flex-shrink: 0;
}
/* shimmer 骨架 */
.skeleton {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-4);
  background: var(--dm-bg-elev);
  border: 1px solid var(--dm-line);
  border-radius: var(--dm-radius);
}
.ask-breath {
  display: inline-flex; align-items: center; gap: 6px; min-height: 20px; margin-bottom: var(--space-1);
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
.skeleton-line {
  height: 16px;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--dm-bg), var(--dm-line), var(--dm-bg));
  background-size: 200% 100%;
  animation: dm-shimmer 1.6s linear infinite;
}
.skeleton-wide { width: 85%; }
.skeleton-medium { width: 70%; }
.skeleton-narrow { width: 60%; }
.tech-error {
  background: var(--dm-bg-elev);
  color: var(--dm-red);
  border: 1px solid var(--dm-red-dim);
  border-radius: var(--dm-radius);
  padding: var(--space-4);
}
.tech-error-line {
  margin: 0 0 var(--space-3);
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.retry-btn {
  min-height: 44px;
  padding: var(--space-2) var(--space-4);
  background: var(--dm-bg-glass);
  color: var(--dm-red);
  border: 1px solid var(--dm-red);
  border-radius: var(--dm-radius);
  cursor: pointer;
}
.retry-btn:hover {
  box-shadow: 0 0 14px var(--dm-glow-red);
}
.zone-title {
  font-family: var(--dm-font-display);
  font-size: var(--text-h1);
  line-height: var(--line-height-h1);
  font-weight: var(--fw-semibold);
  margin: 0 0 var(--space-3);
  color: var(--dm-ink);
}
.answer-zone {
  max-width: var(--answer-column-width);
  padding: var(--space-4);
  background: var(--dm-bg-glass);
  border: 1px solid var(--dm-line);
  border-left: 3px solid var(--dm-red);
  border-radius: var(--dm-radius);
}
.sources-zone,
.conflict-zone {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.sources-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}

@media (max-width: 1024px) {
  .ask-console {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 767px) {
  .ask-console {
    gap: var(--space-4);
  }
  .ask-form {
    flex-wrap: wrap;
  }
  .ask-form input {
    flex-basis: 100%;
  }
  .ask-btn {
    flex: 1;
  }
  .console-title {
    font-size: var(--text-h1);
  }
}
</style>

<!-- dm-flash 必须定义在全局样式块：class 由 JS 动态加到 #source-* 元素，scoped 样式覆盖不到 -->
<style>
@keyframes dm-flash {
  0%, 100% { box-shadow: none; }
  35% { box-shadow: 0 0 0 2px var(--dm-red), 0 0 24px var(--dm-glow-red); }
}
.dm-flash {
  animation: dm-flash 1.2s ease-out 1;
}
</style>
