<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, loadMeta, tagById, toast } from '../lib/store.js'
import { askConfirm, leaveGuard } from '../lib/confirm.js'
import { SECTIONS, articleRoute } from '../lib/sections.js'
import { setTitle } from '../lib/title.js'
import { slugify } from '../lib/slug.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'
import MarkdownEditor from '../components/MarkdownEditor.vue'

const route = useRoute()
const router = useRouter()
const section = SECTIONS[route.meta.section] // (another section gets another instance: see App.vue)
const isNew = computed(() => route.name === `${section.key}-new`)
const form = ref(null) // { title, slug, translation, wikipedia, body, tags } (translation and wikipedia: see SECTIONS)
const loaded = ref(null) // the article as it was opened
const original = ref('')
const error = ref('')
const failed = ref(null) // why there is nothing to edit
const conflict = ref(false)
const saving = ref(false)
const pictures = reactive({}) // library pictures by id; null: not there

const payload = () => ({
  title: form.value.title.trim(), slug: form.value.slug.trim(), translation: form.value.translation.trim(),
  wikipedia: form.value.wikipedia.trim(), body: form.value.body.trim(), tags: form.value.tags,
})
const dirty = computed(() => form.value && JSON.stringify(payload()) !== original.value)

async function load() {
  error.value = ''
  failed.value = null
  conflict.value = false
  form.value = null
  if (isNew.value) {
    loaded.value = null
    form.value = { title: '', slug: '', translation: '', wikipedia: '', body: '', tags: [] }
    original.value = JSON.stringify(payload())
    form.value.title = String(route.query.title || '')
    setTitle('New article', section.name)
    return
  }
  try {
    const a = await api.get(`/${section.key}/articles/${encodeURIComponent(route.params.slug)}`)
    loaded.value = a
    for (const p of a.pictures) pictures[p.id] = p
    form.value = { title: a.title, slug: a.slug, translation: a.translation, wikipedia: a.wikipedia, body: a.body, tags: [...a.tags] }
    original.value = JSON.stringify(payload())
    setTitle(`Edit ${a.title}`, section.name)
  } catch (e) {
    failed.value = e
  }
}
watch(() => `${String(route.name)}/${route.params.slug || ''}`, (key) => { if (key.startsWith(`${section.key}-new/`) || key.startsWith(`${section.key}-edit/`)) load() }, { immediate: true })

function mayLeave() {
  if (!dirty.value || saving.value) return true
  return askConfirm({
    label: 'Unsaved changes', title: 'Leave without saving?', body: 'Your changes to this article will be lost.',
    confirmText: 'Leave', cancelText: 'Keep editing', danger: true,
  })
}
const guard = leaveGuard(mayLeave)
onBeforeRouteLeave(guard)
onBeforeRouteUpdate(guard)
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

const address = computed(() => slugify(form.value?.slug) || slugify(form.value?.title))

// --- categories: the dictionary's topics
const topics = computed(() => [...store.meta.tags].sort((a, b) => a.name.localeCompare(b.name))
  .filter((t) => !form.value.tags.includes(t.id)).map((t) => ({ value: t.id, label: `${t.emoji} ${t.name}`.trim() })))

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
const rendered = computed(() => renderArticle(previewed.value, { pictures, showMissing: true, title: form.value?.title.trim() }))
// pictures written in by hand (or pasted with the text of another article)
watch(previewed, (body) => {
  for (const [, id] of body.matchAll(/\]\(\s*picture:(\d{1,9})\b/g)) {
    if (id in pictures) continue
    pictures[id] = null
    api.get(`/pictures/${id}`).then((p) => { pictures[id] = p }).catch((e) => { if (e.status !== 404) delete pictures[id] })
  }
})

