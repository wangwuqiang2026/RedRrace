// S2 脚手架冒烟测试：App 壳（顶栏/导航/skip-link/页脚）必须先红后绿。
// 依据：docs/设计规范.md §5 通用结构（顶栏标识定稿）、§6.1（skip-link）。
import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import App from '../src/App.vue'
import { router } from '../src/router'

async function mountApp() {
  const wrapper = mount(App, { global: { plugins: [router] } })
  await router.isReady()
  await flushPromises()
  return wrapper
}

describe('App 壳（阶段零F 骨架）', () => {
  beforeEach(async () => {
    await router.push('/')
    await flushPromises()
  })

  it('顶栏含品牌标识与中文副题，范围切换器已退出顶栏', async () => {
    const w = await mountApp()
    const header = w.find('header')
    expect(header.exists()).toBe(true)
    expect(header.text()).toContain('RedTrace')
    expect(header.text()).toContain('红色文化知识库')
    expect(header.text()).toContain('与可溯源问答系统')
    expect(w.find('.scope-switch').exists()).toBe(false)
  })

  it('当前导航项由路由标出，AI 提问按钮独立于主导航', async () => {
    await router.push('/knowledge')
    const w = await mountApp()
    const current = w.findAll('nav a').filter((l) => l.attributes('aria-current') === 'page')
    expect(current.map((l) => l.text())).toEqual(['知识库'])
    expect(w.find('nav button.header-ask').exists()).toBe(false)
  })

  it('提供跳到主内容的 skip-link（设计规范 §6.1）', async () => {
    const w = await mountApp()
    const skip = w.find('a.skip-link')
    expect(skip.exists()).toBe(true)
    expect(skip.attributes('href')).toBe('#main')
    expect(w.find('#main').exists()).toBe(true)
  })

  it('导航为四个浏览视角且当前项带 aria-current="page"', async () => {
    await router.push('/')
    const w = await mountApp()
    const links = w.findAll('nav a')
    expect(links.length).toBe(4)
    expect(links.map((l) => l.text())).toEqual(['首页', '知识库', '历史事件', '史料透视'])
    const current = links.filter((l) => l.attributes('aria-current') === 'page')
    expect(current.length).toBe(1)
    expect(current[0].text()).toBe('首页')
  })

  it('页脚含合规说明摘要（指向合规与引用政策的中文说明）', async () => {
    const w = await mountApp()
    const footer = w.find('footer')
    expect(footer.exists()).toBe(true)
    expect(footer.text()).toContain('合规')
  })

  it('壳层文案无连续英文词（清单 A4 的壳阶段自动化子集）', async () => {
    const w = await mountApp()
    // 首页视图自带 RED CULTURE 等装饰性英文题眉，这里只校验 App 壳自身的顶栏与页脚
    const shell = w.find('header').text() + w.find('footer').text()
    const bad = shell.match(/[A-Za-z]{2,}(?:\s+[A-Za-z]{2,})+/g)
    expect(bad).toBeNull()
  })
})
