// 真接口客户端。/api/ask 走适配层归一；史料透视读 /api/stats/historiography，
// 返回结构由 types.ts（OpenAPI 生成）约束，组件只消费本文件导出的模型。
import type { AnswerModel } from './model'
import { toAnswerModel, toAskRequest } from './adapter'

export async function askApi(
  question: string,
  opts: { topK?: number; role?: '学生' | '教师' | '馆员' } = {},
  signal?: AbortSignal,
): Promise<AnswerModel> {
  const res = await fetch('/api/ask', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(toAskRequest(question, opts)),
    signal,
  })
  if (!res.ok) {
    // 技术故障（非内容拒答）：交由界面 error 态渲染「⊗ + 重试」（§5.4 降级矩阵）。
    // 护栏（§3.2 分界定稿）：status=200 && refusal=true 是**正常回答形态**，
    // 任何情况下不得在此 throw、不得走本节红色版式。
    throw new Error(`接口失败：HTTP ${res.status}`)
  }
  return toAnswerModel(await res.json())
}

/** 后端流水线阶段（与 app.qa.stages.STAGES 同源，由 SSE 的 stages 事件下发）。 */
export interface AskStage {
  index: number
  key: string
  label: string
}

export type AskStreamEvent =
  | { type: 'stages'; stages: AskStage[] }
  | { type: 'stage'; stage: AskStage }
  /** 一个已通过三层校验的句子，供答案区逐字打字机显示。 */
  | { type: 'delta'; text: string }

/**
 * 流式问答：消费新增的 `POST /api/ask/stream`，把后端真实阶段回调给界面，
 * 最终返回与 `askApi` 完全相同的 `AnswerModel`。原 `/api/ask` 契约不变。
 */
export async function askApiStream(
  question: string,
  onEvent: (event: AskStreamEvent) => void,
  opts: { topK?: number; role?: '学生' | '教师' | '馆员' } = {},
  signal?: AbortSignal,
): Promise<AnswerModel> {
  const res = await fetch('/api/ask/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(toAskRequest(question, opts)),
    signal,
  })
  if (!res.ok) throw new Error(`流式问答接口失败：HTTP ${res.status}`)
  if (!res.body) {
    // 不支持流式响应的环境（旧代理、测试替身）：降级为一次性 JSON，语义与 askApi 一致。
    // 此时不会有 delta 事件，界面据 streamedText 为空自动跳过打字机、直接显示完整答案。
    return toAnswerModel(await res.json())
  }

  const reader = res.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let answer: AnswerModel | null = null

  const handleFrame = (frame: string): void => {
    let event = 'message'
    let data = ''
    for (const line of frame.split('\n')) {
      if (line.startsWith('event:')) event = line.slice('event:'.length).trim()
      else if (line.startsWith('data:')) data += line.slice('data:'.length).trim()
    }
    if (!data) return
    const payload: unknown = JSON.parse(data)
    if (event === 'stages') {
      onEvent({ type: 'stages', stages: payload as AskStage[] })
    } else if (event === 'stage') {
      onEvent({ type: 'stage', stage: payload as AskStage })
    } else if (event === 'delta') {
      onEvent({ type: 'delta', text: (payload as { text: string }).text })
    } else if (event === 'result') {
      answer = toAnswerModel(payload as Parameters<typeof toAnswerModel>[0])
    } else if (event === 'error') {
      const message = (payload as { message?: string }).message
      throw new Error(message || '问答工具暂时不可用，请稍后重试')
    }
  }

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        handleFrame(buffer.slice(0, boundary))
        buffer = buffer.slice(boundary + 2)
        boundary = buffer.indexOf('\n\n')
      }
    }
    if (buffer.trim()) handleFrame(buffer)
  } finally {
    reader.releaseLock()
  }

  if (!answer) throw new Error('流式问答未返回结果')
  return answer
}

/** 史料透视：知识库覆盖度、来源贡献、说法分歧与提问热点（实时 SQL 聚合，无 mock）。 */
export async function getHistoriography(): Promise<import('./types').components['schemas']['StatsOut']> {
  const res = await fetch('/api/stats/historiography')
  if (!res.ok) throw new Error(`史料透视接口失败：HTTP ${res.status}`)
  return (await res.json()) as import('./types').components['schemas']['StatsOut']
}

/** 知识浏览/搜索：按类型筛选或关键词检索，返回带引文与出处的知识条目。 */
export async function getKnowledge(opts: {
  q?: string
  type?: string
  limit?: number
  offset?: number
} = {}): Promise<import('./types').components['schemas']['KnowledgeOut']> {
  const params = new URLSearchParams()
  if (opts.q?.trim()) params.set('q', opts.q.trim())
  if (opts.type) params.set('type', opts.type)
  if (opts.limit) params.set('limit', String(opts.limit))
  if (opts.offset) params.set('offset', String(opts.offset))
  const qs = params.toString()
  const res = await fetch(`/api/knowledge${qs ? `?${qs}` : ''}`)
  if (!res.ok) throw new Error(`知识浏览接口失败：HTTP ${res.status}`)
  return (await res.json()) as import('./types').components['schemas']['KnowledgeOut']
}
