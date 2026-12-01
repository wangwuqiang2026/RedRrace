// 流式问答客户端：验证后端 SSE 的阶段事件被正确解析，最终仍归一为同一个 AnswerModel。
import { describe, it, expect, vi, afterEach } from 'vitest'
import { askApiStream, type AskStreamEvent } from '../src/api/client'

const frame = (event: string, data: unknown): string =>
  `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`

const answerOut = {
  refusal: false,
  refusal_reason: null,
  answer: '测试答案',
  citations: [],
  conflicts: [],
  suggestions: [],
  elapsed_ms: 1,
}

/** 模拟一个被拆成两块的可读流，第二块从 SSE 帧中间开始（验证跨 chunk 缓冲）。 */
function mockStream(chunks: string[]) {
  let i = 0
  const encoder = new TextEncoder()
  return {
    ok: true,
    body: {
      getReader() {
        return {
          async read() {
            return i < chunks.length
              ? { done: false, value: encoder.encode(chunks[i++]) }
              : { done: true, value: undefined }
          },
          releaseLock() {},
        }
      },
    },
  }
}

afterEach(() => vi.unstubAllGlobals())

describe('askApiStream', () => {
  it('把 stages / stage / result 事件交给回调并返回答案', async () => {
    const stages = [
      { index: 0, key: 'understanding', label: '正在理解问题' },
      { index: 1, key: 'retrieving', label: '正在查询知识库' },
    ]
    const all = frame('stages', stages)
      + frame('stage', stages[0])
      + frame('stage', stages[1])
      + frame('result', answerOut)
    const cut = all.indexOf('event: result') + 12
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockStream([all.slice(0, cut), all.slice(cut)])))
    const seen: AskStreamEvent[] = []

    const result = await askApiStream('辛亥革命', (event) => seen.push(event))

    expect(seen.map((e) => e.type)).toEqual(['stages', 'stage', 'stage'])
    expect(seen[0]).toEqual({ type: 'stages', stages })
    expect(seen[2]).toEqual({ type: 'stage', stage: stages[1] })
    expect(result.answer).toBe('测试答案')
  })

  it('逐句 delta 事件交给回调，最终答案仍归一为完整 AnswerModel', async () => {
    const stream = frame('delta', { text: '第一句。' })
      + frame('delta', { text: '第二句。' })
      + frame('result', answerOut)
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockStream([stream])))
    const seen: AskStreamEvent[] = []

    const result = await askApiStream('辛亥革命', (event) => seen.push(event))

    expect(seen).toEqual([
      { type: 'delta', text: '第一句。' },
      { type: 'delta', text: '第二句。' },
    ])
    expect(result.answer).toBe('测试答案')
  })

  it('error 事件转为异常，界面可落回错误态', async () => {
    const stream = frame('stages', []) + frame('error', { message: '问答工具暂时不可用，请稍后重试' })
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(mockStream([stream])))

    await expect(askApiStream('辛亥革命', () => {})).rejects.toThrow('问答工具暂时不可用')
  })
})
