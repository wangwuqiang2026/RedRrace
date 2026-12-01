<script setup lang="ts">
// 整站 Vue 化的宣传首页：承接原 public/landing.html 的首屏视觉与文案，
// 但完全由 Vue 组件与 Vue Router 承载，根路径 "/" 就是这一页。
// 逐字标题、溯源终端打字机、流程轮播都在这里自洽，不依赖任何静态页脚本。
import { onMounted, onUnmounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { requestAsk } from '../lib/ask-bridge'

const router = useRouter()
const reduce =
  typeof window !== 'undefined' &&
  window.matchMedia('(prefers-reduced-motion: reduce)').matches

function split(text: string, base: number) {
  return Array.from(text).map((ch, i) => ({ ch, delay: `${(base + i * 0.035).toFixed(3)}s` }))
}
const line1 = split('把每一句答案，', 0.35)
const line2 = split('都交还给原文。', 0.35 + 8 * 0.035)

const full = '一师专区按 12 个板块整理了 63 条记录'
const tail = '，每条记录都能回链到对应出处卡片。'
const typed = ref(reduce ? full + tail : '')
const typedDone = ref(reduce)
const barWidth = ref(reduce ? '100%' : '0%')
const statusText = ref(reduce ? '已定位出处 1 条 · 引文逐字一致' : '正在检索已登记来源…')

let typeTimer: number | undefined
onMounted(() => {
  if (reduce) return
  let i = 0
  const step = () => {
    if (i <= full.length) {
      typed.value = full.slice(0, i)
      barWidth.value = `${Math.min(100, (i / full.length) * 70)}%`
      i += 1
      typeTimer = window.setTimeout(step, 55)
    } else {
      typed.value = full + tail
      typedDone.value = true
      barWidth.value = '100%'
      statusText.value = '已定位出处 1 条 · 引文逐字一致'
    }
  }
  typeTimer = window.setTimeout(step, 2100)
})

const flowSteps = [
  { no: '01 提问', text: '一师专区有哪些板块？' },
  { no: '02 检索', text: '82 来源 · 命中 3 条' },
  { no: '03 作答', text: '12 板块 / 63 条 [1]' },
  { no: '04 回链', text: '出处卡 · 逐字引文' },
]
const activeFlow = ref(0)
let flowTimer: number | undefined
onMounted(() => {
  if (!reduce) {
    flowTimer = window.setInterval(() => {
      activeFlow.value = (activeFlow.value + 1) % flowSteps.length
    }, 2200)
  }
})
onUnmounted(() => {
  if (typeTimer) window.clearTimeout(typeTimer)
  if (flowTimer) window.clearInterval(flowTimer)
})

const principleCards = [
  { no: '01 — 有出处', title: '无出处，不作答', text: '每句结论都绑定事实条目与来源定位，引文逐字一致；查不到出处的句子一律不进答案。' },
  { no: '02 — 不取舍', title: '冲突并列呈现', text: '同一事实在不同来源中不一致时，两条记载等权展示，系统不替用户判断谁更可信。' },
  { no: '03 — 不编造', title: '查不到就拒答', text: '不用模型预训练知识补写，明确说明"当前知识库未收录"，并给出已收录的相近条目作参考。' },
]

async function openAsk(): Promise<void> {
  // 问答抽屉在知识库页：先导航并等页面挂载，再发桥接请求，订阅才能捕获到 id 变化。
  await router.push('/knowledge')
  requestAsk()
}
</script>

<template>
  <div class="home">
    <section class="hero">
      <div class="hero-copy">
        <p class="kicker">RED CULTURE · TRACEABLE KNOWLEDGE — 001</p>
        <h1 class="headline">
          <span class="line"><span v-for="(c, i) in line1" :key="'a' + i" class="ch" :style="{ animationDelay: c.delay }">{{ c.ch }}</span></span>
          <span class="line"><span v-for="(c, i) in line2" :key="'b' + i" class="ch red" :style="{ animationDelay: c.delay }">{{ c.ch }}</span></span>
        </h1>
        <p class="lead">只依据<b>已登记的公开史料</b>作答。每句结论都可点回原文、页码与发布机构；记载冲突并列呈现，查不到就明确告知。</p>
        <div class="cta">
          <button type="button" class="btn-main" @click="openAsk">开始提问 →</button>
          <RouterLink class="btn-sub" to="/knowledge">浏览知识库</RouterLink>
        </div>
      </div>

      <div class="terminal">
        <div class="t-bar">
          <span class="dot dot-red"></span><span class="dot dot-gold"></span><span class="dot dot-line"></span>
          <span class="t-title">溯源演示 · LIVE</span>
        </div>
        <div class="t-body">
          <p class="t-q"><span class="q-tag">问</span><span>一师专区目前收录了多少内容？</span></p>
          <p class="answer">{{ typed }}<sup v-if="typedDone">[1]</sup></p>
          <div class="cite" :class="{ show: typedDone }">
            <div>
              <p class="ct">〔1〕出处卡 · 逐字引文</p>
              <p class="cn">湖南第一师范学院红色文化资料汇编</p>
            </div>
            <RouterLink class="cl" to="/yishi">查看定位 ↗</RouterLink>
          </div>
          <p class="t-foot"><span class="cursor"></span><span>{{ statusText }}</span></p>
          <div class="progress"><i :style="{ width: barWidth }"></i></div>
        </div>
      </div>
    </section>

    <div class="flow-bridge">
      <div class="fb-label"><b>溯源流程</b><span>TRACE FLOW — 001</span></div>
      <div class="flow-mini">
        <template v-for="(step, i) in flowSteps" :key="step.no">
          <span v-if="i" class="fm-arrow">→</span>
          <div class="fm-step" :class="{ active: activeFlow === i }">
            <div class="fm-ico">{{ step.no }}</div>
            <div class="fm-txt">{{ step.text }}</div>
          </div>
        </template>
      </div>
    </div>

    <section class="principles">
      <div class="sec-head"><span class="sec-num">01 / PRINCIPLES</span><h2>三条底线，写进每一次回答</h2></div>
      <div class="cards">
        <article v-for="card in principleCards" :key="card.no" class="card">
          <span class="glow" aria-hidden="true"></span>
          <p class="no">{{ card.no }}</p>
          <h3>{{ card.title }}</h3>
          <p class="desc">{{ card.text }}</p>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.home {
  padding: 0 clamp(24px, 4vw, 88px);
}
.hero {
  min-height: 600px;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: clamp(40px, 6vw, 110px);
  align-items: center;
  padding: 64px 0 46px;
}
.kicker {
  display: flex;
  align-items: center;
  gap: 12px;
  font-family: var(--font-mono);
  font-size: 10.5px;
  letter-spacing: 2px;
  color: var(--dm-red);
  margin: 0 0 22px;
  opacity: 0;
  animation: fade 0.7s 0.5s forwards;
}
.kicker::before {
  content: '';
  width: 24px;
  height: 1px;
  background: var(--dm-red);
}
.headline {
  font-family: var(--dm-font-display);
  font-size: clamp(50px, 5.4vw, 76px);
  line-height: 1.24;
  font-weight: 700;
  margin: 0 0 24px;
  letter-spacing: 1px;
}
.line { display: block; }
.ch {
  display: inline-block;
  opacity: 0;
  transform: translateY(26px) rotateX(-35deg);
  animation: charin 0.7s cubic-bezier(0.16, 1, 0.3, 1) forwards;
}
.headline .red { color: var(--dm-red); }
.lead {
  font-size: 14.5px;
  line-height: 1.95;
  color: var(--dm-ink-dim);
  max-width: 500px;
  margin: 0;
  opacity: 0;
  animation: fade 0.8s 1.1s forwards;
}
.lead b { color: var(--dm-ink); font-weight: 600; }
.cta {
  display: flex;
  gap: 12px;
  margin-top: 26px;
  opacity: 0;
  animation: rise 0.7s 1.3s forwards;
}
.btn-main {
  background-color: var(--dm-red);
  color: var(--dm-bg-elev);
  border: none;
  border-radius: 3px;
  padding: 14px 24px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  box-shadow: var(--dm-shadow);
}
.btn-main:hover { filter: brightness(1.08); }
.btn-main:focus-visible { outline: var(--focus-ring); outline-offset: var(--focus-ring-offset); }
.btn-sub {
  border: 1px solid var(--dm-line);
  background: var(--dm-bg-glass);
  color: var(--dm-ink);
  border-radius: 3px;
  padding: 13px 20px;
  font-size: 14px;
  text-decoration: none;
  transition: color var(--dm-transition), border-color var(--dm-transition);
}
.btn-sub:hover { border-color: var(--dm-gold); color: var(--dm-gold); }

.terminal {
  border: 1px solid var(--dm-line);
  border-radius: 8px;
  background: var(--dm-bg-glass);
  box-shadow: var(--dm-shadow);
  overflow: hidden;
  opacity: 0;
  transform: translateY(30px) scale(0.98);
  animation: rise 0.9s 1.5s forwards;
}
.t-bar {
  height: 38px;
  display: flex;
  align-items: center;
  gap: 7px;
  padding: 0 15px;
  border-bottom: 1px solid var(--dm-line);
  background: var(--dm-bg-elev);
}
.dot { width: 8px; height: 8px; border-radius: 50%; }
.dot-red { background: var(--dm-red); }
.dot-gold { background: var(--dm-gold); }
.dot-line { background: var(--dm-line); }
.t-title {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--dm-ink-dim);
  letter-spacing: 1px;
}
.t-body { padding: 20px 22px 18px; }
.t-q { display: flex; gap: 9px; align-items: center; font-size: 13.5px; color: var(--dm-ink); margin: 0 0 16px; }
.q-tag {
  font-family: var(--font-mono);
  font-size: 10px;
  color: var(--dm-red);
  border: 1px solid var(--dm-red);
  padding: 2px 6px;
  border-radius: 2px;
  background: var(--dm-red-wash);
}
.answer {
  font-family: var(--dm-font-display);
  font-size: 15px;
  line-height: 1.9;
  min-height: 86px;
  margin: 0;
  color: var(--dm-ink);
}
.answer sup { color: var(--link-blue); font-size: 11px; cursor: pointer; }
.cite {
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--dm-line);
  border-left: 2px solid var(--dm-gold);
  background: var(--dm-red-wash);
  padding: 11px 13px;
  border-radius: 0 5px 5px 0;
  margin-top: 10px;
  opacity: 0;
  transform: translateY(10px);
  transition: opacity 0.6s var(--dm-ease), transform 0.6s var(--dm-ease);
}
.cite.show { opacity: 1; transform: none; }
.ct { font-size: 10.5px; color: var(--dm-ink-dim); font-family: var(--font-mono); margin: 0; }
.cn { font-size: 12.5px; color: var(--dm-ink); margin: 3px 0 0; font-family: var(--dm-font-display); font-weight: 600; }
.cl { margin-left: auto; font-size: 11px; color: var(--link-blue); white-space: nowrap; }
.t-foot { display: flex; align-items: center; gap: 8px; margin: 14px 0 0; font-family: var(--font-mono); font-size: 10px; color: var(--dm-ink-dim); }
.cursor { width: 7px; height: 14px; background: var(--dm-red); animation: blink 1s steps(1) infinite; display: inline-block; vertical-align: -2px; }
.progress { height: 2px; background: var(--dm-line); margin-top: 14px; border-radius: 2px; overflow: hidden; }
.progress i { display: block; height: 100%; width: 0; background: linear-gradient(90deg, var(--dm-red), var(--dm-gold)); transition: width 0.4s linear; }

