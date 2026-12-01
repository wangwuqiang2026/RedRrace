// MarkdownAnswer：把抽取式回答的 Markdown 解析成分层结构 + 可点击 [n] 引用。
// 红线：不用 v-html（XSS）；[n] 渲染成 sup a[data-test=cite-ref]（与既有 e2e 选择器兼容）。
import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import MarkdownAnswer from '../src/components/MarkdownAnswer.vue'
import type { CitationModel } from '../src/api/model'

const citations: CitationModel[] = [
  {
    index: 1,
    claim: '某刊·主要内容',
    source: {
      sourceId: 'S001', mediaKind: 'article', mediaLabel: '文章', title: '某刊简史',
      publisher: '出版社', dateText: '2020', locatorText: '', url: '', quote: '该刊于1920年创刊',
    },
  },
]

const MD = [
  '依据已登记来源，就「共产党」检索到 **2** 条相关记载：',
  '',
  '### 1. 《共产党》月刊',
  '**主要内容**：1920年创刊。[1]',
  '',
  '> 原文：该刊于1920年创刊。 [1]',
  '',
].join('\n')

function mountAnswer(text = MD) {
  return mount(MarkdownAnswer, { props: { text, citations } })
}

describe('MarkdownAnswer（抽取式回答的分层渲染）', () => {
  it('### 标题渲染为 h3，Markdown 标记不残留为纯文本', () => {
    const w = mountAnswer()
    expect(w.find('h3').exists()).toBe(true)
    expect(w.find('h3').text()).toContain('《共产党》月刊')
    expect(w.text()).not.toContain('###')
  })

  it('**加粗**渲染为 strong，星号不残留', () => {
    const w = mountAnswer()
    expect(w.find('strong').exists()).toBe(true)
    expect(w.text()).not.toContain('**')
  })

  it('> 引文渲染为 blockquote，分层展示', () => {
    const w = mountAnswer('> 这是一条普通引文。')
    expect(w.find('blockquote').exists()).toBe(true)
    expect(w.text()).toContain('这是一条普通引文')
  })

  it('原文引文行不展示：逐字引文由下方引用来源承载，正文不重复', () => {
    const w = mountAnswer()
    expect(w.text()).not.toContain('原文：')
    expect(w.text()).not.toContain('该刊于1920年创刊。')
    expect(w.find('blockquote').exists()).toBe(false)
    expect(w.text()).toContain('1920年创刊')
    expect(w.find('sup a[data-test=cite-ref]').text()).toBe('[1]')
  })

  it('没有 > 标记的「原文：」行同样不展示', () => {
    const w = mountAnswer('**主要内容**：1920年创刊[1]。\n原文："该刊于1920年创刊" [1]。')
    expect(w.text()).not.toContain('原文：')
    expect(w.findAll('p').length).toBe(1)
    expect(w.text()).toContain('1920年创刊')
  })

  it('[n] 渲染成可点击 sup a[data-test=cite-ref]（e2e 选择器兼容）', () => {
    const w = mountAnswer()
    const mark = w.find('sup a[data-test=cite-ref]')
    expect(mark.exists()).toBe(true)
    expect(mark.text()).toBe('[1]')
  })

  it('无对应 citation 的 [n] 降级为纯文本上标，不渲染死链接', () => {
    const w = mount(MarkdownAnswer, { props: { text: '无出处句 [9]。', citations: [] } })
    expect(w.find('a[data-test=cite-ref]').exists()).toBe(false)
    expect(w.text()).toContain('[9]')
  })

  it('不使用 v-html（XSS 防护）：文本节点来自插值而非原始 HTML', () => {
    const w = mountAnswer(' Medicare <script>alert(1)</script> [1]')
    expect(w.html()).not.toContain('<script>')
    expect(w.text()).toContain('<script>alert(1)</script>')
  })

  it('根容器带 .answer-text（e2e / ask-view 选择器兼容）', () => {
    expect(mountAnswer().classes()).toContain('answer-text')
  })

  it('列表项的 - 前缀不残留为文本，渲染成无 marker 的独立段落', () => {
    const w = mountAnswer('### 会议背景\n- **历史定位**：1935年召开[1]。\n- 战略转折意义：挽救了党[1]。')
    expect(w.text()).not.toContain('- 历史定位')
    expect(w.text()).not.toContain('- 战略转折意义')
    expect(w.text()).toContain('历史定位')
    expect(w.findAll('.md-list-item').length).toBe(2)
  })

  it('模型挤在同一行的 * 列表标记也拆开，不留星号源码', () => {
    const w = mountAnswer('### 背景\n- 工业基础薄弱：占比26.6%[1]。* 核心方针：优先发展重工业[1]。')
    expect(w.text()).not.toContain('* 核心方针')
    expect(w.text()).toContain('核心方针')
    expect(w.findAll('.md-list-item').length).toBe(2)
  })
})
