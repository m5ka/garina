<script setup>
// Roots of inherited words (PIE *h₂wes-): a list to look through; adding, editing, merging and filing
// many words under a root at once each have a dialog. Finding roots on Wiktionary is rarely needed,
// so it is in the page's “⋯” menu.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import { askConfirm } from '../lib/confirm.js'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import { oderian } from '../lib/settings.js'
import ActionMenu from '../components/ActionMenu.vue'
import AppIcon from '../components/AppIcon.vue'
import AppModal from '../components/AppModal.vue'
import GlossText from '../components/GlossText.vue'

const roots = computed(() => store.meta.roots || [])
const words = (n) => `${n} ${n === 1 ? 'word' : 'words'}`
const named = (r) => (r.meaning ? `${r.form} ‘${r.meaning}’` : r.form)

// --- the list
const filter = ref('')
const sort = ref('words')
const SORTS = [{ value: 'words', label: 'Most words' }, { value: 'form', label: 'Alphabetical' }]
const fold = (s) => {
  // as on the server: stress accents on vowels don't count; an acute on a consonant (ḱ ǵ) does
  const out = []
  let base = ''
  for (const c of s.trim().replace(/^\*+/, '').normalize('NFD')) {
    if (/\p{M}/u.test(c)) {
      if ((c === '\u0301' || c === '\u0300') && (/[aeiouy]/i.test(base) || out[out.length - 1] === '\u0325')) continue
    } else base = c
    out.push(c)
  }
  return out.join('').normalize('NFC').toLowerCase()
}
const byForm = (a, b) => fold(a.form).localeCompare(fold(b.form))
const shown = computed(() => {
  const needle = fold(filter.value)
  return roots.value
    .filter((r) => !needle || fold(r.form).includes(needle) || r.meaning.toLowerCase().includes(needle))
    .sort((a, b) => (sort.value === 'words' && b.count - a.count) || byForm(a, b))
})
const rootOptions = computed(() => [...roots.value].sort(byForm).map((r) => ({ value: r.id, label: named(r) })))

const pageActions = [
  { label: 'File many words…', icon: 'ListBulleted', run: () => openWords() },
  { label: 'Find roots on Wiktionary…', icon: 'Search', run: () => openLookup() },
]
const actionsFor = (r) => [
  { label: 'Edit…', icon: 'Edit', run: () => openEdit(r) },
  { label: 'File words under it…', icon: 'ListBulleted', run: () => openWords(r) },
  { label: 'Merge into another root…', icon: 'Merge', disabled: roots.value.length < 2, run: () => openMerge(r) },
  { label: 'Delete…', icon: 'TrashCan', danger: true, run: () => remove(r) },
]

// --- the dialogs: one at a time
const dialog = ref(null) // edit | merge | words | lookup
const current = ref(null) // the root it is about; null: a new one
const added = ref(null) // the id of the root just added, pointed out until the next dialog
const busy = ref(false)
const error = ref('')
function openDialog(name, root = null) {
  current.value = root
  error.value = ''
  added.value = null
  dialog.value = name
}
const closeDialog = () => { dialog.value = null }
// saves what a dialog asks for and closes it; what went wrong is shown in it
async function submit(fn, done) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await fn()
    closeDialog()
    toast(done)
    await loadMeta()
  } catch (e) {
    if (dialog.value) error.value = e.message
    else toast('Could not refresh the list', { kind: 'error', subtitle: e.message })
  } finally {
    busy.value = false
  }
}

// --- adding and editing
const draft = reactive({ form: '', meaning: '' })
function openEdit(r) {
  Object.assign(draft, { form: r.form, meaning: r.meaning })
  openDialog('edit', r)
}
function openAdd(form = '') {
  Object.assign(draft, { form, meaning: '' })
  openDialog('edit')
}
async function save() {
  if (!draft.form.trim()) return
  if (current.value) return submit(() => api.put(`/roots/${current.value.id}`, { ...draft }), 'Root saved')
  let id = null
  await submit(async () => { id = (await api.post('/roots', { ...draft })).id }, 'Root added')
  if (!id) return
  filter.value = ''
  added.value = id
  await nextTick()
  document.getElementById(`root-${id}`)?.scrollIntoView({ block: 'center' })
}

