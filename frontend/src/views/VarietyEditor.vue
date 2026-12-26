<script setup>
// Writing about a variety (dialect) of Oderian: its name, address and page.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import { askConfirm } from '../lib/confirm.js'
import { setTitle } from '../lib/title.js'
import { slugify } from '../lib/slug.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import CdsIcon from '../components/CdsIcon.vue'
import MarkdownEditor from '../components/MarkdownEditor.vue'

const route = useRoute()
const router = useRouter()
const isNew = computed(() => route.name === 'variety-new')
const form = ref(null) // { name, slug, body }
const loaded = ref(null) // the variety as it was opened
const original = ref('')
const error = ref('')
const conflict = ref(false)
const saving = ref(false)
const pictures = reactive({}) // library pictures by id; null: not there

const payload = () => ({ name: form.value.name.trim(), slug: form.value.slug.trim(), body: form.value.body.trim() })
const dirty = computed(() => form.value && JSON.stringify(payload()) !== original.value)

async function load() {
  error.value = ''
  conflict.value = false
  form.value = null
  if (isNew.value) {
    loaded.value = null
    form.value = { name: '', slug: '', body: '' }
    original.value = JSON.stringify(payload())
    setTitle('New variety')
    return
  }
  try {
    const v = await api.get(`/varieties/${encodeURIComponent(route.params.slug)}`)
    loaded.value = v
    for (const p of v.pictures) pictures[p.id] = p
    form.value = { name: v.name, slug: v.slug, body: v.body }
    original.value = JSON.stringify(payload())
    setTitle(`Edit ${v.name}`)
  } catch (e) {
    error.value = e.message
  }
}
watch(() => `${String(route.name)}/${route.params.slug || ''}`, (key) => { if (/^variety-(new|edit)\//.test(key)) load() }, { immediate: true })

function mayLeave() {
  if (!dirty.value || saving.value) return true
  return askConfirm({
    label: 'Unsaved changes', title: 'Leave without saving?', body: 'Your changes to this variety will be lost.',
    confirmText: 'Leave', cancelText: 'Keep editing', danger: true,
  })
}
onBeforeRouteLeave(mayLeave)
onBeforeRouteUpdate(mayLeave)
function beforeUnload(e) {
  if (!dirty.value) return
  e.preventDefault()
  e.returnValue = ''
}
function onKey(e) {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    save()
  }
}
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', onKey)
  clearTimeout(previewTimer)
})

const address = computed(() => slugify(form.value?.slug) || slugify(form.value?.name))

// --- preview, a moment after typing stops; beside the text where there is room
const preview = ref(localStorage.getItem('garina-wiki-preview') !== 'off' && window.matchMedia('(min-width: 66rem)').matches)
watch(preview, (on) => localStorage.setItem('garina-wiki-preview', on ? 'on' : 'off'))
const previewed = ref('')
let previewTimer
watch(() => form.value?.body, (body, before) => {
  clearTimeout(previewTimer)
  if (body == null || before == null) previewed.value = body || ''
  else previewTimer = setTimeout(() => { previewed.value = body }, 200)
})
const rendered = computed(() => renderArticle(previewed.value, { pictures, showMissing: true, title: form.value?.name.trim() }))
// pictures written in by hand (or pasted with other text)
watch(previewed, (body) => {
  for (const [, id] of body.matchAll(/\]\(\s*picture:(\d{1,9})\b/g)) {
    if (id in pictures) continue
    pictures[id] = null
    api.get(`/pictures/${id}`).then((p) => { pictures[id] = p }).catch((e) => { if (e.status !== 404) delete pictures[id] })
  }
})

async function save({ overwrite = false } = {}) {
  if (saving.value || !form.value) return
  error.value = !form.value.name.trim() ? 'The variety needs a name.'
    : !address.value ? 'Give the variety an address: its name has no letters from a to z to make one from.' : ''
  conflict.value = false
  if (error.value) return
  saving.value = true
  try {
    const data = { ...payload(), base_updated_at: overwrite ? null : loaded.value?.updated_at || null }
    const saved = isNew.value ? await api.post('/varieties', data) : await api.put(`/varieties/${loaded.value.slug}`, data)
    original.value = JSON.stringify(payload())
    loadMeta() // the list of varieties
    toast(isNew.value ? `Added ${saved.name}` : `Saved ${saved.name}`)
    await router.push({ name: 'variety', params: { slug: saved.slug } })
  } catch (e) {
    error.value = e.message
    conflict.value = e.code === 'conflict'
    if (e.status === 401) store.signInOpen = true
  } finally {
    saving.value = false
  }
}
async function loadLatest() {
  const ok = await askConfirm({
    label: 'Someone else’s changes', title: 'Load the latest version?',
    body: 'Your changes in this form will be lost. To keep something, copy it first.',
    confirmText: 'Load latest', cancelText: 'Keep editing', danger: true,
  })
  if (ok) load()
}
async function remove() {
  const n = loaded.value.entry_count
  const ok = await askConfirm({
    label: 'Delete variety', title: `Delete “${loaded.value.name}”?`,
    body: `Its page will be gone${n ? `, and so will any forms in it. ${n} ${n === 1 ? 'word is' : 'words are'} marked as having to do with it: ${n === 1 ? 'it stays' : 'they stay'}, but as standard Oderian` : ''}.`,
    confirmText: 'Delete', danger: true,
  })
  if (!ok) return
  try {
    await api.delete(`/varieties/${loaded.value.slug}`)
    original.value = JSON.stringify(payload())
    loadMeta()
    toast(`Deleted ${loaded.value.name}`)
    router.push({ name: 'about' })
  } catch (e) {
    error.value = e.message
  }
}
function cancel() {
  router.push(isNew.value ? { name: 'about' } : { name: 'variety', params: { slug: loaded.value.slug } })
}
</script>

