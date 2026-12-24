<script setup>
// Roots of inherited words (PIE *h₂wes-): list, edit, merge; find roots on Wiktionary; file
// many words under a root at once.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { askConfirm } from '../lib/confirm.js'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import { oderian } from '../lib/settings.js'
import CdsIcon from '../components/CdsIcon.vue'

const filter = ref('')
const editing = ref(null)
const draft = reactive({ form: '', meaning: '' })
const newRoot = reactive({ form: '', meaning: '' })
const mergeTarget = reactive({})

const roots = computed(() => store.meta.roots || [])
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
const shown = computed(() => {
  const needle = fold(filter.value.trim())
  return roots.value
    .filter((r) => !needle || fold(r.form).includes(needle) || r.meaning.toLowerCase().includes(needle))
    .sort((a, b) => b.count - a.count || fold(a.form).localeCompare(fold(b.form)))
})
const words = (n) => `${n} ${n === 1 ? 'word' : 'words'}`

async function run(fn, done) {
  try {
    await fn()
    await loadMeta()
    if (done) toast(done)
    return true
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
    return false
  }
}
const create = () => run(async () => {
  await api.post('/roots', { ...newRoot })
  newRoot.form = newRoot.meaning = ''
}, 'Root added')
function startEdit(r) {
  editing.value = r.id
  draft.form = r.form
  draft.meaning = r.meaning
}
const save = (r) => run(async () => {
  await api.put(`/roots/${r.id}`, { ...draft })
  editing.value = null
}, 'Root saved')
async function merge(r) {
  const into = roots.value.find((t) => t.id === Number(mergeTarget[r.id]))
  if (!into) return
  const ok = await askConfirm({
    label: 'Merge roots',
    title: `Merge ${r.form} into ${into.form}?`,
    body: `Its ${words(r.count)} move to ${into.form}, and ${r.form} is removed. Useful for two spellings of one root.`,
    confirmText: 'Merge',
  })
  if (ok) run(() => api.post(`/roots/${r.id}/merge`, { into: into.id }), `Merged into ${into.form}`)
}
async function remove(r) {
  const ok = await askConfirm({
    label: 'Delete root',
    title: `Delete the root ${r.form}?`,
    body: r.count ? `Its ${words(r.count)} lose this root (the words themselves stay).` : 'No words are filed under it.',
    confirmText: 'Delete',
    danger: true,
  })
  if (ok) run(() => api.delete(`/roots/${r.id}`), 'Root deleted')
}

// --- finding roots on Wiktionary (runs on the server, in the background)
const fill = ref(null)
let poll
async function loadFill() {
  try {
    fill.value = await api.get('/root-lookup')
  } catch { /* not important */ }
  clearTimeout(poll)
  if (fill.value?.state === 'running') poll = setTimeout(loadFill, 3000)
  else if (fill.value?.state === 'done' && fillStarted.value) {
    fillStarted.value = false
    await loadMeta()
  }
}
const fillStarted = ref(false)
async function startFill() {
  try {
    fill.value = await api.post('/root-lookup')
    fillStarted.value = true
    loadFill()
  } catch (e) {
    toast('Could not start', { kind: 'error', subtitle: e.message })
  }
}
onMounted(loadFill)
onBeforeUnmount(() => clearTimeout(poll))

// --- many words under one root
const bulkRoot = ref(null)
const bulkText = ref('')
const preview = ref(null)
const unticked = ref(new Set())
const busy = ref(false)
const rootOptions = computed(() => [...roots.value].sort((a, b) => fold(a.form).localeCompare(fold(b.form)))
  .map((r) => ({ value: r.id, label: r.meaning ? `${r.form} ‘${r.meaning}’` : r.form })))
