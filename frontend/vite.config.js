import { cpSync, existsSync, readFileSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { defineConfig } from 'vite'
import tailwindcss from '@tailwindcss/vite'
import vue from '@vitejs/plugin-vue'

// Link previews (Discord, WhatsApp …): next to index.html the build writes page.html, whose
// <title> and <meta> tags are a Caddy template: the web server fills them in for each page from
// the backend (a word's own title, description and preview card; a wiki article's, a work's, a page's). Only the
// word's number or the text's address (a-z, 0-9 and dashes), from Caddy's own match, goes into the request.
const SHARE_TEMPLATE = `{{$id := placeholder "http.regexp.entry.1"}}{{$slug := placeholder "http.regexp.article.1"}}{{$work := placeholder "http.regexp.work.1"}}{{$page := placeholder "http.regexp.page.1"}}{{if $id}}{{httpInclude (printf "/api/share/head/entry/%s" $id)}}{{else if $slug}}{{httpInclude (printf "/api/wiki/share/head/%s" $slug)}}{{else if $work}}{{httpInclude (printf "/api/share/head/work/%s" $work)}}{{else if $page}}{{httpInclude (printf "/api/share/head/page/%s" $page)}}{{else}}{{httpInclude "/api/share/head"}}{{end}}`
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

// What PDF.js (src/lib/pdf.js) fetches by itself for the few PDFs that need it: character maps, the
// standard fonts, decoders for rare picture formats. Served at /pdfjs/<folder>/<file>.
const PDFJS = resolve(import.meta.dirname, 'node_modules/pdfjs-dist')
const PDFJS_FILES = /^\/(cmaps|standard_fonts)\/[\w.-]+$|^\/wasm\/\w+_nowasm_fallback\.js$/
const pdfFiles = {
  name: 'garina-pdf-files',
  configureServer(server) {
    server.middlewares.use('/pdfjs', (req, res, next) => {
      const path = req.url.split('?')[0]
      if (!PDFJS_FILES.test(path) || !existsSync(PDFJS + path)) return next()
      res.setHeader('Content-Type', path.endsWith('.js') ? 'text/javascript' : 'application/octet-stream')
      res.end(readFileSync(PDFJS + path))
    })
  },
  closeBundle() {
    for (const folder of ['cmaps', 'standard_fonts', 'wasm']) {
      cpSync(`${PDFJS}/${folder}`, resolve(import.meta.dirname, 'dist/pdfjs', folder), {
        recursive: true, filter: (from) => folder !== 'wasm' || !/\.wasm$|quickjs/i.test(from),
      })
    }
  },
}

const mcp = process.env.GARINA_MCP || 'http://127.0.0.1:8001'
const backend = process.env.GARINA_BACKEND || 'http://127.0.0.1:8000'
// Keep the browser's Host header so Django sees localhost:5173 (allowed host, CSRF origin).
const toBackend = { target: backend, changeOrigin: false }

export default defineConfig({
  plugins: [
    sharePage,
    pdfFiles,
    tailwindcss(),
    vue(),
  ],
  server: {
    proxy: {
      '/api': toBackend,
      '/admin': toBackend,
      '/static': toBackend,
      '/mcp': { target: mcp, changeOrigin: false },
    },
  },
  // browsers with light-dark(), nesting, @starting-style and popovers: the theme is built on them
  build: { chunkSizeWarningLimit: 1500, cssTarget: ['chrome123', 'firefox129', 'safari17.5'] },
})
