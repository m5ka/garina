import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

const backend = process.env.GARINA_BACKEND || 'http://127.0.0.1:8000'
// Keep the browser's Host header so Django sees localhost:5173 (allowed host, CSRF origin).
const toBackend = { target: backend, changeOrigin: false }

export default defineConfig({
  plugins: [
    vue({
      template: {
        // Carbon web components (<cds-button>, <cds-modal>, …) are native custom elements.
        compilerOptions: { isCustomElement: (tag) => tag.startsWith('cds-') },
      },
    }),
  ],
  server: {
    proxy: {
      '/api': toBackend,
      '/admin': toBackend,
      '/static': toBackend,
    },
  },
  build: { chunkSizeWarningLimit: 1500 },
})