<template>
  <div class="editor" :class="{ wide: preview }">
    <div v-if="error" class="cds--inline-notification cds--inline-notification--error cds--inline-notification--low-contrast form-error" role="alert">
      <div class="cds--inline-notification__details"><div class="cds--inline-notification__text-wrapper">
        <div class="cds--inline-notification__title">{{ form ? 'Not saved' : 'Not found' }}</div>
        <div class="cds--inline-notification__subtitle">{{ error }}</div>
        <div v-if="conflict" class="button-row">
          <a :href="router.resolve({ name: 'variety', params: { slug: loaded.slug } }).href" target="_blank" rel="noopener" class="cds--btn cds--btn--ghost cds--btn--sm">See their version</a>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="loadLatest">Load the latest version</button>
          <button type="button" class="cds--btn cds--btn--danger--ghost cds--btn--sm" @click="save({ overwrite: true })">Save mine anyway</button>
        </div>
      </div></div>
    </div>
    <template v-if="form">
      <header class="head">
        <div>
          <p class="crumb"><RouterLink :to="{ name: 'about' }">About</RouterLink><template v-if="loaded"> / <RouterLink :to="{ name: 'variety', params: { slug: loaded.slug } }">{{ loaded.name }}</RouterLink></template></p>
          <h1 class="cds--type-heading-04">{{ isNew ? 'New variety' : 'Edit variety' }}</h1>
        </div>
        <div class="button-row">
          <span v-if="dirty" class="unsaved">Unsaved changes</span>
          <button v-if="!isNew" type="button" class="cds--btn cds--btn--danger--ghost cds--btn--md" @click="remove">Delete</button>
          <button type="button" class="cds--btn cds--btn--secondary cds--btn--md" @click="cancel">Cancel</button>
          <button type="button" class="cds--btn cds--btn--primary cds--btn--md" :disabled="saving" title="Save (Ctrl+S)" @click="save()">{{ saving ? 'Saving…' : 'Save' }}</button>
        </div>
      </header>

      <div class="fields">
        <div>
          <label class="cds--label" for="v-name">Name</label>
          <input id="v-name" v-model="form.name" class="cds--text-input" maxlength="80" autocomplete="off" spellcheck="false" />
        </div>
        <div>
          <label class="cds--label" for="v-slug">Address</label>
          <input id="v-slug" v-model="form.slug" class="cds--text-input mono" :placeholder="slugify(form.name)" autocomplete="off" spellcheck="false" aria-describedby="v-slug-help" />
          <div id="v-slug-help" class="cds--form__helper-text">/variety/{{ address || '…' }}<template v-if="loaded && address !== loaded.slug"> (links to the old address will stop working)</template></div>
        </div>
      </div>

      <div class="panes" :class="{ both: preview }">
        <MarkdownEditor
          v-model="form.body" class="pane-text" :pictures="pictures" :title="form.name.trim()" label="About the variety"
          placeholder="Write in Markdown. Type [[ to link a word of the dictionary." @picture="(p) => (pictures[p.id] = p)"
        >
          <template #tools>
            <button type="button" class="tool preview-toggle" :aria-pressed="preview" @click="preview = !preview">{{ preview ? 'Hide preview' : 'Preview' }}</button>
          </template>
        </MarkdownEditor>
        <section v-if="preview" class="pane-preview" aria-label="Preview">
          <ArticleBody v-if="previewed.trim()" :article="rendered" new-tab />
          <p v-else class="cds--form__helper-text">The page appears here as you write.</p>
        </section>
      </div>
    </template>
    <cds-skeleton-text v-else-if="!error" paragraph lines="8"></cds-skeleton-text>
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
  background: var(--cds-background);
}
/* Save stays in reach in a long text, with the editor's toolbar below it */
@media (min-width: 42rem) {
  .editor {
    --md-tools-top: calc(var(--garina-header-height) + 6rem);
  }
  .head {
    position: sticky;
    top: var(--garina-header-height);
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
  color: var(--cds-text-secondary);
}
.form-error {
  max-width: none;
  margin-bottom: 1.5rem;
}
.fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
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
  border: 1px solid var(--cds-border-subtle-01);
}
.preview-toggle {
  margin-left: auto;
  color: var(--cds-link-primary) !important;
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
    top: var(--md-tools-top, var(--garina-header-height));
    z-index: 6;
  }
}
@media (max-width: 40rem) {
  .fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
