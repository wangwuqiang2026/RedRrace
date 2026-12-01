// 资料汇编原文中的 **加粗** 与裸 URL 需要在界面上转成强调文本与可点击链接。
// 这里只做切分，不改写任何字句；返回的片段按顺序拼接即为原文。
export interface RichSegment {
  text: string
  strong: boolean
  url: string
}

const URL_RE = /https?:\/\/[^\s；]+/g
const TRAILING_PUNCT = /[，。；、：）)\]】》]+$/

export function richParts(input: string): RichSegment[] {
  const out: RichSegment[] = []
  input.split('**').forEach((chunk, chunkIndex) => {
    const strong = chunkIndex % 2 === 1
    URL_RE.lastIndex = 0
    let last = 0
    let match: RegExpExecArray | null
    while ((match = URL_RE.exec(chunk)) !== null) {
      if (match.index > last) {
        out.push({ text: chunk.slice(last, match.index), strong, url: '' })
      }
      const raw = match[0]
      const url = raw.replace(TRAILING_PUNCT, '')
      out.push({ text: url, strong, url })
      last = match.index + raw.length
    }
    if (last < chunk.length) {
      out.push({ text: chunk.slice(last), strong, url: '' })
    }
  })
  return out
}
