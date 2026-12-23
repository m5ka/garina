<script setup>
// A picture opened large, over everything (a native modal dialog: focus stays inside, Esc
// closes it), with its caption and credit; ← → step through the others.
import { computed, nextTick, onMounted, ref } from 'vue'
import CdsIcon from './CdsIcon.vue'
import PictureCredit from './PictureCredit.vue'
import { renderInline } from '../lib/markdown.js'
import { withoutMarks } from '../lib/scripts.js'

// pictures: [{ url, width, height, caption, translation?, author, licence, licence_url, source_url, sense? }]
// (caption and translation: Markdown as in renderInline)
const props = defineProps({ pictures: { type: Array, required: true }, start: { type: Number, default: 0 } })
const emit = defineEmits(['close'])

const dialog = ref(null)
const index = ref(props.start)
const current = computed(() => props.pictures[index.value])
const many = computed(() => props.pictures.length > 1)

onMounted(async () => {
  await nextTick()
  dialog.value?.showModal()
})
function close() {
  dialog.value?.close()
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
  <dialog ref="dialog" class="viewer" aria-label="Picture" @close="emit('close')" @keydown="onKey" @click="onClick">
    <figure v-if="current" class="figure">
      <img :src="current.url" :width="current.width" :height="current.height" :alt="withoutMarks(current.caption) || 'Picture'" class="image" />
      <figcaption v-if="current.caption || hasCredit || current.sense || many" class="caption">
        <p v-if="current.caption || current.sense">
          <span v-if="current.sense" class="sense">{{ current.sense }}</span>
          <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
          <span class="inline-md" v-html="renderInline(current.caption)"></span>
        </p>
        <!-- eslint-disable-next-line vue/no-v-html -- sanitised: bold and italics only -->
        <p v-if="current.translation" class="translation inline-md" v-html="renderInline(current.translation)"></p>
        <p v-if="hasCredit" class="credit"><PictureCredit :picture="current" /></p>
        <p v-if="many" class="count">{{ index + 1 }} of {{ pictures.length }}</p>
      </figcaption>
    </figure>
    <button type="button" autofocus class="close cds--btn cds--btn--ghost cds--btn--icon-only" aria-label="Close" title="Close (Esc)" @click="close"><CdsIcon name="Close" /></button>
    <template v-if="many">
      <button type="button" class="nav prev cds--btn cds--btn--ghost cds--btn--icon-only" aria-label="Previous picture" title="Previous (←)" @click="step(-1)"><CdsIcon name="ArrowLeft" /></button>
      <button type="button" class="nav next cds--btn cds--btn--ghost cds--btn--icon-only" aria-label="Next picture" title="Next (→)" @click="step(1)"><CdsIcon name="ArrowRight" /></button>
    </template>
  </dialog>
</template>

<style scoped>
.viewer {
  width: 100vw;
  height: 100dvh;
  max-width: none;
  max-height: none;
  margin: 0;
  padding: 3rem 4rem;
  border: 0;
  background: transparent;
  display: grid;
  place-items: center;
}
.viewer:not([open]) {
  display: none;
}
.viewer::backdrop {
  background: rgb(22 22 22 / 0.88);
}
.figure {
  margin: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  max-width: 100%;
  max-height: 100%;
  min-height: 0;
}
.image {
  display: block;
  max-width: min(100%, 1600px);
  max-height: calc(100dvh - 12rem);
  width: auto;
  height: auto;
  object-fit: contain;
  background: var(--cds-layer-01);
}
.caption {
  max-width: 44rem;
  margin-top: 0.75rem;
  color: #f4f4f4;
  font-size: 0.875rem;
  text-align: center;
}
.caption p + p {
  margin-top: 0.25rem;
}
.sense {
  margin-right: 0.35rem;
  padding: 0 0.35rem;
  border-radius: 0.5rem;
  background: rgb(255 255 255 / 0.15);
  font-size: 0.75rem;
}
.translation {
  color: #c6c6c6;
}
.credit,
.count {
  color: #c6c6c6;
  font-size: 0.75rem;
}
.credit :deep(a) {
  color: #a6c8ff;
}
.close,
.nav {
  position: fixed;
  color: #f4f4f4;
  background: rgb(0 0 0 / 0.45);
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
  background: rgb(255 255 255 / 0.2);
}
@media (max-width: 640px) {
  .viewer {
    padding: 3rem 0.5rem;
  }
  .nav {
    top: auto;
    bottom: 0.75rem;
    transform: none;
  }
}
</style>
