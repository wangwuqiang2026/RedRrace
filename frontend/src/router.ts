// 页面路由：整站由 Vue 承载，根路径 "/" 是宣传首页，/knowledge 是知识库。
// 主导航为「首页 / 知识库 / 时间轴 / 史料透视」，每项都是真实 URL，地址栏可见。
// 一师专区由知识库页内的范围切换器进入；早期样板与管理页面保留路由、不占导航位。
// 问答仍是知识库页内的抽屉工具，顶栏入口会先跳到 /knowledge 再展开抽屉。
// 三视图/图表类页面按设计规范 §7 用路由级动态导入做代码分包。
import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

export const routes: RouteRecordRaw[] = [
  {
    path: '/',
    name: 'home',
    meta: { nav: '首页' },
    component: () => import('./views/HomeView.vue'),
  },
  {
    // 知识库：档案浏览与检索，问答抽屉也在这里。
    path: '/knowledge',
    name: 'knowledge',
    meta: { nav: '知识库' },
    component: () => import('./views/KnowledgeHome.vue'),
  },
  {
    // 一师专区：湖南第一师范学院红色文化资料汇编（12 板块 / 63 条目 / 出处回链）。
    // 入口是知识库页内的范围切换器，不占主导航位。
    path: '/yishi',
    name: 'yishi',
    component: () => import('./views/YishiCollegeView.vue'),
  },
  {
    // 早期 3D 翻转卡片样板（5 件示例来源），与首页的真实条目浏览重复，不占主导航位。
    path: '/cards',
    name: 'cards',
    component: () => import('./views/CardsView.vue'),
  },
  {
    path: '/timeline',
    name: 'timeline',
    meta: { nav: '历史事件' },
    component: () => import('./views/TimelineView.vue'),
  },
  {
    // 地图页退出主导航，路由保留供页面内链接与直接访问。
    path: '/map',
    name: 'map',
    component: () => import('./views/MapView.vue'),
  },
  {
    // 研学路线页退出主导航，路由保留供页面内链接与直接访问。
    path: '/routes',
    name: 'routes',
    component: () => import('./views/RoutesView.vue'),
  },
  {
    // 示例数据聚合的素材瀑布流，属教学辅助，不占主导航位。
    path: '/lesson-pack',
    name: 'lesson-pack',
    component: () => import('./views/LessonView.vue'),
  },
  {
    // 来源审核台是内部管理仪表盘，不是浏览动作，不占主导航位。
    path: '/audit',
    name: 'audit',
    component: () => import('./views/AuditView.vue'),
  },
  {
    path: '/stats',
    name: 'stats',
    meta: { nav: '史料透视' },
    component: () => import('./views/StatsView.vue'),
  },
  {
    // 问答已降级为知识探索界面内的抽屉工具，不再占主导航位；
    // 路由保留，供时间轴/地图/史料透视的「就此事提问」链接跳转使用。
    path: '/ask',
    name: 'ask',
    component: () => import('./views/AskView.vue'),
  },
]

export const router = createRouter({
  history: createWebHistory(),
  routes,
})