async function save({ overwrite = false } = {}) {
  if (saving.value || !form.value) return
  error.value = !form.value.title.trim() ? 'The article needs a title.'
    : !address.value ? 'Give the article an address: its title has no letters from a to z to make one from.' : ''
  conflict.value = false
  if (error.value) return
  saving.value = true
  try {
    const data = { ...payload(), base_updated_at: overwrite ? null : loaded.value?.updated_at || null }
    const saved = isNew.value ? await api.post(`/${section.key}/articles`, data) : await api.put(`/${section.key}/articles/${loaded.value.slug}`, data)
    original.value = JSON.stringify(payload())
    loadMeta() // how many articles each category has
    toast(isNew.value ? `Added ${saved.title}` : `Saved ${saved.title}`)
    await router.push(articleRoute(saved))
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
  const n = loaded.value.entries.length
  const ok = await askConfirm({
    label: 'Delete article', title: `Delete “${loaded.value.title}”?`,
    body: n ? `${n} dictionary ${n === 1 ? 'entry links' : 'entries link'} to it under “See also”; ${n === 1 ? 'that link goes' : 'those links go'} too.` : `It will be gone from ${section.inText}.`,
    confirmText: 'Delete', danger: true,
  })
  if (!ok) return
  try {
    await api.delete(`/${section.key}/articles/${loaded.value.slug}`)
    original.value = JSON.stringify(payload())
    loadMeta()
    toast(`Deleted ${loaded.value.title}`)
    router.push({ name: section.key })
  } catch (e) {
    error.value = e.message
  }
}
function cancel() {
  router.push(isNew.value ? { name: section.key } : articleRoute(loaded.value))
}
</script>

<template>
  <div class="editor" :class="{ wide: preview }">
    <div v-if="error" class="notice tone-error form-error" role="alert"><strong>Not saved</strong>{{ error }}</div>
        <div v-if="conflict" class="button-row">
          <a :href="router.resolve(articleRoute(loaded)).href" target="_blank" rel="noopener" class="btn btn-sm">See their version</a>
          <button type="button" class="btn btn-sm" @click="loadLatest">Load the latest version</button>
          <button type="button" class="btn btn-danger btn-sm" @click="save({ overwrite: true })">Save mine anyway</button>
        </div>
    <template v-if="form">
      <header class="head">
        <div>
          <p class="crumb"><RouterLink :to="{ name: section.key }">{{ section.name }}</RouterLink><template v-if="loaded"> / <RouterLink :to="articleRoute(loaded)">{{ loaded.title }}</RouterLink></template></p>
          <h1 class="title-1">{{ isNew ? 'New article' : 'Edit article' }}</h1>
        </div>
        <div class="button-row">
          <span v-if="dirty" class="unsaved">Unsaved changes</span>
          <button v-if="!isNew" type="button" class="btn btn-danger" @click="remove">Delete</button>
          <button type="button" class="btn btn-secondary" @click="cancel">Cancel</button>
          <button type="button" class="btn btn-primary" :disabled="saving" title="Save (Ctrl+S)" @click="save()">{{ saving ? 'Saving…' : 'Save' }}</button>
        </div>
      </header>

      <div class="fields">
        <div class="title-field">
          <label class="label" for="w-title">Title</label>
          <input id="w-title" v-model="form.title" class="input title-input" maxlength="200" autocomplete="off" spellcheck="false" />
        </div>
        <div v-if="section.translated">
          <label class="label" for="w-translation">Translation</label>
          <input id="w-translation" v-model="form.translation" class="input" maxlength="200" autocomplete="off" aria-describedby="w-translation-help" />
          <div id="w-translation-help" class="help">The title in English, shown below it.</div>
        </div>
        <div v-if="section.translated">
          <label class="label" for="w-wikipedia">Wikipedia</label>
          <input id="w-wikipedia" v-model="form.wikipedia" class="input" maxlength="2000" autocomplete="off" spellcheck="false" aria-describedby="w-wikipedia-help" />
          <div id="w-wikipedia-help" class="help">Title of the page on the English Wikipedia, or a link to it.</div>
        </div>
        <div>
          <label class="label" for="w-slug">Address</label>
          <input id="w-slug" v-model="form.slug" class="input mono" :placeholder="slugify(form.title)" autocomplete="off" spellcheck="false" aria-describedby="w-slug-help" />
          <div id="w-slug-help" class="help">/{{ section.key }}/{{ address || '…' }}<template v-if="loaded && address !== loaded.slug"> (the old address will lead here)</template></div>
        </div>
        <div>
          <label class="label" for="w-tags">Categories</label>
          <AppCombobox id="w-tags" :options="topics" clear-on-pick placeholder="Add a category…" @pick="(o) => form.tags.push(o.value)" />
          <div class="tags">
            <button v-for="id in form.tags" :key="id" type="button" class="chip" :title="`Remove ${tagById(id)?.name}`" @click="form.tags = form.tags.filter((x) => x !== id)">
              <span>{{ tagById(id)?.emoji }} {{ tagById(id)?.name }}</span><AppIcon name="Close" />
            </button>
            <span v-if="!form.tags.length" class="help">The same topics as in the dictionary.</span>
          </div>
        </div>
      </div>

      <div class="panes" :class="{ both: preview }">
        <MarkdownEditor
          v-model="form.body" class="pane-text" :pictures="pictures" :title="form.title.trim()" label="Text of the article"
          placeholder="Write in Markdown. Type [[ to link a word of the dictionary." @picture="(p) => (pictures[p.id] = p)"
        >
          <template #tools>
            <button type="button" class="tool preview-toggle" :aria-pressed="preview" @click="preview = !preview">{{ preview ? 'Hide preview' : 'Preview' }}</button>
          </template>
        </MarkdownEditor>
        <section v-if="preview" class="pane-preview" aria-label="Preview">
          <ArticleBody v-if="previewed.trim()" :article="rendered" new-tab />
          <p v-else class="help">The article appears here as you write.</p>
        </section>
      </div>
    </template>
    <LoadError v-else-if="failed" :error="failed" @retry="load" />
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
/* Save stays in reach in a long article, with the editor's toolbar below it */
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
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 1rem;
  margin-bottom: 1.5rem;
}
.title-field {
  grid-column: 1 / -1;
}
.title-input {
  height: 3rem;
  font-size: 1.5rem;
}
.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  margin-top: 0.25rem;
}
.tags button {
  cursor: pointer;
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
  .fields {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
