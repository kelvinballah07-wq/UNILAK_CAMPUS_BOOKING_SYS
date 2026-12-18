import { defineConfig, loadEnv } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  return {
    plugins: [react()],
    server: {
      port: 5173,
      // During development, calls to /api go to the Flask server.
      // 127.0.0.1 (not localhost) avoids an IPv6 mismatch with Flask on Windows.
      // If Flask runs on another port, set VITE_PROXY_TARGET in frontend/.env.
      proxy: { '/api': env.VITE_PROXY_TARGET || 'http://127.0.0.1:5000' },
    },
  }
})
