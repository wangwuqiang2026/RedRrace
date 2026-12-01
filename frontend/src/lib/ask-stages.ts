// 问答阶段的叙事式进度文案（消费后端 SSE 的 stage.key）。
// 设计依据：ui-ux-pro-max「Loading Status Natural Language Feedback」——
// 用一句人话说明系统此刻在做什么，比步骤清单/百分比更自然、更符合"助手在工作"的心智。
// 与后端 app.qa.stages.STAGES 的 key 同源；未知 key 给通用兜底，不显示内部编码。

const STAGE_NARRATION: Record<string, string> = {
  understanding: '正在读懂你的问题…',
  retrieving: '正在翻阅知识库中的相关记载…',
  evidence: '正在核对来源与原文引句…',
  generating: '正在依据证据组织回答…',
  verifying: '正在逐句校验引用与出处…',
  finalizing: '正在整理答案…',
}

/** 阶段键 → 叙事文案；未知键返回通用文案，绝不把内部 key 暴露给用户。 */
export function stageNarration(key: string): string {
  return STAGE_NARRATION[key] ?? '正在处理…'
}
