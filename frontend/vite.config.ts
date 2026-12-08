import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'

export default defineConfig(() => {
  const apiTarget = (globalThis as { process?: { env?: Record<string, string> } }).process?.env?.VITE_API_TARGET ?? 'http://127.0.0.1:8001'
  return {
    plugins: [react()],
    server: { host: '127.0.0.1', proxy: { '/api': { target: apiTarget, changeOrigin: true } } },
    preview: { host: '127.0.0.1' },
    test: { environment: 'jsdom', exclude: ['e2e/**', 'node_modules/**'] },
  }
})
