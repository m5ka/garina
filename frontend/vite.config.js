import { readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// Link previews (Discord, WhatsApp …): next to index.html the build writes page.html, whose
// <title> and <meta> tags are a Caddy template: the web server fills them in for each page from
// the backend (a word's own title, description and preview card). Only the word's number, from
// Caddy's own match on /entry/<number>, goes into the request.
const SHARE_TEMPLATE = `{{$id := placeholder "http.regexp.entry.1"}}{{if $id}}{{httpInclude (printf "/api/share/head/entry/%s" $id)}}{{else}}{{httpInclude "/api/share/head"}}{{end}}`
const sharePage = {
  name: 'garina-share-page',
  apply: 'build',
  closeBundle() {
    const dist = resolve(__dirname, 'dist')
    const page = readFileSync(resolve(dist, 'index.html'), 'utf8')
    const block = /<!-- share -->[\s\S]*?<!-- \/share -->/
    if (!block.test(page)) throw new Error('index.html has no <!-- share --> block')
    if (page.includes('{{')) throw new Error('index.html contains “{{”, which Caddy would read as a template')
    writeFileSync(resolve(dist, 'page.html'), page.replace(block, SHARE_TEMPLATE))
  },
}

const backend = process.env.GARINA_BACKEND || 'http://127.0.0.1:8000'
// Keep the browser's Host header so Django sees localhost:5173 (allowed host, CSRF origin).
const toBackend = { target: backend, changeOrigin: false }

export default defineConfig({
  plugins: [
    sharePage,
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
