<script setup lang="ts">
// MarkdownAnswer —— 抽取式回答的分层渲染（无依赖、不用 v-html）。
// 只解析本项目抽取式回答用到的有限语法：`###` 标题、`**加粗**`、`>` 引文块、`[n]` 引用编号。
// [n] 渲染成 sup a[data-test=cite-ref]（与 CitationMark / 既有 e2e 选择器同构），有对应出处可点击：
// 传了 onCite（抽屉）就调它定位来源；否则跳 #source-{id} 并闪烁（问答页，同 CitationMark 行为）。
// 全文用插值渲染，绝不 v-html（XSS 防护）。
import { computed } from 'vue'
import type { CitationModel } from '../api/model'

const props = withDefaults(defineProps<{
  text: string
  citations: CitationModel[]
  /** 抽屉里点引用要定位来源标题；问答页不传则用默认 #source-{id} 跳转 */
  onCite?: (index: number) => void
}>(), {})

type Inline =
  | { kind: 'text'; value: string }
  | { kind: 'bold'; value: string }
  | { kind: 'cite'; index: number }

type Block =
  | { kind: 'heading' | 'paragraph' | 'quote' | 'list'; inlines: Inline[] }

// 行内切分：`**加粗**` 与 `[n]` 之外的部分按原文保留（含尖括号等字符，走插值不解析 HTML）。
function parseInline(line: string): Inline[] {
  const out: Inline[] = []
  const re = /\*\*([^*]+)\*\*|\[(\d+)\]/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = re.exec(line)) !== null) {
    if (m.index > last) out.push({ kind: 'text', value: line.slice(last, m.index) })
    if (m[1] !== undefined) out.push({ kind: 'bold', value: m[1] })
    else out.push({ kind: 'cite', index: Number(m[2]) })
    last = m.index + m[0].length
  }
  if (last < line.length) out.push({ kind: 'text', value: line.slice(last) })
  return out
}

const blocks = computed<Block[]>(() => {
  const result: Block[] = []
  for (const raw of props.text.split('\n')) {
    // 模型常把多个列表项挤在同一行：「…[1]。* 下一项：…」。在句末标点/引用编号
    // 后面的列表标记处断行，让每一项都成为独立块，星号/短横线不残留为正文。
    const segments = raw.replace(/([。！？\]]\s*)[-*]\s+/g, '$1\n- ').split('\n')
    for (const seg of segments) {
      const line = seg.trimEnd()
      if (!line.trim()) continue
      // 「原文：……」引文行不再展示：下方「引用来源」已可点开回链看逐字引文，
      // 正文再抄一遍只会挤占气泡空间。后端仍保留该行供校验与兜底，这里只管呈现。
      if (/^\s*>?\s*原文[：:]/.test(line)) continue
      if (line.startsWith('### ')) result.push({ kind: 'heading', inlines: parseInline(line.slice(4)) })
      else if (line.startsWith('> ')) result.push({ kind: 'quote', inlines: parseInline(line.slice(2)) })
      else {
        // 列表项只取正文：`- ` / `* ` 是排版标记，不是内容；界面用缩进表示层次，
        // 不再把短横线原样显示出来（模型两种列表标记都会输出）。
        const list = line.match(/^\s*[-*]\s+(.*)$/)
        if (list) result.push({ kind: 'list', inlines: parseInline(list[1]) })
        else result.push({ kind: 'paragraph', inlines: parseInline(line) })
      }
    }
  }
  return result
})

function citationFor(index: number): CitationModel | null {
  return props.citations.find((c) => c.index === index) ?? null
}
function citeJump(index: number): void {
  const citation = citationFor(index)
  if (!citation) return
  if (props.onCite) {
    props.onCite(index)
    return
  }
  const el = document.getElementById(`source-${citation.source.sourceId}`)
  if (!el) return
  el.scrollIntoView({ behavior: 'smooth', block: 'start' })
  el.classList.add('cite-flash')
  window.setTimeout(() => el.classList.remove('cite-flash'), 1200)
}
</script>

<template>
  <div class="answer-text markdown-answer">
    <component
      :is="block.kind === 'heading' ? 'h3' : block.kind === 'quote' ? 'blockquote' : 'p'"
      v-for="(block, bi) in blocks"
      :key="bi"
      :class="block.kind === 'heading' ? 'md-heading' : block.kind === 'quote' ? 'md-quote' : block.kind === 'list' ? 'md-list-item' : 'md-paragraph'"
    >
      <template v-for="(seg, si) in block.inlines" :key="si">
        <strong v-if="seg.kind === 'bold'">{{ seg.value }}</strong>
        <template v-else-if="seg.kind === 'text'">{{ seg.value }}</template>
        <sup v-else class="md-cite" :aria-label="`出处 ${seg.index}`">
          <a
            v-if="citationFor(seg.index)"
            data-test="cite-ref"
            :href="`#source-${citationFor(seg.index)!.source.sourceId}`"
            :aria-label="`出处 ${seg.index}：${citationFor(seg.index)!.source.title}`"
            @click.prevent="citeJump(seg.index)"
          >[{{ seg.index }}]</a>
          <template v-else>[{{ seg.index }}]</template>
        </sup>
      </template>
    </component>
  </div>
</template>

<style scoped>
.answer-text {
  margin: 0;
  font-size: var(--text-body);
  line-height: var(--line-height-body);
  color: var(--dm-ink);
}
.md-heading {
  margin: var(--space-3) 0 var(--space-2);
  font-size: var(--text-body);
  font-weight: var(--fw-medium);
}
.md-heading:first-child {
  margin-top: 0;
}
.md-paragraph {
  margin: 0 0 var(--space-2);
}
.md-list-item {
  margin: 0 0 var(--space-2);
  padding-left: var(--space-3);
}
.md-quote {
  margin: 0 0 var(--space-3);
  padding-left: var(--space-3);
  border-left: 2px solid var(--line-border);
  color: var(--cite-grey);
}
.md-cite {
  font-size: var(--text-sup);
}
.md-cite a {
  color: var(--link-blue);
  text-decoration: none;
}
.md-cite a:hover {
  text-decoration: underline;
}
</style>
