<script setup>
// A picture opened large, over everything (a native modal dialog: focus stays inside, Esc
// closes it), with its caption and credit; ← → step through the others. It grows out of the
// thumbnail it was opened from, and goes back into the one of the picture shown last.
import { computed, nextTick, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import PictureCredit from './PictureCredit.vue'
import { morph } from '../lib/morph.js'
import { renderInline } from '../lib/markdown.js'
import { withoutMarks } from '../lib/scripts.js'

// pictures: [{ url, thumb, width, height, caption, translation?, author, licence, licence_url, source_url, sense? }]
// (caption and translation: Markdown as in renderInline)
const props = defineProps({
  pictures: { type: Array, required: true },
  start: { type: Number, default: 0 },
  thumb: { type: Function, default: () => null }, // index → the thumbnail's element on the page, if it has one
})
const emit = defineEmits(['close'])

const dialog = ref(null)
const image = ref(null)
const index = ref(props.start)
const current = computed(() => props.pictures[index.value])
const many = computed(() => props.pictures.length > 1)

// only a thumbnail that can be seen: nothing flies in from beyond the edge
function thumbnail() {
  const el = props.thumb(index.value)
  const box = el?.getBoundingClientRect()
  return box?.width && box.bottom > 0 && box.top < innerHeight ? el : null
}
onMounted(async () => {
  await nextTick()
  if (dialog.value) morph('picture', () => dialog.value?.showModal(), () => ({ picture: thumbnail() }), () => ({ picture: image.value }))
})
let closing = false
function close() {
  if (closing) return
  closing = true
  morph('picture', () => dialog.value?.close(), () => ({ picture: image.value }), () => ({ picture: thumbnail() }))
}
function step(by) {
  index.value = (index.value + by + props.pictures.length) % props.pictures.length
}
function onKey(e) {
  // the word list listens on the window: keys used here stop here
  e.stopPropagation()
  if (e.key === 'ArrowRight' && many.value) step(1)
  else if (e.key === 'ArrowLeft' && many.value) step(-1)
}
// a click on the backdrop (the dialog itself, outside the figure) closes it
function onClick(e) {
  if (e.target === dialog.value) close()
}
const hasCredit = computed(() => !!(current.value?.author || current.value?.licence || current.value?.source_url))
</script>

<template>
  <dialog ref="dialog" class="viewer" aria-label="Picture" @cancel.self.prevent="close" @close="emit('close')" @keydown="onKey" @click="onClick">
    <figure v-if="current" class="figure">
      <img
        :key="current.url"
        ref="image"
        :src="current.url"
        :width="current.width"
        :height="current.height"
        :alt="withoutMarks(current.caption) || 'Picture'"
        class="image"
        :style="{ '--w': current.width, '--h': current.height, backgroundImage: current.thumb && `url('${current.thumb}')` }"
        @load="$event.target.style.backgroundImage = 'none'"
      />
      <figcaption v-if="current.caption || hasCredit || current.sense || many" class="caption">
        <p v-if="current.caption || current.sense" class="oderian">
          <span v-if="current.sense" class="sense">{{ current.sense }}</span>
          <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
          <span v-html="renderInline(current.caption)"></span>
        </p>
        <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
        <p v-if="current.translation" class="translation" v-html="renderInline(current.translation)"></p>
        <p v-if="hasCredit" class="credit"><PictureCredit :picture="current" /></p>
        <p v-if="many" class="count">{{ index + 1 }} of {{ pictures.length }}</p>
      </figcaption>
    </figure>
    <button type="button" autofocus class="close btn btn-icon" aria-label="Close" title="Close (Esc)" @click="close"><AppIcon name="Close" /></button>
    <template v-if="many">
      <button type="button" class="nav prev btn btn-icon" aria-label="Previous picture" title="Previous (←)" @click="step(-1)"><AppIcon name="ArrowLeft" /></button>
      <button type="button" class="nav next btn btn-icon" aria-label="Next picture" title="Next (→)" @click="step(1)"><AppIcon name="ArrowRight" /></button>
    </template>
  </dialog>
</template>

<style scoped>
.viewer {
  width: 100vw;
  height: 100dvh;
  max-width: none;
  max-height: none;
  --side: 4rem;
  padding: 3rem var(--side);
  background: transparent;
  display: grid;
  place-items: center;
  color-scheme: dark; /* pictures are looked at in the dark, whatever the theme */
  color: var(--color-ink);
}
.viewer:not([open]) {
  display: none;
}
.viewer::backdrop {
  background: color-mix(in oklab, var(--color-page) 92%, transparent);
}
.figure {
  display: flex;
  flex-direction: column;
  align-items: center;
  max-width: 100%;
  max-height: 100%;
  min-height: 0;
}
.image {
  display: block;
  /* its final size from the start: until it has loaded, the thumbnail stands in for it, behind it */
  width: min(var(--w) * 1px, 1600px, 100vw - 2 * var(--side), (100dvh - 12rem) * var(--w) / var(--h));
  height: auto;
  aspect-ratio: var(--w) / var(--h);
  border-radius: 1rem;
  background: var(--color-surface) center / 100% 100% no-repeat;
}
.caption {
  max-width: 44rem;
  margin-top: 0.75rem;
  font-size: 0.875rem;
  text-align: center;
}
.caption p + p {
  margin-top: 0.125rem;
}
/* the caption and its translation belong together; where the picture is from stands apart */
.caption .oderian + .credit,
.caption .translation + .credit {
  margin-top: 0.625rem;
}
.sense {
  margin-right: 0.35rem;
  padding: 0 0.35rem;
  border-radius: 0.5rem;
  background: var(--color-fill-strong);
  font-size: 0.75rem;
}
.oderian {
  font-size: 1.0625rem;
}
.translation {
  font-style: italic;
  :deep(em) { font-style: normal; } /* still stands out */
  color: var(--color-ink-soft);
}
.credit,
.count {
  color: var(--color-ink-soft);
  font-size: 0.75rem;
}
.credit :deep(a) {
  color: var(--color-link);
}
.close,
.nav {
  position: fixed;
  background: var(--color-fill);
  border-radius: 50%;
}
.close {
  top: 0.75rem;
  right: 0.75rem;
}
.nav {
  top: 50%;
  transform: translateY(-50%);
}
.prev {
  left: 0.75rem;
}
.next {
  right: 0.75rem;
}
.close:hover,
.nav:hover {
  background: var(--color-fill-strong);
}
@media (max-width: 640px) {
  .viewer {
    --side: 0.5rem;
  }
  .nav {
    top: auto;
    bottom: 0.75rem;
    transform: none;
  }
}
</style>

<style>
/* thumbnail and picture may be cropped differently: both fill the frame as it grows */
::view-transition-group(picture) {
  overflow: clip;
  border-radius: 1rem;
  animation-duration: 0.28s;
  animation-timing-function: cubic-bezier(0.2, 0, 0, 1);
}
::view-transition-old(picture),
::view-transition-new(picture) {
  height: 100%;
  object-fit: cover;
}
</style>
