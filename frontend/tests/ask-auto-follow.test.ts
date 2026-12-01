// 问答对话区的自动跟随：回答越长越要把最新句子滚进视野；
// 但用户主动上滑看历史时必须让位，滑回底部后再恢复跟随。
import { afterEach, describe, expect, it, vi } from 'vitest'
import { AskAutoFollow, nearBottom } from '../src/lib/ask-auto-follow'

type SizedEl = HTMLElement & { scrollTo: ReturnType<typeof vi.fn> }

function sizedEl(scrollTop: number, scrollHeight: number, clientHeight: number): SizedEl {
  const el = document.createElement('div') as unknown as SizedEl
  Object.defineProperties(el, {
    scrollTop: { value: scrollTop, writable: true, configurable: true },
    scrollHeight: { value: scrollHeight, writable: true, configurable: true },
    clientHeight: { value: clientHeight, writable: true, configurable: true },
  })
  el.scrollTo = vi.fn()
  return el
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe('nearBottom 贴底判定', () => {
  it('距底部 20px 视为贴底', () => {
    expect(nearBottom(sizedEl(480, 800, 300))).toBe(true)
  })

  it('距底部 400px 不视为贴底', () => {
    expect(nearBottom(sizedEl(100, 800, 300))).toBe(false)
  })
})

describe('AskAutoFollow 自动跟随', () => {
  it('内容超出可视区且用户在底部时，平滑滚到最新内容', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    follow.follow()

    expect(el.scrollTo).toHaveBeenCalledWith({ top: 800, behavior: 'smooth' })
    follow.detach()
  })

  it('用户滚轮上滑后暂停跟随，后续内容增长不再滚动', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    el.dispatchEvent(new Event('wheel'))
    follow.follow()

    expect(el.scrollTo).not.toHaveBeenCalled()
    follow.detach()
  })

  it('用户触摸上滑后也暂停跟随', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    el.dispatchEvent(new Event('touchstart'))
    follow.follow()

    expect(el.scrollTo).not.toHaveBeenCalled()
    follow.detach()
  })

  it('用户上滑后滚回底部，再次内容增长恢复跟随', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    el.dispatchEvent(new Event('wheel'))
    follow.follow()
    expect(el.scrollTo).not.toHaveBeenCalled()

    Object.defineProperty(el, 'scrollHeight', { value: 1000, writable: true, configurable: true })
    el.scrollTop = 700 // 新内容的底部
    el.dispatchEvent(new Event('scroll'))
    follow.follow()

    expect(el.scrollTo).toHaveBeenCalledWith({ top: 1000, behavior: 'smooth' })
    follow.detach()
  })

  it('用户上滑后停在中间位置，不会误恢复跟随', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    el.dispatchEvent(new Event('wheel'))
    // scrollHeight 增长但用户仍停在远离底部的位置
    Object.defineProperty(el, 'scrollHeight', { value: 1000, writable: true, configurable: true })
    el.dispatchEvent(new Event('scroll'))
    follow.follow()

    expect(el.scrollTo).not.toHaveBeenCalled()
    follow.detach()
  })

  it('发送新问题时强制恢复跟随并滚到底', () => {
    const el = sizedEl(100, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    el.dispatchEvent(new Event('wheel'))
    follow.reset()

    expect(el.scrollTo).toHaveBeenCalledWith({ top: 800, behavior: 'smooth' })
    follow.detach()
  })

  it('detach 后不再响应滚动跟随', () => {
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)
    follow.detach()

    follow.follow()

    expect(el.scrollTo).not.toHaveBeenCalled()
  })

  it('系统开启减少动态效果时退化为瞬时滚动', () => {
    vi.stubGlobal('matchMedia', () => ({ matches: true }))
    const el = sizedEl(500, 800, 300)
    const follow = new AskAutoFollow()
    follow.attach(el)

    follow.follow()

    expect(el.scrollTo).toHaveBeenCalledWith({ top: 800, behavior: 'auto' })
    follow.detach()
  })
})
