import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

// 開發時把 /api 轉到本機後端；部署到 Vercel 時用 VITE_API_BASE_URL 指向 Render
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  // 展示版（VITE_DEMO=1）多帶一個假後端資料檔：demo-public/demo-fixtures.json（會員姓名已遮罩）
  publicDir: loadEnv(mode, '.', 'VITE_').VITE_DEMO === '1' ? 'demo-public' : 'public',
  server: { proxy: { '/api': 'http://localhost:5080' } },
}))
