<script setup lang="ts">
// App 壳：顶栏（品牌标识 + 四个浏览视角 + 全局问答）→ 主内容 → 页脚（合规摘要）。
// 整站 Vue 化后，顶栏沿用原动态首页的宣纸视觉；四个导航项都是 Vue Router 真实路径，
// 根路径 "/" 显示宣传首页，其余显示 /knowledge、/timeline、/stats。
// 问答仍由知识库页的抽屉承载：顶栏发桥接请求并导航过去，抽屉随即自动展开。
// 导航项依次浮入由 GSAP 工厂驱动，motionContext 统一管理，测试环境自动降级为 null。
// 结构契约（skip-link / header.site-header / main#main / footer.site-footer / RouterLink v-for）保持不变。
import { nextTick, onMounted, onUnmounted, ref } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { routes } from './router'
import { createStagger, motionContext } from './lib/motion'
import { requestAsk } from './lib/ask-bridge'

const router = useRouter()

async function onHeaderAsk(): Promise<void> {
  // 抽屉属于知识库页：必须先导航、等页面挂载后再发桥接请求。
  // 否则请求在页面 setup 之前就递增了 id，页面记录到的起点已是新值，订阅不会触发。
  if (router.currentRoute.value.path !== '/knowledge') {
    await router.push('/knowledge')
    await nextTick()
  }
  requestAsk()
}

const navItems = routes.flatMap((r) =>
  r.meta?.nav ? [{ path: r.path, label: String(r.meta.nav) }] : [],
)

const navRef = ref<HTMLElement | null>(null)
let ctx: ReturnType<typeof motionContext> = null

onMounted(() => {
  const nav = navRef.value
  if (!nav) return
  ctx = motionContext(nav)
  if (!ctx) return
  const links = Array.from(nav.querySelectorAll('a'))
  if (links.length) {
    ctx.add(() => {
      createStagger(links, { y: 16, stagger: 0.06 })
    })
  }
})

onUnmounted(() => {
  ctx?.revert()
  ctx = null
})
</script>

<template>
  <a class="skip-link" href="#main">跳到主内容</a>
  <header class="site-header">
    <div class="brand">
      <span class="mark" aria-hidden="true">红</span>
      <span class="bname">RedTrace</span>
      <span class="bsub">红色文化知识库<br>与可溯源问答系统</span>
    </div>
    <nav ref="navRef" class="site-nav" aria-label="主导航">
      <RouterLink v-for="item in navItems" :key="item.path" :to="item.path">
        {{ item.label }}
      </RouterLink>
    </nav>
    <button type="button" class="header-ask" @click="onHeaderAsk">AI 提问</button>
  </header>
  <main id="main">
    <!-- 页面切换淡入淡出：退场比入场快，切换保持跟手；reduced-motion 由 base.css 全局兜底 -->
    <RouterView v-slot="{ Component }">
      <Transition name="page" mode="out-in">
        <component :is="Component" />
      </Transition>
    </RouterView>
  </main>
  <footer class="site-footer">
    <p class="footer-rule" aria-hidden="true"></p>
    <p>
      本系统依据已登记来源回答，界面仅展示逐字引文片段与出处；内容遵循《合规与引用政策》。
      引用编号可回链到对应出处卡，出处以核验页为准。
    </p>
    <p class="footer-mark">REDTRACE · 让红色记忆可追溯</p>
  </footer>
</template>

