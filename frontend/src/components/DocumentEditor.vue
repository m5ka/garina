<script setup>
// The editor of a long text: its buttons, fields (the slot), the Markdown and a preview of it.
// `text` is what useTextForm (lib/textForm.js) returns.
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { followTo } from '../lib/follow.js'
import { renderArticle } from '../lib/markdown.js'
import AppIcon from './AppIcon.vue'
import ArticleBody from './ArticleBody.vue'
import LoadError from './LoadError.vue'
import MarkdownEditor from './MarkdownEditor.vue'
import WorkPreface from './WorkPreface.vue'

const props = defineProps({
  text: { type: Object, required: true },
  heading: { type: String, required: true },
  view: { type: Object, required: true }, // the route of the text's page (for a new one: of the list)
  label: { type: String, default: 'Text' },
  canDelete: Boolean,
  noText: Boolean, // only the fields: there is no Markdown to write (now)
})
const emit = defineEmits(['delete'])

// --- preview, a moment after typing stops; beside the text where there is room
const preview = ref(localStorage.getItem('garina-wiki-preview') !== 'off' && window.matchMedia('(min-width: 66rem)').matches)
watch(preview, (on) => localStorage.setItem('garina-wiki-preview', on ? 'on' : 'off'))
const previewed = ref('')
const previewedPreface = ref('') // (works have one)
let timer
watch(() => [props.text.form?.body, props.text.form?.preface], ([body, preface], before) => {
  const show = () => {
    previewed.value = body || ''
    previewedPreface.value = preface || ''
  }
  clearTimeout(timer)
  if (body == null || before?.[0] == null) show()
  else timer = setTimeout(show, 200)
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))
const pictures = props.text.pictures
const render = (text, options) => renderArticle(text, { pictures, showMissing: true, title: props.text.form?.title.trim(), ...options })
const rendered = computed(() => render(previewed.value, { lines: true }))
const preface = computed(() => render(previewedPreface.value, { idPrefix: 'p-' }))
// pictures written in by hand (or pasted with other text)
watch([previewed, previewedPreface], (texts) => {
  for (const [, id] of texts.join('\n').matchAll(/\]\(\s*picture:(\d{1,9})\b/g)) {
    if (id in pictures) continue
    pictures[id] = null
    api.get(`/pictures/${id}`).then((p) => { pictures[id] = p }).catch((e) => { if (e.status !== 404) delete pictures[id] })
  }
})

// --- beside the text, the preview scrolls along with it
const editor = ref(null)
const pane = ref(null)
const paneContents = ref(null)
let frame
function follow() {
  cancelAnimationFrame(frame)
  frame = requestAnimationFrame(() => {
    const el = pane.value
    const at = el && el.scrollHeight > el.clientHeight && editor.value?.measure()
    if (!at) return
    const { top, bottom } = el.getBoundingClientRect()
    const points = [{ from: at.text.top, to: 0 }]
    for (const block of el.querySelectorAll('[data-line]')) {
      if (getComputedStyle(block).float !== 'none') continue // not level with the text around it
      points.push({ from: at.lineTop(Number(block.dataset.line)), to: block.getBoundingClientRect().top - top + el.scrollTop })
    }
    points.push({ from: at.text.bottom, to: el.scrollHeight })
    el.scrollTop = followTo({ points, text: at.text, seen: at.seen, cursor: at.cursor, pane: { top, bottom: Math.min(bottom, window.innerHeight) } })
  })
}
watch([rendered, preface], follow, { flush: 'post' })
const resized = new ResizeObserver(follow)
watch(paneContents, (el, before) => {
  if (before) resized.unobserve(before)
  if (el) resized.observe(el)
}, { flush: 'post' })
onMounted(() => {
  window.addEventListener('scroll', follow, { passive: true })
  window.addEventListener('resize', follow)
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', follow)
  window.removeEventListener('resize', follow)
  resized.disconnect()
  cancelAnimationFrame(frame)
})
</script>

