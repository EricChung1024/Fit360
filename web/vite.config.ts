import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// 開發時把 /api 轉到本機後端；部署到 Vercel 時用 VITE_API_BASE_URL 指向 Render
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': 'http://localhost:5080' } },
})
