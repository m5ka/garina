// PDF.js (Mozilla's PDF engine), loaded only when a PDF is shown. PdfReader.vue has the controls.
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'

const loading = () => import('pdfjs-dist/legacy/build/pdf.min.mjs')
const file = (path) => new URL(`/pdfjs/${path}/`, location.origin).href // see vite.config.js

/** → { task, lib }: `await task.promise` is the document, task.destroy() ends its worker. */
export async function openPdf(url) {
  const lib = await loading()
  lib.GlobalWorkerOptions.workerSrc = workerUrl
  const task = lib.getDocument({
    url,
    // only the parts of the file that the pages being read need
    disableStream: true,
    disableAutoFetch: true,
    rangeChunkSize: 256 * 1024,
    // for files that do not bring everything they use
    cMapUrl: file('cmaps'),
    standardFontDataUrl: file('standard_fonts'),
    wasmUrl: file('wasm'),
    useWasm: false, // the site's Content-Security-Policy allows none: plain JavaScript instead
  })
  return { task, lib }
}

/** The number of the page that a link or a heading of the outline leads to, or null. */
export async function pageOf(pdf, dest) {
  try {
    const target = typeof dest === 'string' ? await pdf.getDestination(dest) : dest
    if (!Array.isArray(target)) return null
    const [ref] = target
    return (typeof ref === 'number' ? ref : await pdf.getPageIndex(ref)) + 1
  } catch {
    return null
  }
}

/** The PDF's own contents → [{ title, page, depth }], without what leads nowhere. */
export async function outlineOf(pdf) {
  const flat = []
  const walk = (items, depth) => items?.forEach((i) => {
    if (flat.length < 2000) flat.push({ title: i.title.trim(), dest: i.dest, depth })
    walk(i.items, depth + 1)
  })
  walk(await pdf.getOutline(), 0)
  const pages = await Promise.all(flat.map((i) => pageOf(pdf, i.dest)))
  return flat.map(({ title, depth }, i) => ({ title, depth, page: pages[i] })).filter((i) => i.title && i.page)
}