.flow-bridge { display: flex; align-items: center; gap: 26px; border-top: 1px solid var(--dm-line); padding: 22px 0 24px; }
.fb-label { flex: none; width: 130px; }
.fb-label b { display: block; font-family: var(--dm-font-display); font-size: 14px; font-weight: 700; color: var(--dm-ink); }
.fb-label span { display: block; font-family: var(--font-mono); font-size: 9px; letter-spacing: 1.5px; color: var(--dm-ink-dim); margin-top: 4px; }
.flow-mini { display: flex; align-items: center; gap: 5px; flex: 1; }
.fm-step { flex: 1; border: 1px solid var(--dm-line); background: var(--dm-bg-glass); border-radius: 4px; padding: 9px 7px; text-align: center; transition: transform 0.4s, border-color 0.4s, background 0.4s; }
.fm-ico { font-family: var(--font-mono); font-size: 9px; letter-spacing: 1px; color: var(--dm-ink-dim); transition: color 0.4s; }
.fm-txt { font-size: 10.5px; line-height: 1.4; color: var(--dm-ink-dim); margin-top: 4px; transition: color 0.4s; }
.fm-step.active { border-color: var(--dm-red); background: var(--dm-red-wash); transform: translateY(-3px); }
.fm-step.active .fm-ico, .fm-step.active .fm-txt { color: var(--dm-red); font-weight: 600; }
.fm-arrow { color: var(--dm-ink-dim); font-size: 12px; flex: none; }

