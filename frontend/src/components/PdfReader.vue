<script setup>
// Reading a PDF in the site: one page at a time, or two like an open book. The page is in the
// address (?page=12), so that it can be linked to. ← → turn pages, as does swiping.
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { openPdf, outlineOf, pageOf } from '../lib/pdf.js'
import { pageNumber, spreadAt, turn } from '../lib/spreads.js'
import AppIcon from './AppIcon.vue'
import PdfPage from './PdfPage.vue'

const props = defineProps({
  url: { type: String, required: true },
  title: { type: String, required: true },
})
const route = useRoute()
const router = useRouter()

const reader = ref(null)
const stage = ref(null)
const lib = shallowRef(null)
const pdf = shallowRef(null)
const count = ref(0)
const page = ref(1)
const outline = ref([])
const error = ref(false)
const shown = shallowRef([]) // the open pages: [{ number, page, width, height }], once they are all there

// --- one page or two
const PAD = 16 // around the pages
const width = ref(0)
const room = ref(600) // for the height of a page
const canTwo = computed(() => width.value >= 640 && count.value > 1)
const choice = ref(localStorage.getItem('garina-pdf-pages')) // null: as fits
const two = computed(() => canTwo.value && (choice.value ? choice.value === 'two' : width.value >= 800))
function toggleTwo() {
  choice.value = two.value ? 'one' : 'two'
  localStorage.setItem('garina-pdf-pages', choice.value)
}

// --- size: the whole page is seen, unless it is made larger
const ZOOMS = [1, 1.25, 1.5, 2, 3]
const zoom = ref(1)
const fit = computed(() => {
  const w = shown.value.reduce((sum, p) => sum + p.width, 0)
  const h = Math.max(0, ...shown.value.map((p) => p.height))
  return w && width.value ? Math.max(0.05, Math.min((width.value - 2 * PAD) / w, (room.value - 2 * PAD) / h)) : 0
})
const scale = computed(() => fit.value * zoom.value)
const stageHeight = computed(() => (full.value ? null : `${Math.ceil(Math.max(0, ...shown.value.map((p) => p.height)) * fit.value) + 2 * PAD}px`))
const step = (by) => { zoom.value = ZOOMS[Math.max(0, Math.min(ZOOMS.length - 1, ZOOMS.indexOf(zoom.value) + by))] }
function measure() {
  if (!stage.value) return
  width.value = stage.value.offsetWidth // (with its scrollbar: else that would change the size it depends on)
  // all of the page in the window, below the site's header and the reader's own bar
  room.value = full.value ? stage.value.offsetHeight : Math.max(384, window.innerHeight - 52 - 56 - 16)
}

// --- the pages
let turning = 0
watch([pdf, page, two], async () => {
  if (!pdf.value) return
  const mine = ++turning
  try {
    const pages = await Promise.all(spreadAt(page.value, count.value, two.value).map((n) => pdf.value.getPage(n)))
    if (mine !== turning) return
    shown.value = pages.map((p) => ({ number: p.pageNumber, page: p, ...size(p) }))
    stage.value?.scrollTo(0, 0)
    // the next ones, to be there when they are wanted
    const next = turn(page.value, count.value, two.value, 1)
    if (next) for (const n of spreadAt(next, count.value, two.value)) pdf.value.getPage(n).then((p) => p.getOperatorList()).catch(() => {})
  } catch {
    if (mine === turning) error.value = true
  }
})
function size(p) {
  const { width: w, height: h } = p.getViewport({ scale: 1 })
  return { width: w, height: h }
}

const before = computed(() => turn(page.value, count.value, two.value, -1))
const after = computed(() => turn(page.value, count.value, two.value, 1))
const typed = ref('1')
watch(page, (n) => { typed.value = String(n) })
function go(n) {
  if (!n || !count.value) return
  page.value = pageNumber(n, count.value)
  typed.value = String(page.value)
  const { page: _, ...query } = route.query
  router.replace({ query: page.value > 1 ? { ...query, page: page.value } : query })
}
function jump() {
  go(pageNumber(typed.value, count.value))
  document.activeElement?.blur() // for ← → to turn pages again
}
async function follow(dest) {
  go(await pageOf(pdf.value, dest))
}
// another page in the address: a link to one, or going back
const here = route.path
watch(() => route.query.page, (n) => {
  if (route.path === here && count.value) page.value = pageNumber(n ?? 1, count.value)
})

// --- its contents
const contents = ref(null)
const section = computed(() => outline.value.findLastIndex((i) => i.page <= (shown.value.at(-1)?.number ?? page.value)))
function goTo(item) {
  contents.value.open = false
  go(item.page)
}

