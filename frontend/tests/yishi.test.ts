// 一师专区展示层回归：正文 [n] 上标回链出处（A2 红线）、元信息折叠、错位出处字段修复。
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount } from '@vue/test-utils'
import YishiCollegeView from '../src/views/YishiCollegeView.vue'
import { COMPILATION } from '../src/data/yishi-college'

function mountView() {
  return mount(YishiCollegeView, { attachTo: document.body })
}

describe('一师专区展示层', () => {
  beforeEach(() => {
    document.body.innerHTML = ''
  })

  afterEach(() => {
    vi.useRealTimers()
    vi.restoreAllMocks()
    document.body.innerHTML = ''
  })

  it('四条书目线索的链接 / 核验 / 分级字段各归其位', () => {
    const sources = COMPILATION.sections.flatMap((s) => s.entries.flatMap((e) => e.sources))
    expect(sources.length).toBe(102)
    const titles = [
      '《湖南第一师范校史》',
      '《红色起源》',
      '《觉醒与燎原：湖南第一师范与五四新文化运动》',
      '《守正与创新》',
    ]
    const clues = sources.filter((s) => titles.includes(s.title))
    expect(clues.length).toBe(4)
    for (const src of clues) {
      expect(src.url).toMatch(/^https?:\/\//)
      expect(src.grade).toBe('线索')
      expect(src.verify).toContain('仅检索结果')
    }
  })

  it('每条出处都有唯一锚点，正文上标 href 与之一一对应', () => {
    const w = mountView()
    const anchors = w.findAll('.source[id^="source-yishi-"]')
    expect(anchors.length).toBe(102)
    const marks = w.findAll('a[data-test="cite-ref"]')
    expect(marks.length).toBe(102)
    const hrefs = marks.map((a) => a.attributes('href'))
    expect(new Set(hrefs).size).toBe(102)
    for (const href of hrefs) expect(document.querySelector(href!)).not.toBeNull()
    expect(marks[0].attributes('aria-label')).toMatch(/^出处 1：/)
    w.unmount()
  })

  it('点击上标滚动定位，并给出处卡加 cite-flash', () => {
    vi.useFakeTimers()
    const w = mountView()
    const target = w.find('.source[id^="source-yishi-"]')
    const scroll = vi.spyOn(target.element, 'scrollIntoView')
    const mark = w.find(`a[href="#${target.attributes('id')}"]`)
    void mark.trigger('click')
    expect(scroll).toHaveBeenCalled()
    expect(target.classes()).toContain('cite-flash')
    vi.advanceTimersByTime(1200)
    expect(target.classes()).not.toContain('cite-flash')
    w.unmount()
  })

  it('编写过程说明收进折叠区，快捷跳转只列九个正文板块', () => {
    const w = mountView()
    expect(w.findAll('.chip').length).toBe(9)
    const details = w.find('.about-details')
    expect(details.exists()).toBe(true)
    expect(details.attributes('open')).toBeUndefined()
    for (const text of ['编制说明', '口径差异与待核验事项', '附录：来源索引']) {
      expect(details.text()).toContain(text)
    }
    expect(w.find('.sections > .yishi-section').text()).not.toContain('编制说明')
    w.unmount()
  })

  it('检索命中只落在折叠区时自动展开', async () => {
    const w = mountView()
    await w.find('input[type="search"]').setValue('来源索引')
    expect(w.find('.about-details').attributes('open')).toBeDefined()
    w.unmount()
  })
})
