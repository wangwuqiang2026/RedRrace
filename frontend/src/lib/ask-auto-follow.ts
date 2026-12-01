/** 问答对话区的自动跟随控制器。
 *
 * 回答是流式逐句追加的，内容一增长就要把最新句子滚进视野；但用户随时可能
 * 上滑查看历史，此时自动跟随必须让位，直到用户滑回底部才恢复。
 *
 * 只判断"用户是否在底部"是不够的：`scrollTo({behavior:'smooth'})` 自己也会触发
 * scroll 事件，会被误认成用户操作。因此"用户接管"只由 wheel / touchstart / keydown
 * 这类主动事件标记；scroll 事件只负责把贴底的用户重新接回跟随。
 */

/** 距底部多少像素内仍视为贴底：给平滑滚动和亚像素误差留一点余量。 */
const NEAR_BOTTOM_PX = 32

type ScrollBox = Pick<HTMLElement, 'scrollTop' | 'scrollHeight' | 'clientHeight'>

export function nearBottom(el: ScrollBox, threshold = NEAR_BOTTOM_PX): boolean {
  return el.scrollHeight - el.clientHeight - el.scrollTop <= threshold
}

function scrollBehavior(): ScrollBehavior {
  if (typeof window !== 'undefined'
    && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
    return 'auto'
  }
  return 'smooth'
}

export class AskAutoFollow {
  private el: HTMLElement | null = null
  private following = true

  private readonly onUserIntent = (): void => { this.following = false }
  private readonly onScroll = (): void => {
    if (this.el && nearBottom(this.el)) this.following = true
  }

  attach(el: HTMLElement | null): void {
    if (this.el === el) return
    this.detach()
    this.el = el
    if (!el) return
    el.addEventListener('wheel', this.onUserIntent, { passive: true })
    el.addEventListener('touchstart', this.onUserIntent, { passive: true })
    el.addEventListener('keydown', this.onUserIntent)
    el.addEventListener('scroll', this.onScroll, { passive: true })
  }

  detach(): void {
    const el = this.el
    if (!el) return
    el.removeEventListener('wheel', this.onUserIntent)
    el.removeEventListener('touchstart', this.onUserIntent)
    el.removeEventListener('keydown', this.onUserIntent)
    el.removeEventListener('scroll', this.onScroll)
    this.el = null
  }

  /** 内容增长后调用：仅在用户仍贴底（未被接管）时平滑滚到最新内容。 */
  follow(): void {
    const el = this.el
    if (!el || !this.following || typeof el.scrollTo !== 'function') return
    el.scrollTo({ top: el.scrollHeight, behavior: scrollBehavior() })
  }

  /** 发送新问题 / 重开抽屉：清除接管状态，强制回到跟随。 */
  reset(): void {
    this.following = true
    const el = this.el
    // 测试环境（jsdom）可能没有 scrollTo；状态仍要复位，滚动本身可降级跳过。
    if (el && typeof el.scrollTo === 'function') {
      el.scrollTo({ top: el.scrollHeight, behavior: scrollBehavior() })
    }
  }
}