// --- keys, swiping, full screen
function onKey(e) {
  if (e.key === 'Escape' && contents.value?.open) contents.value.open = false
  if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey || zoom.value > 1) return // (zoomed in, they scroll)
  if (e.target.closest?.('input, textarea, select, [contenteditable], [role=menu], [role=dialog], dialog')) return
  const to = { ArrowLeft: before, ArrowRight: after, PageUp: full.value && before, PageDown: full.value && after }[e.key]
  if (!to) return
  e.preventDefault()
  go(to.value)
}
let touch = null
function onTouchStart(e) {
  touch = e.touches.length === 1 && zoom.value === 1 && (window.visualViewport?.scale ?? 1) < 1.05
    ? { x: e.touches[0].clientX, y: e.touches[0].clientY } : null
}
function onTouchEnd(e) {
  if (!touch || !window.getSelection().isCollapsed) return
  const x = e.changedTouches[0].clientX - touch.x
  const y = e.changedTouches[0].clientY - touch.y
  touch = null
  if (Math.abs(x) > 48 && Math.abs(x) > 2 * Math.abs(y)) go(x < 0 ? after.value : before.value)
}
const full = ref(false)
const canFull = document.fullscreenEnabled
function toggleFull() {
  if (full.value) document.exitFullscreen()
  else reader.value.requestFullscreen().catch(() => {})
}
function onFull() {
  full.value = document.fullscreenElement === reader.value
}
function onOutside(e) {
  if (contents.value?.open && !contents.value.contains(e.target)) contents.value.open = false
}

let task = null
let gone = false
const sizes = new ResizeObserver(measure)
onMounted(async () => {
  sizes.observe(stage.value)
  window.addEventListener('resize', measure)
  window.addEventListener('keydown', onKey)
  document.addEventListener('fullscreenchange', onFull)
  document.addEventListener('pointerdown', onOutside)
  measure()
  try {
    const opened = await openPdf(props.url)
    task = opened.task
    if (gone) return void task.destroy()
    const doc = await task.promise
    if (gone) return
    lib.value = opened.lib
    count.value = doc.numPages
    page.value = pageNumber(route.query.page ?? 1, doc.numPages)
    pdf.value = doc
    const found = await outlineOf(doc).catch(() => [])
    if (!gone) outline.value = found
  } catch {
    if (!gone) error.value = true
  }
})
onBeforeUnmount(() => {
  gone = true
  sizes.disconnect()
  window.removeEventListener('resize', measure)
  window.removeEventListener('keydown', onKey)
  document.removeEventListener('fullscreenchange', onFull)
  document.removeEventListener('pointerdown', onOutside)
  task?.destroy()
})
</script>

<template>
  <section ref="reader" class="pdf-reader" :class="{ full }" :aria-label="`Read ${title}`">
    <div class="controls">
      <div class="side">
        <details v-if="outline.length" ref="contents" class="toc">
          <summary class="btn btn-sm" title="Contents"><AppIcon name="Tree" /><span class="word">Contents</span></summary>
          <ol>
            <li v-for="(item, i) in outline" :key="i">
              <button type="button" :style="{ '--depth': item.depth }" :aria-current="i === section ? 'location' : null" @click="goTo(item)">
                <span>{{ item.title }}</span><span class="at">{{ item.page }}</span>
              </button>
            </li>
          </ol>
        </details>
      </div>
      <div class="pages">
        <button type="button" class="btn btn-icon btn-sm" :disabled="!before" aria-label="Previous page" title="Previous page (←)" @click="go(before)"><AppIcon name="ChevronLeft" :size="20" /></button>
        <form @submit.prevent="jump">
          <input v-model="typed" class="input input-sm" inputmode="numeric" aria-label="Page" :disabled="!count" autocomplete="off" @focus="$event.target.select()" @blur="typed = String(page)" />
          <span>of {{ count || '…' }}</span>
        </form>
        <button type="button" class="btn btn-icon btn-sm" :disabled="!after" aria-label="Next page" title="Next page (→)" @click="go(after)"><AppIcon name="ChevronRight" :size="20" /></button>
      </div>
      <div class="side end">
        <button type="button" class="btn btn-icon btn-sm zoom" :disabled="zoom === ZOOMS[0]" aria-label="Smaller" title="Smaller" @click="step(-1)"><AppIcon name="ZoomOut" /></button>
        <button type="button" class="btn btn-icon btn-sm zoom" :disabled="zoom === ZOOMS.at(-1)" aria-label="Larger" title="Larger" @click="step(1)"><AppIcon name="ZoomIn" /></button>
        <button v-if="canTwo" type="button" class="btn btn-icon btn-sm" :aria-label="two ? 'One page at a time' : 'Two pages at a time'" :title="two ? 'One page at a time' : 'Two pages at a time'" @click="toggleTwo"><AppIcon :name="two ? 'OnePage' : 'Book'" /></button>
        <button v-if="canFull" type="button" class="btn btn-icon btn-sm" :aria-label="full ? 'Leave full screen' : 'Full screen'" :title="full ? 'Leave full screen (Esc)' : 'Full screen'" @click="toggleFull"><AppIcon :name="full ? 'Minimize' : 'Maximize'" /></button>
      </div>
    </div>
    <div ref="stage" class="stage" :class="{ zoomed: zoom > 1 }" :tabindex="zoom > 1 ? 0 : null" :style="{ height: shown.length ? stageHeight : null }" @touchstart.passive="onTouchStart" @touchend.passive="onTouchEnd">
      <p v-if="error" class="message" role="alert">The PDF could not be shown here. You can still open or download it above.</p>
      <div v-else-if="!scale" class="message"><span class="spinner spinner-lg" role="status" aria-label="Loading"></span></div>
      <div v-else class="spread">
        <PdfPage v-for="p in shown" :key="p.number" :lib="lib" :page="p.page" :scale="scale" :style="{ width: `${p.width * scale}px`, height: `${p.height * scale}px` }" @go="follow" />
      </div>
    </div>
  </section>