<template>
  <div class="editor" :class="{ wide: preview && !noText }">
    <div v-if="text.error" class="notice tone-error form-error" role="alert"><strong>Not saved</strong>{{ text.error }}</div>
    <div v-if="text.conflict" class="button-row form-error">
      <RouterLink :to="view" target="_blank" class="btn btn-sm">See their version</RouterLink>
      <button type="button" class="btn btn-sm" @click="text.loadLatest()">Load the latest version</button>
      <button type="button" class="btn btn-danger btn-sm" @click="text.save({ overwrite: true })">Save mine anyway</button>
    </div>
    <template v-if="text.form">
      <header class="head">
        <div>
          <p class="crumb"><slot name="crumb" /></p>
          <h1 class="title-1">{{ heading }}</h1>
        </div>
        <div class="button-row">
          <span v-if="text.dirty" class="unsaved">Unsaved changes</span>
          <button v-if="canDelete" type="button" class="btn btn-danger" @click="emit('delete')">Delete</button>
          <RouterLink :to="view" class="btn btn-secondary">Cancel</RouterLink>
          <button type="button" class="btn btn-primary" :disabled="text.saving" title="Save (Ctrl+S)" @click="text.save()">{{ text.saving ? 'Saving…' : 'Save' }}</button>
        </div>
      </header>

      <div class="fields"><slot /></div>

      <div v-if="!noText" class="panes" :class="{ both: preview }">
        <!-- eslint-disable-next-line vue/no-mutating-props -- a form shared with the view around this -->
        <MarkdownEditor
          ref="editor" v-model="text.form.body" class="pane-text" :pictures="pictures" :title="text.form.title.trim()" :label="label"
          placeholder="Write in Markdown. Type [[ to link a word of the dictionary." @picture="(p) => (pictures[p.id] = p)" @cursor="follow"
        >
          <template #tools>
            <button type="button" class="tool preview-toggle" :aria-pressed="preview" @click="preview = !preview">{{ preview ? 'Hide preview' : 'Preview' }}</button>
          </template>
        </MarkdownEditor>
        <section v-if="preview" ref="pane" class="pane-preview" aria-label="Preview">
          <div ref="paneContents">
            <WorkPreface v-if="previewedPreface.trim()" :article="preface" new-tab />
            <ArticleBody v-if="previewed.trim()" :article="rendered" new-tab />
            <p v-else class="help">The text appears here as you write.</p>
          </div>
        </section>
      </div>
    </template>
    <LoadError v-else-if="text.failed" :error="text.failed" @retry="text.load()" />
    <div v-else class="skeleton" style="--lines: 8" role="status" aria-label="Loading"></div>
  </div>
</template>

<style scoped>
.editor {
  max-width: 56rem;
  margin: 0 auto;
  padding: 0 1.5rem 6rem;
}
.editor.wide {
  max-width: 90rem;
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  margin-bottom: 1.5rem;
  padding: 1rem 0;
  background: var(--color-page);
}
/* Save stays in reach in a long text, with the editor's toolbar below it */
@media (min-width: 42rem) {
  .editor {
    --md-tools-top: calc(var(--spacing-header) + 6rem);
  }
  .head {
    position: sticky;
    top: var(--spacing-header);
    z-index: 20;
    flex-wrap: nowrap;
    height: 6rem;
    margin-bottom: 0.5rem;
  }
}
.crumb {
  margin-bottom: 0.25rem;
  font-size: 0.875rem;
}
.unsaved {
  font-size: 0.875rem;
  font-style: italic;
  color: var(--color-ink-soft);
}
.form-error {
  max-width: none;
  margin-bottom: 1.5rem;
}
.fields {
  display: grid;
  grid-template-columns: repeat(6, minmax(0, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}
.fields > :deep(*) {
  grid-column: span 2;
}
.fields > :deep(.half) {
  grid-column: span 3;
}
.fields > :deep(.full) {
  grid-column: 1 / -1;
}
.fields :deep(.title-input) {
  height: 3rem;
  font-size: 1.5rem;
}
.panes.both {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1.5rem;
}
.pane-text {
  align-self: start;
  min-width: 0;
}
.pane-preview {
  min-width: 0;
  padding: 0.75rem 1.5rem 1.5rem;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-panel);
}
@media (min-width: 66.01rem) {
  .pane-preview {
    position: sticky;
    top: var(--md-tools-top);
    align-self: start;
    max-height: calc(100dvh - var(--md-tools-top) - 1rem);
    overflow-y: auto;
    overscroll-behavior: contain; /* else the page moves on at its end, and it jumps back */
  }
}
.preview-toggle {
  margin-left: auto;
  color: var(--color-link) !important;
}
@media (max-width: 66rem) {
  /* no room for both: the preview takes the text's place */
  .panes.both {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }
  .panes.both :deep(.md-editor .wrap),
  .panes.both :deep(.md-editor .tools > :not(.preview-toggle)) {
    display: none;
  }
  /* the way back to the text stays in reach */
  .panes.both .pane-text {
    position: sticky;
    top: var(--md-tools-top, var(--spacing-header));
    z-index: 6;
  }
}
@media (max-width: 40rem) {
  .fields > :deep(:is(*, .half)) {
    grid-column: 1 / -1;
  }
}
</style>
