import { ref } from 'vue'

/**
 * 顶栏全局问答入口与首页问答抽屉之间的轻量桥接。
 * 顶栏只发请求；抽屉所在的 KnowledgeHome 订阅请求并打开自身面板。
 * 不在首页时由顶栏先导航回首页，抽屉随即自动展开。
 */
export const askRequestId = ref(0)
export const askPrefill = ref('')
/** 挂载前发出的请求标记：页面带 Transition 延迟挂载时，watch 收不到 id 变化，靠这个补上。 */
export const askPending = ref(false)

export function requestAsk(question = ''): void {
  askPrefill.value = question
  askPending.value = true
  askRequestId.value += 1
}