</template>

<style scoped>
.pdf-reader {
  scroll-margin-top: var(--spacing-header);
  border-radius: var(--radius-panel);
  background: var(--color-surface);
}
.controls {
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 0.5rem;
  min-height: 3.5rem;
  padding: 0.5rem 0.75rem;
}
.side,
.pages,
.pages form {
  display: flex;
  align-items: center;
  gap: 0.25rem;
}
.end {
  justify-content: flex-end;
}
.pages form {
  gap: 0.5rem;
  white-space: nowrap;
}
.pages input {
  width: 3.5rem;
  text-align: center;
}
.toc {
  position: relative;
}
.toc summary {
  list-style: none;
  cursor: pointer;
}
.toc summary::-webkit-details-marker {
  display: none;
}
.toc ol {
  position: absolute;
  z-index: 11;
  top: calc(100% + 0.25rem);
  left: 0;
  width: min(20rem, 80vw);
  max-height: min(28rem, 60dvh);
  margin: 0;
  padding: 0.375rem;
  overflow-y: auto;
  list-style: none;
  border-radius: 1.25rem;
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
}
.toc li button {
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  width: 100%;
  padding: 0.375rem 0.875rem 0.375rem calc(0.875rem + var(--depth) * 1rem);
  border-radius: 1rem;
  background: none;
  color: var(--color-ink);
  font-size: 0.9375rem;
  text-align: left;
  cursor: pointer;
}
.toc li button:hover {
  background: var(--color-hover);
}
.toc [aria-current] {
  color: var(--color-accent);
  font-weight: 700;
}
.at {
  color: var(--color-ink-faint);
  font-weight: 400;
}
.stage {
  display: flex;
  min-height: 12rem;
  overflow: hidden;
  touch-action: pan-y pinch-zoom;
}
.stage.zoomed {
  overflow: auto;
  touch-action: auto;
}
.spread {
  display: flex;
  margin: auto; /* centred, and still scrolled to its edges when larger */
  padding: 1rem;
}
/* Two pages lie open like a book: neither casts its shadow on the other, both darken a little towards the spine. */
.spread > :not(:only-child)::after {
  content: '';
  position: absolute;
  inset: 0;
  background: linear-gradient(to var(--outwards), oklch(0 0 0 / 0.07), oklch(0 0 0 / 0.035) 0.375rem, oklch(0 0 0 / 0.01) 0.75rem, transparent 1.125rem);
  pointer-events: none;
}
.spread > :first-child:not(:only-child) {
  --outwards: left;
  clip-path: inset(-2rem 0 -2rem -2rem);
}
.spread > :last-child:not(:only-child) {
  --outwards: right;
  clip-path: inset(-2rem -2rem -2rem -1px); /* its border stays, as the line of the fold */
}
.message {
  margin: auto;
  padding: 2rem;
  text-align: center;
  color: var(--color-ink-soft);
}
.full {
  display: flex;
  flex-direction: column;
  height: 100dvh;
  border-radius: 0;
}
.full .stage {
  flex: 1;
  min-height: 0;
}
@media (max-width: 40rem) {
  .controls {
    grid-template-columns: auto 1fr auto;
    gap: 0.25rem;
    padding-inline: 0.375rem;
  }
  .pages {
    justify-content: center;
  }
  .pages input {
    width: 2.375rem;
  }
  .word,
  .zoom { /* two fingers do that */
    display: none;
  }
}
</style>
