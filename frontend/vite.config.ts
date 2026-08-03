import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // 0.0.0.0 で待ち受け（Docker コンテナの外＝ホストのブラウザから届くように）
    host: true,
    port: 5173,
    // バインドマウントでの変更検知が Windows/Docker で効くように
    watch: { usePolling: true },
  },
})
