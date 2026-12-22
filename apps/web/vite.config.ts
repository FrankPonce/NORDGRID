import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/v1': 'http://127.0.0.1:8000' } },
  // two pages: the app, and the slides at /deck
  build: { chunkSizeWarningLimit: 1600, rollupOptions: { input: { main: resolve(import.meta.dirname, 'index.html'), deck: resolve(import.meta.dirname, 'deck/index.html') } } },
})
