<script setup>
// One page of a PDF: its picture, its text over it (to select, and for screen readers), its links.
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({
  lib: { type: Object, required: true }, // PDF.js
  page: { type: Object, required: true },
  scale: { type: Number, required: true },
})
const emit = defineEmits(['go']) // a link within the PDF, with where it leads

const MAX_PIXELS = 16e6 // more than this some phones refuse to draw
const picture = ref(null)
const words = ref(null)
const links = ref([])
const failed = ref(false)
let drawing = null
let layer = null
let gone = false

async function draw() {
  drawing?.cancel()
  const { page, scale } = props
  const { width, height } = page.getViewport({ scale })
  const sharp = Math.min(window.devicePixelRatio || 1, Math.sqrt(MAX_PIXELS / (width * height)))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.floor(width * sharp))
  canvas.height = Math.max(1, Math.floor(height * sharp))
  const task = drawing = page.render({ canvas, viewport: page.getViewport({ scale: scale * sharp }) })
  try {
    await task.promise
    // the last picture stays, stretched, until the new one is there
    if (!gone && task === drawing) picture.value.replaceChildren(canvas)
  } catch (e) {
    if (e?.name !== 'RenderingCancelledException' && !gone) failed.value = true
  }
}
async function read() {
  // (its size follows --total-scale-factor: made once for every scale)
  layer = new props.lib.TextLayer({
    textContentSource: props.page.streamTextContent(), container: words.value, viewport: props.page.getViewport({ scale: 1 }),
  })
  await layer.render().catch(() => {}) // cancelled, or a page without readable text
}
async function findLinks() {
  const view = props.page.getViewport({ scale: 1 })
  const found = await props.page.getAnnotations({ intent: 'display' }).catch(() => [])
  links.value = found.filter((a) => a.subtype === 'Link' && (a.dest || /^(https?|mailto):/i.test(a.url || ''))).map((a) => {
    const [x1, y1] = view.convertToViewportPoint(a.rect[0], a.rect[1])
    const [x2, y2] = view.convertToViewportPoint(a.rect[2], a.rect[3])
    const part = (n, of) => `${(n / of) * 100}%`
    return {
      url: a.dest ? null : a.url, dest: a.dest,
      style: {
        left: part(Math.min(x1, x2), view.width), top: part(Math.min(y1, y2), view.height),
        width: part(Math.abs(x2 - x1), view.width), height: part(Math.abs(y2 - y1), view.height),
      },
    }
  })
}
onMounted(() => { draw(); read(); findLinks() })
watch(() => props.scale, draw)
onBeforeUnmount(() => {
  gone = true
  drawing?.cancel()
  layer?.cancel()
})
</script>

<template>
  <div class="pdf-page" role="group" :aria-label="`Page ${page.pageNumber}`" :style="{ '--total-scale-factor': scale }">
    <div ref="picture" class="picture" aria-hidden="true"></div>
    <div ref="words" class="textLayer"></div>
    <template v-for="(l, i) in links" :key="i">
      <a v-if="l.url" class="link" :href="l.url" :style="l.style" target="_blank" rel="noopener noreferrer" :aria-label="l.url"></a>
      <button v-else type="button" class="link" :style="l.style" aria-label="Go to the page this leads to" @click="emit('go', l.dest)"></button>
    </template>
    <p v-if="failed" class="failed">This page could not be shown.</p>
  </div>
</template>

<style>
/* The page is paper: white in the dark theme too. The text layer's rules are those of PDF.js
   (web/pdf_viewer.css), as far as they are needed for selecting text. */
.pdf-page {
  --scale-round-x: 1px;
  --scale-round-y: 1px;
  position: relative;
  flex: none;
  background: #fff;
  color: #000;
  box-shadow: 0 0 0 1px oklch(0 0 0 / 0.08), 0 0.25rem 1rem oklch(0 0 0 / 0.15);

  .picture,
  .picture canvas {
    display: block;
    width: 100%;
    height: 100%;
  }
  .link {
    position: absolute;
    z-index: 2;
    background: none;
    cursor: pointer;
  }
  .link:hover {
    background: color-mix(in oklab, var(--color-accent) 15%, transparent);
  }
  .failed {
    position: absolute;
    inset: 40% 1rem auto;
    text-align: center;
  }
  .textLayer {
    position: absolute;
    inset: 0;
    overflow: clip;
    line-height: 1;
    text-align: initial;
    text-size-adjust: none;
    transform-origin: 0 0;
    --min-font-size: 1;
    --text-scale-factor: calc(var(--total-scale-factor) * var(--min-font-size));
    --min-font-size-inv: calc(1 / var(--min-font-size));
  }
  .textLayer :is(span, br) {
    position: absolute;
    color: transparent;
    white-space: pre;
    cursor: text;
    transform-origin: 0 0;
  }
  .textLayer > :not(.markedContent),
  .textLayer .markedContent span:not(.markedContent) {
    z-index: 1;
    --font-height: 0;
    --scale-x: 1;
    --rotate: 0deg;
    font-size: calc(var(--text-scale-factor) * var(--font-height));
    transform: rotate(var(--rotate)) scaleX(var(--scale-x)) scale(var(--min-font-size-inv));
  }
  .textLayer .markedContent {
    display: contents;
  }
  .textLayer ::selection {
    background: color-mix(in srgb, #1f3f9f 30%, transparent);
    color: transparent;
  }
  .textLayer br::selection {
    background: transparent;
  }
}
</style>
