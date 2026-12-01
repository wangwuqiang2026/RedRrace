/// 说明：本文件同时承担 Vite 构建配置与 Vitest 测试配置。
/// Vitest/Playwright 配置属于阶段零F S2「工程与测试基础设施」，不依赖后端契约。
import { defineConfig } from 'vitest/config'
import vue from '@vitejs/plugin-vue'

// 整站由 Vue 应用承载：根路径 "/" 直接返回 index.html，地址栏显示 "/"；
// 各浏览页由 Vue Router 管理，地址栏显示 /knowledge、/timeline、/stats 等真实路径。
// 原静态动态首页 public/landing.html 已退场，保留仅作回退参考，不参与任何路由。
export default defineConfig({
  plugins: [vue()],
  server: {
    // 允许 Cloudflare 临时隧道域名访问（quick tunnel 每次分配一个新的 *.trycloudflare.com 子域）
    allowedHosts: ['.trycloudflare.com'],
    // 开发时把 /api 代理到本地后端（阶段三起接真接口；壳阶段 VITE_USE_MOCK=1 时不会用到）
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8000',
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: 'jsdom',
    include: ['tests/**/*.test.ts'],
    setupFiles: ['tests/setup.ts'],
  },
})