const wordCount = computed(() => new Set(bulkText.value.split(/[\n,;\t]/).map((w) => w.trim()).filter((w) => w && !w.startsWith('#'))).size)
const toAdd = computed(() => (preview.value ? preview.value.entries.filter((e) => !e.already && !unticked.value.has(e.id)).length : 0))
watch([bulkRoot, bulkText], () => { preview.value = null })
function toggle(id, on) {
  const next = new Set(unticked.value)
  if (on) next.delete(id)
  else next.add(id)
  unticked.value = next
}
async function bulk(apply) {
  busy.value = true
  try {
    const result = await api.post(`/roots/${bulkRoot.value}/words`, { text: bulkText.value, apply, skip: [...unticked.value] })
    if (apply) {
      toast(`${words(result.to_add)} filed under ${result.root}`)
      preview.value = null
      bulkText.value = ''
      await loadMeta()
    } else {
      unticked.value = new Set()
      preview.value = result
    }
  } catch (e) {
    toast(apply ? 'Not saved' : 'Could not check the list', { kind: 'error', subtitle: e.message })
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div class="page">
    <h1 class="cds--type-heading-04">Roots</h1>
    <p class="lead">
      Roots of words inherited from Proto-Indo-European (<em>*h₂wes-</em> ‘to dwell’). A word is filed under its roots in the editor;
      the word list can then show every Oderian word from a root.
    </p>

    <section v-if="fill" class="fill">
      <p>
        <template v-if="fill.state === 'running'">
          Looking up roots on Wiktionary… <strong>{{ words(fill.found || 0) }}</strong> filed so far. This takes a few minutes; you can leave the page.
        </template>
        <template v-else>
          <RouterLink v-if="fill.without_root" :to="{ name: 'lexicon', query: { no_root: '1' } }"><strong>{{ words(fill.without_root) }}</strong></RouterLink>
          <strong v-else>No words</strong>
          inherited from PIE {{ fill.without_root === 1 ? 'has' : 'have' }} no root yet.
          <span v-if="fill.state === 'done'" class="muted">Last lookup: {{ words(fill.with_root) }} of {{ fill.entries }} got a root{{ fill.new_roots ? `, ${fill.new_roots} new roots` : '' }}.</span>
          <span v-else-if="fill.state === 'failed'" class="error">The last lookup stopped: {{ fill.error }}. What it found is kept; try again later.</span>
        </template>
      </p>
      <button v-if="fill.state !== 'running'" class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!fill.without_root" @click="startFill">Find roots on Wiktionary</button>
      <p class="hint">Reads the Wiktionary page of each word’s PIE form, which usually names its root. Words Wiktionary has no page for are left for you.</p>
    </section>

    <section>
      <input v-model="filter" class="cds--text-input filter" placeholder="Filter roots…" aria-label="Filter roots" />
      <table class="sheet">
        <thead><tr><th>root</th><th class="num">words</th><th>merge into</th><th></th></tr></thead>
        <tbody>
          <tr v-for="r in shown" :key="r.id">
            <td>
              <div v-if="editing === r.id" class="edit-form" @keydown.esc="editing = null">
                <label class="cds--label" :for="`rf-${r.id}`">Root</label>
                <input :id="`rf-${r.id}`" v-model="draft.form" class="cds--text-input" @keydown.enter="save(r)" />
                <label class="cds--label" :for="`rm-${r.id}`">Meaning</label>
                <input :id="`rm-${r.id}`" v-model="draft.meaning" class="cds--text-input" placeholder="e.g. to dwell" @keydown.enter="save(r)" />
                <span class="edit-buttons">
                  <button class="cds--btn cds--btn--primary cds--btn--sm" :disabled="!draft.form.trim()" @click="save(r)">Save</button>
                  <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="editing = null">Cancel</button>
                </span>
              </div>
              <template v-else>
                <em class="root-form">{{ r.form }}</em>
                <span v-if="r.meaning" class="meaning">‘{{ r.meaning }}’</span>
                <a v-if="r.url" :href="r.url" target="_blank" rel="noopener noreferrer" class="wiki" :title="`${r.form} on Wiktionary`"><CdsIcon name="Launch" /><span class="visually-hidden">on Wiktionary (opens in a new tab)</span></a>
              </template>
            </td>
            <td class="num mono">
              <RouterLink v-if="r.count" :to="{ name: 'lexicon', query: { root: r.id } }" :title="`Words from ${r.form}`">{{ r.count }}</RouterLink>
              <span v-else class="zero">0</span>
            </td>
            <td>
              <div class="merge">
                <AppDropdown v-model="mergeTarget[r.id]" class="merge-target" size="sm" searchable :aria-label="`Merge ${r.form} into`" placeholder="choose a root…"
                  :options="rootOptions.filter((o) => o.value !== r.id)" />
                <button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!mergeTarget[r.id]" @click="merge(r)">Merge</button>
              </div>
            </td>
            <td class="actions">
              <button class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="`Edit ${r.form}`" @click="startEdit(r)"><CdsIcon name="Edit" /></button>
              <button class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="`Delete ${r.form}`" @click="remove(r)"><CdsIcon name="TrashCan" /></button>
            </td>
          </tr>
          <tr v-if="!shown.length"><td colspan="4" class="none">No roots{{ filter ? ' match' : ' yet' }}.</td></tr>
          <tr class="new-row">
            <td colspan="3">
              <span class="new-fields">
                <input v-model="newRoot.form" class="cds--text-input" placeholder="new root, e.g. *h₂wes-" aria-label="New root" @keydown.enter="newRoot.form.trim() && create()" />
                <input v-model="newRoot.meaning" class="cds--text-input" placeholder="meaning" aria-label="Its meaning" @keydown.enter="newRoot.form.trim() && create()" />
              </span>
            </td>
            <td class="actions"><button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!newRoot.form.trim()" @click="create"><CdsIcon name="Add" />&nbsp;Add</button></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section>
      <h2 class="cds--type-heading-03">File many words under a root</h2>
      <p class="hint">Paste headwords, one per line. You see what matches before anything changes.</p>
      <div class="bulk-form">
        <AppDropdown v-model="bulkRoot" label="Root" :options="rootOptions" placeholder="Choose a root" searchable />
        <label class="cds--label" for="root-words">Words <span v-if="wordCount" class="muted">({{ wordCount }})</span></label>
        <textarea id="root-words" v-model="bulkText" class="cds--text-area bulk-text" rows="6" spellcheck="false"></textarea>
        <div><button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!bulkRoot || !wordCount || busy" @click="bulk(false)">Check the list</button></div>
      </div>
      <div v-if="preview" class="bulk-result" aria-live="polite">
        <p><strong>{{ toAdd }}</strong> {{ toAdd === 1 ? 'word' : 'words' }} will be filed under {{ preview.root }}.</p>
        <p v-if="preview.missing.length" class="muted">Not found: {{ preview.missing.join(', ') }}</p>
        <p v-if="preview.ambiguous.length" class="muted">Several words match without accents (write the accents): {{ preview.ambiguous.join(', ') }}</p>
        <ul class="confirm-list">
          <li v-for="e in preview.entries" :key="e.id">
            <label>
              <input type="checkbox" :checked="e.already || !unticked.has(e.id)" :disabled="e.already" @change="toggle(e.id, $event.target.checked)" />
              <span class="headword">{{ oderian(e.headword) }}</span> <span class="muted">{{ e.gloss }}</span>
              <span v-if="e.homonym" class="badge">homonym</span>
              <span v-if="e.already" class="muted">(already)</span>
            </label>
          </li>
        </ul>
        <div class="bulk-actions">
          <button class="cds--btn cds--btn--primary cds--btn--sm" :disabled="!toAdd || busy" @click="bulk(true)">File {{ toAdd }} under {{ preview.root }}</button>
          <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="preview = null">Cancel</button>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.page {
  max-width: 60rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.lead {
  margin: 0.5rem 0 1.5rem;
  color: var(--cds-text-secondary);
}
section {
  margin-bottom: 2.5rem;
}
h2 {
  margin-bottom: 0.5rem;
}
.fill {
  padding: 1rem;
  border-left: 3px solid var(--cds-border-interactive);
  background: var(--cds-layer-01);
  font-size: 0.875rem;
}
.fill p {
  margin-bottom: 0.5rem;
}
.hint,
.muted {
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
}
.fill .hint {
  margin: 0.5rem 0 0;
  font-size: 0.75rem;
}
.error {
  color: var(--cds-text-error);
}
.filter {
  margin-bottom: 0.5rem;
  max-width: 20rem;
}
.sheet {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}
.sheet th,
.sheet td {
  border: 1px solid var(--garina-grid-line);
  padding: 0.25rem 0.5rem;
  text-align: left;
  vertical-align: middle;
}
.sheet th {
  background: var(--garina-gutter);
  font-weight: 600;
}
.num {
  text-align: right !important;
  width: 5rem;
}
.zero {
  color: var(--cds-text-disabled);
}
.actions {
  width: 1%;
  white-space: nowrap;
}
.root-form,
.headword {
  font-family: var(--garina-serif);
  font-weight: 600;
}
.meaning {
  margin-left: 0.4rem;
  color: var(--cds-text-secondary);
}
.wiki {
  display: inline-flex;
  margin-left: 0.35rem;
  vertical-align: middle;
  color: var(--cds-link-primary);
}
.wiki svg {
  width: 0.75rem;
  height: 0.75rem;
}
.merge {
  display: flex;
  gap: 0.25rem;
  align-items: center;
}
.merge-target {
  min-width: 12rem;
}
.edit-form {
  display: grid;
  gap: 0.25rem;
  padding: 0.25rem 0;
}
.edit-buttons {
  display: flex;
  gap: 0.25rem;
  margin-top: 0.25rem;
}
.new-fields {
  display: flex;
  gap: 0.5rem;
}
.none {
  color: var(--cds-text-secondary);
}
.bulk-form {
  display: grid;
  gap: 0.75rem;
  max-width: 32rem;
}
.bulk-form .cds--label {
  margin-bottom: -0.5rem;
}
.bulk-text {
  width: 100%;
}
.bulk-result {
  margin-top: 1.25rem;
  padding: 1rem;
  border-left: 3px solid var(--cds-border-interactive);
  background: var(--cds-layer-01);
  font-size: 0.875rem;
}
.confirm-list {
  margin: 0.5rem 0 0;
  padding: 0;
  list-style: none;
  max-height: 24rem;
  overflow: auto;
}
.confirm-list label {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  padding: 0.2rem 0;
  cursor: pointer;
}
.badge {
  font-size: 0.75rem;
  padding: 0 0.35rem;
  border-radius: 0.5rem;
  background: var(--cds-layer-accent-01);
  color: var(--cds-text-secondary);
}
.bulk-actions {
  display: flex;
  gap: 0.5rem;
  margin-top: 1rem;
}
</style>
