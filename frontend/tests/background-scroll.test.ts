// 抽屉打开时背景知识库仍可滚动：之前 body.drawer-open 的 overflow:hidden 把左侧锁死，
// 用户看不到下面的条目。滚动链改由抽屉内部 .drawer-body 的 overscroll-behavior 隔离。
import { readFileSync } from 'node:fs'
import { describe, it, expect } from 'vitest'

describe('抽屉打开时的背景滚动', () => {
  it('不再对 body.drawer-open 锁死滚动', () => {
    const css = readFileSync('src/styles/base.css', 'utf8')
    expect(css).not.toMatch(/body\.drawer-open\s*\{[^}]*overflow:\s*hidden\s*;?/)
  })

  it('不再补偿滚动条宽度（不再锁滚动就无需防跳动）', () => {
    const src = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(src).not.toContain('document.body.style.paddingRight')
  })

  it('抽屉内容区隔离滚动链，滚到底不带动背景', () => {
    const src = readFileSync('src/views/KnowledgeHome.vue', 'utf8')
    expect(src).toMatch(/\.drawer-body\s*\{[^}]*overscroll-behavior:\s*contain/)
  })
})