.principles { padding: 70px 0; border-top: 1px solid var(--dm-line); }
.sec-head { display: flex; align-items: baseline; gap: 16px; margin-bottom: 30px; }
.sec-num { font-family: var(--font-mono); font-size: 11px; color: var(--dm-red); letter-spacing: 1px; }
.sec-head h2 { font-family: var(--dm-font-display); font-size: 30px; font-weight: 700; margin: 0; letter-spacing: 0.5px; }
.cards { display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; }
.card { position: relative; border: 1px solid var(--dm-line); background: var(--dm-bg-glass); border-radius: 6px; padding: 24px; overflow: hidden; transition: transform 0.3s, border-color 0.3s, background 0.3s, box-shadow 0.3s; }
.card:hover { transform: translateY(-4px); border-color: var(--dm-red); background: var(--dm-bg-elev); box-shadow: var(--dm-shadow); }
.card .no { font-family: var(--font-mono); font-size: 11px; color: var(--dm-gold); letter-spacing: 1px; margin: 0; }
.card h3 { font-family: var(--dm-font-display); font-size: 19px; margin: 14px 0 9px; font-weight: 700; }
.card .desc { font-size: 12.5px; line-height: 1.8; color: var(--dm-ink-dim); margin: 0; }
.card .glow { position: absolute; width: 160px; height: 160px; border-radius: 50%; background: radial-gradient(circle, var(--dm-red-wash), transparent 70%); top: -70px; right: -60px; opacity: 0; transition: opacity 0.4s; }
.card:hover .glow { opacity: 1; }

@keyframes charin { to { opacity: 1; transform: none; } }
@keyframes fade { to { opacity: 1; } }
@keyframes rise { to { opacity: 1; transform: none; } }
@keyframes blink { 50% { opacity: 0; } }

@media (prefers-reduced-motion: reduce) {
  .kicker, .lead, .cta, .terminal, .ch { opacity: 1 !important; transform: none !important; animation: none !important; }
}
@media (min-width: 1600px) {
  .headline { font-size: 88px; }
  .lead { font-size: 16px; max-width: 620px; }
  .t-body { padding: 26px 30px 22px; }
  .answer { font-size: 17px; min-height: 110px; }
  .hero { min-height: 680px; padding: 80px 0 56px; }
  .principles { padding: 90px 0; }
}
@media (max-width: 960px) {
  .hero { grid-template-columns: 1fr; gap: 36px; }
  .cards { grid-template-columns: 1fr; }
  .flow-bridge { flex-direction: column; align-items: flex-start; gap: 12px; }
  .fb-label { width: auto; }
}
</style>