<style scoped>
.site-header {
  position: sticky;
  top: 0;
  z-index: var(--z-header);
  /* 高度显式绑定 token，保证 fixed 抽屉的 top: var(--header-height) 正好落在顶栏下沿，
     不再出现"抽屉顶边被 sticky 顶栏盖住一截"的错位。窄屏媒体查询里覆盖为 auto。 */
  height: var(--header-height);
  min-height: var(--header-height);
  display: flex;
  align-items: center;
  gap: 26px;
  padding: 0 clamp(24px, 4vw, 88px);
  background: var(--dm-bg-glass);
  backdrop-filter: blur(10px);
  -webkit-backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--dm-line);
}
.brand { display: flex; align-items: center; gap: 10px; flex-shrink: 0; }
.mark {
  width: 32px;
  height: 32px;
  background: var(--dm-red);
  color: var(--dm-bg-elev);
  display: grid;
  place-items: center;
  font-family: var(--dm-font-display);
  font-size: 17px;
  font-weight: var(--fw-bold);
  border-radius: 2px;
  box-shadow: var(--dm-shadow);
}
.bname { font-family: var(--dm-font-display); font-size: 19px; font-weight: var(--fw-bold); letter-spacing: 0.5px; color: var(--dm-ink); }
.bsub { font-size: 10px; color: var(--dm-ink-dim); border-left: 1px solid var(--dm-line); padding-left: 11px; line-height: 1.35; }
.site-nav { display: flex; gap: 26px; margin-left: auto; overflow-x: auto; scrollbar-width: none; }
.site-nav::-webkit-scrollbar { display: none; }
.site-nav a {
  color: var(--dm-ink-dim);
  text-decoration: none;
  font-size: 13.5px;
  padding: 19px 0;
  white-space: nowrap;
  border-bottom: 2px solid transparent;
  transition: color var(--dm-transition), border-color var(--dm-transition);
}
.site-nav a:hover { color: var(--dm-ink); }
.site-nav a:focus-visible { outline: var(--focus-ring); outline-offset: 4px; border-radius: var(--radius-1); }
.site-nav a[aria-current='page'] { color: var(--dm-red); font-weight: var(--fw-semibold); border-bottom-color: var(--dm-red); }
.header-ask {
  flex-shrink: 0;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 32px;
  padding: 7px 16px;
  border: 1px solid var(--dm-red);
  border-radius: 3px;
  background: var(--dm-red-wash);
  color: var(--dm-red-deep);
  font-family: inherit;
  font-size: 12.5px;
  cursor: pointer;
  white-space: nowrap;
  transition: background var(--dm-transition), color var(--dm-transition);
}
.header-ask:hover { background: var(--dm-red); color: var(--dm-bg-elev); }
.header-ask:focus-visible { outline: var(--focus-ring); outline-offset: 2px; }
main {
  max-width: var(--container-width);
  margin: 0 auto;
  padding: 0 clamp(24px, 4vw, 88px);
  min-height: 60vh;
  color: var(--dm-ink);
}

/* 页面切换：退场 160ms（快）→ 入场 240ms（轻微上移，非阻塞导航） */
.page-enter-active { transition: opacity 240ms var(--dm-ease), transform 240ms var(--dm-ease); }
.page-leave-active { transition: opacity 160ms var(--dm-ease); }
.page-enter-from { opacity: 0; transform: translateY(12px); }
.page-leave-to { opacity: 0; }
.site-footer {
  max-width: var(--container-width);
  margin: 0 auto;
  padding: var(--space-6) clamp(24px, 4vw, 88px);
  color: var(--dm-ink-dim);
  font-size: var(--text-meta);
  line-height: var(--line-height-meta);
}
.footer-rule {
  height: 2px;
  margin: 0 0 var(--space-4);
  background: linear-gradient(90deg, var(--dm-red), var(--dm-gold), transparent);
}
.footer-mark {
  margin: var(--space-3) 0 0;
  font-size: var(--text-caption);
  letter-spacing: 0.2em;
  color: var(--dm-gold);
}

@media (max-width: 767px) {
  .site-header { flex-wrap: wrap; height: auto; gap: var(--space-2); padding: var(--space-2) var(--space-4); }
  .bsub { display: none; }
  .site-nav { width: 100%; gap: var(--space-3); }
  main { padding: 0 var(--space-4); }
  .site-footer { padding: var(--space-6) var(--space-4); }
}
</style>
