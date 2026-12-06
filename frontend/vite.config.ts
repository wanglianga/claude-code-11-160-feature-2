import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 开发模式：5173 端口，/api 代理到本机 FastAPI(8000)
// 生产构建：dist 由 FastAPI 单端口托管（Docker 与本地均可）
export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8000', changeOrigin: true },
    },
  },
  build: { outDir: 'dist', sourcemap: false },
})