// --- merging and deleting
const mergeInto = ref(null)
const mergeTarget = computed(() => roots.value.find((r) => r.id === mergeInto.value))
function openMerge(r) {
  mergeInto.value = null
  openDialog('merge', r)
}
const merge = () => submit(() => api.post(`/roots/${current.value.id}/merge`, { into: mergeInto.value }), `Merged into ${mergeTarget.value.form}`)
async function remove(r) {
  const ok = await askConfirm({
    label: 'Delete root',
    title: `Delete the root ${r.form}?`,
    body: r.count ? `Its ${words(r.count)} ${r.count === 1 ? 'loses' : 'lose'} this root, but ${r.count === 1 ? 'stays' : 'stay'} in the dictionary.` : 'No words are filed under it.',
    confirmText: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await api.delete(`/roots/${r.id}`)
    toast('Root deleted')
    await loadMeta()
  } catch (e) {
    toast('Not deleted', { kind: 'error', subtitle: e.message })
  }
}

// --- many words under one root: a pasted list, then what it matches
const bulkRoot = ref(null)
const bulkText = ref('')
const preview = ref(null)
const unticked = ref(new Set())
const wordCount = computed(() => new Set(bulkText.value.split(/[\n,;\t]/).map((w) => w.trim()).filter((w) => w && !w.startsWith('#'))).size)
const toAdd = computed(() => (preview.value ? preview.value.entries.filter((e) => !e.already && !unticked.value.has(e.id)).length : 0))
watch([bulkRoot, bulkText], () => { preview.value = null })
function openWords(r = null) {
  bulkRoot.value = r?.id ?? null
  bulkText.value = ''
  preview.value = null
  openDialog('words', r)
}
function toggle(id, on) {
  const next = new Set(unticked.value)
  if (on) next.delete(id)
  else next.add(id)
  unticked.value = next
}
const sendWords = (apply) => api.post(`/roots/${bulkRoot.value}/words`, { text: bulkText.value, apply, skip: apply ? [...unticked.value] : [] })
async function checkWords() {
  busy.value = true
  error.value = ''
  try {
    const result = await sendWords(false)
    unticked.value = new Set()
    preview.value = result
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function fileWords() {
  await submit(() => sendWords(true), `${words(toAdd.value)} filed under ${preview.value.root}`)
  loadFill()
}

// --- finding roots on Wiktionary (runs on the server, in the background)
const fill = ref(null)
const running = computed(() => fill.value?.state === 'running')
let poll
let watching = false // a lookup was seen running: tell when it ends
let left = false
async function loadFill() {
  clearTimeout(poll)
  try {
    fill.value = await api.get('/root-lookup')
  } catch { /* not important */ }
  clearTimeout(poll)
  if (left) return
  if (running.value) {
    watching = true
    poll = setTimeout(loadFill, 3000)
  } else if (watching) {
    watching = false
    if (fill.value.state === 'failed') toast('The Wiktionary lookup stopped', { kind: 'error', subtitle: fill.value.error })
    else toast('Wiktionary lookup finished', { subtitle: `${words(fill.value.with_root || 0)} got a root.` })
    loadMeta().catch(() => {}) // (what it found shows on the next visit)
  }
}
function openLookup() {
  openDialog('lookup')
  loadFill()
}
async function startFill() {
  busy.value = true
  error.value = ''
  try {
    fill.value = { ...fill.value, ...(await api.post('/root-lookup')) }
    watching = true
    closeDialog()
    loadFill()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
onMounted(loadFill)
onBeforeUnmount(() => {
  left = true
  clearTimeout(poll)
})
</script>

<template>
  <div class="page">
    <header class="head">
      <h1 class="title-1">Roots</h1>
      <div class="head-actions">
        <button type="button" class="btn btn-primary" @click="openAdd()"><AppIcon name="Add" />Add root</button>
        <ActionMenu label="More actions" :items="pageActions" />
      </div>
    </header>
    <p class="lead">
      The Proto-Indo-European roots that Oderian words go back to. Choose a root to see its words.
    </p>

    <p v-if="running" class="running" role="status"><span class="spinner"></span> Looking up roots on Wiktionary: {{ words(fill.found || 0) }} filed so far. You can leave this page.</p>

    <div class="tools">
      <input v-model="filter" type="search" class="input search" placeholder="Search by root or meaning" aria-label="Search roots" autocomplete="off" spellcheck="false" />
      <span class="total" role="status">{{ filter.trim() ? `${shown.length} of ${roots.length}` : roots.length }} {{ roots.length === 1 ? 'root' : 'roots' }}</span>
      <AppDropdown v-model="sort" class="sort" size="sm" aria-label="Sort roots by" :options="SORTS" />
    </div>

    <ul v-if="shown.length" class="roots">
      <li v-for="r in shown" :id="`root-${r.id}`" :key="r.id" :class="{ added: added === r.id }">
        <div class="name">
          <component :is="r.count ? RouterLink : 'span'" class="root-form" v-bind="r.count ? { to: { name: 'lexicon', query: { root: r.id } }, title: `Words from ${r.form}` } : {}">{{ r.form }}</component>
          <span v-if="r.meaning" class="meaning">‘{{ r.meaning }}’</span>
          <button v-else type="button" class="add-chip" :aria-label="`Add a meaning to ${r.form}`" @click="openEdit(r)">+ Meaning</button>
        </div>
        <span class="count" :class="{ zero: !r.count }">{{ r.count ? words(r.count) : 'no words' }}</span>
        <a v-if="r.url" :href="r.url" target="_blank" rel="noopener noreferrer" class="btn btn-sm btn-icon wiki" :title="`${r.form} on Wiktionary`"><AppIcon name="Launch" :size="14" /><span class="visually-hidden">{{ r.form }} on Wiktionary (opens in a new tab)</span></a>
        <ActionMenu class="menu" :label="`Actions for ${named(r)}`" :items="actionsFor(r)" />
      </li>
    </ul>
    <div v-else class="none">
      <p>{{ filter.trim() ? `No root matches “${filter.trim()}”.` : 'No roots yet.' }}</p>
      <button v-if="filter.trim()" type="button" class="btn btn-secondary btn-sm" @click="openAdd(filter.trim())"><AppIcon name="Add" />Add it as a new root</button>
    </div>

    <p v-if="fill?.without_root && !running" class="unfiled">
      <RouterLink :to="{ name: 'lexicon', query: { no_root: '1' } }">{{ words(fill.without_root) }}</RouterLink> inherited from Proto-Indo-European {{ fill.without_root === 1 ? 'has' : 'have' }} no root yet.
    </p>

    <AppModal :open="dialog === 'edit'" :title="current ? `Edit ${current.form}` : 'Add a root'" sticky @close="closeDialog">
      <form id="root-form" class="fields" @submit.prevent="save">
        <div>
          <label class="label" for="root-form-form">Root</label>
          <input id="root-form-form" v-model="draft.form" class="input" placeholder="*h₂wes-" autocomplete="off" spellcheck="false" />
        </div>
        <div>
          <label class="label" for="root-form-meaning">Meaning</label>
          <input id="root-form-meaning" v-model="draft.meaning" class="input" placeholder="to dwell" autocomplete="off" />
          <p class="help">Tells apart roots with the same form.</p>
        </div>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </form>
      <template #footer="{ close }">
        <button type="button" class="btn" @click="close">Cancel</button>
        <button type="submit" form="root-form" class="btn btn-primary" :disabled="!draft.form.trim() || busy">{{ current ? 'Save' : 'Add root' }}</button>
      </template>
    </AppModal>

    <AppModal :open="dialog === 'merge'" :title="`Merge ${current?.form} into another root`" @close="closeDialog">
      <div class="fields">
        <p>For two spellings of one root.</p>
        <AppDropdown v-model="mergeInto" label="Merge into" :options="rootOptions.filter((o) => o.value !== current?.id)" placeholder="Choose a root" searchable />
        <p v-if="current && mergeTarget" aria-live="polite">
          <template v-if="current.count">{{ words(current.count) }} will move to {{ named(mergeTarget) }}, and </template>{{ named(current) }} will be removed. This can’t be undone.
        </p>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <template #footer="{ close }">
        <button type="button" class="btn" @click="close">Cancel</button>
        <button type="button" class="btn btn-primary" :disabled="!mergeTarget || busy" @click="merge">Merge</button>
      </template>
    </AppModal>

    <AppModal :open="dialog === 'words'" size="sm" :title="current ? `File words under ${current.form}` : 'File many words under a root'" sticky @close="closeDialog">
      <div v-if="!preview" class="fields">
        <AppDropdown v-if="!current" v-model="bulkRoot" label="Root" :options="rootOptions" placeholder="Choose a root" searchable />
        <div>
          <label class="label" for="root-words">Words, one per line</label>
          <textarea id="root-words" v-model="bulkText" class="input" rows="8" spellcheck="false"></textarea>
          <p class="help">Next you see which words match, before anything is saved.</p>
        </div>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <div v-else class="fields">
        <p v-if="!preview.entries.length">None of these words are in the dictionary.</p>
        <ul v-else class="matches">
          <li v-for="e in preview.entries" :key="e.id">
            <label>
              <input type="checkbox" :checked="e.already || !unticked.has(e.id)" :disabled="e.already" @change="toggle(e.id, $event.target.checked)" />
              <span>
                <strong>{{ oderian(e.headword) }}</strong> <span class="soft"><GlossText :text="e.gloss" /></span>
                <span v-if="e.homonym" class="chip" title="Several entries are spelled like this: tick the right ones">homonym</span>
                <span v-if="e.already" class="soft">(already filed)</span>
              </span>
            </label>
          </li>
        </ul>
        <p v-if="preview.missing.length" class="soft">Not found: {{ preview.missing.join(', ') }}</p>
        <p v-if="preview.ambiguous.length" class="soft">Several words match without accents, so write the accents: {{ preview.ambiguous.join(', ') }}</p>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <template #footer="{ close }">
        <template v-if="!preview">
          <button type="button" class="btn" @click="close">Cancel</button>
          <button type="button" class="btn btn-primary" :disabled="!bulkRoot || !wordCount || busy" @click="checkWords">Check {{ wordCount ? words(wordCount) : 'words' }}</button>
        </template>
        <template v-else>
          <button type="button" class="btn" @click="preview = null">Back</button>
          <button type="button" class="btn btn-primary" :disabled="!toAdd || busy" @click="fileWords">File {{ words(toAdd) }}</button>
        </template>
      </template>
    </AppModal>

    <AppModal :open="dialog === 'lookup'" title="Find roots on Wiktionary" @close="closeDialog">
      <div class="fields">
        <p v-if="running">A lookup is running: {{ words(fill.found || 0) }} filed so far.</p>
        <template v-else-if="fill">
          <p v-if="fill.without_root">
            Looks up the {{ words(fill.without_root) }} without a root and files each under the root Wiktionary names, adding new roots as needed. This takes a few minutes.
          </p>
          <p v-else>Every inherited word already has a root.</p>
          <p v-if="fill.state === 'done'" class="soft">Last time, {{ fill.with_root }} of {{ words(fill.entries) }} got a root.</p>
          <p v-else-if="fill.state === 'failed'" class="soft">The last lookup stopped early: {{ fill.error }} What it found was kept.</p>
        </template>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <template #footer="{ close }">
        <button type="button" class="btn" @click="close">{{ running ? 'Close' : 'Cancel' }}</button>
        <button v-if="!running" type="button" class="btn btn-primary" :disabled="!fill?.without_root || busy" @click="startFill">Start lookup</button>
      </template>
    </AppModal>
  </div>
</template>

<style scoped>
.page {
  max-width: 48rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.head,
.head-actions,
.tools {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.head {
  flex-wrap: wrap;
  justify-content: space-between;
}
.lead {
  margin: 0.5rem 0 1.5rem;
  color: var(--color-ink-soft);
}
.running {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  margin-bottom: 1rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.running .spinner {
  flex: none;
}
.tools {
  flex-wrap: wrap;
  margin-bottom: 0.75rem;
}
.search {
  flex: 1 1 16rem;
  width: auto;
}
.total {
  margin-left: 0.5rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.sort {
  flex: none;
  width: 9.5rem;
  margin-left: auto;
}
.roots li {
  display: grid;
  grid-template-columns: 1fr auto 2rem 2rem;
  align-items: center;
  gap: 0.25rem;
  min-height: 3rem;
  padding-block: 0.375rem;
  border-top: 1px solid var(--color-line);
}
.roots li.added {
  background: var(--color-selected);
}
.name {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 0.75rem;
  min-width: 0;
  overflow-wrap: anywhere;
}
.root-form {
  min-width: 8rem;
  font-size: 1.0625rem;
  font-style: italic;
  font-weight: 600;
}
.count {
  padding-right: 0.5rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
  white-space: nowrap;
}
.count.zero {
  color: var(--color-ink-faint);
}
.wiki {
  --btn-text: var(--color-ink-soft);
}
.menu {
  grid-column: 4;
}
.none {
  display: grid;
  justify-items: center;
  gap: 0.75rem;
  padding: 2.5rem 1rem;
  border-top: 1px solid var(--color-line);
  color: var(--color-ink-soft);
}
.unfiled {
  margin-top: 1.5rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.fields {
  display: grid;
  gap: 1rem;
}
.soft {
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.matches {
  max-height: 20rem;
  overflow: auto;
}
.matches label {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.25rem 0;
  cursor: pointer;
}
.matches .soft + :is(.chip, .soft),
.matches .chip + .soft {
  margin-left: 0.375rem;
}
</style>
