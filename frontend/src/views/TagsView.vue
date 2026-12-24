<script setup>
import { askConfirm } from '../lib/confirm.js'
import { computed, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import { oderian } from '../lib/settings.js'
import CdsIcon from '../components/CdsIcon.vue'

const newName = ref('')
const newEmoji = ref('')
const editing = ref(null)
const labelFilter = ref('')

const tags = computed(() => [...store.meta.tags].sort((a, b) => a.name.localeCompare(b.name)))
const labels = computed(() =>
  store.meta.labels.filter((l) => l.name.includes(labelFilter.value.toLowerCase())),
)

async function run(fn, done) {
  try {
    await fn()
    await loadMeta()
    if (done) toast(done)
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
  }
}
const create = () =>
  run(async () => {
    await api.post('/tags', { name: newName.value, emoji: newEmoji.value })
    newName.value = newEmoji.value = ''
  }, 'Topic added')
const save = (t) =>
  run(async () => {
    await api.put(`/tags/${t.id}`, { name: t.name, emoji: t.emoji })
    editing.value = null
  }, 'Topic saved')
const remove = async (t) => {
  const ok = await askConfirm({
    label: 'Delete topic',
    title: `Delete the topic “${t.name}”?`,
    body: `It will be removed from ${t.gloss_count} ${t.gloss_count === 1 ? 'meaning' : 'meanings'}`
      + `${t.article_count ? ` and ${t.article_count} wiki ${t.article_count === 1 ? 'article' : 'articles'}` : ''}.`,
    confirmText: 'Delete',
    danger: true,
  })
  if (!ok) return
  run(() => api.delete(`/tags/${t.id}`), 'Topic deleted')
}
const setKind = (l, kind) => run(() => api.put(`/labels/${l.id}`, { kind }))

// Adding a topic to many words: paste a list, preview what it matches, then add.
const bulkTag = ref(null)
const bulkText = ref('')
const preview = ref(null)
const done = ref(null)
const busy = ref(false)
const tagOptions = computed(() => tags.value.map((t) => ({ value: t.id, label: `${t.emoji} ${t.name}`.trim() })))
const wordCount = computed(() => new Set(bulkText.value.split(/[\n,;\t]/).map((w) => w.trim()).filter((w) => w && !w.startsWith('#'))).size)
// Meanings unticked in the preview (of homonyms and words with several meanings): left out.
const unticked = ref(new Set())
const toAdd = computed(() => (preview.value ? preview.value.meanings_to_tag - unticked.value.size : 0))
const toggleMeaning = (id, on) => {
  const next = new Set(unticked.value)
  if (on) next.delete(id)
  else next.add(id)
  unticked.value = next
}
const setEntry = (row, on) => {
  const next = new Set(unticked.value)
  for (const m of row.meanings) if (!m.tagged) on ? next.delete(m.id) : next.add(m.id)
  unticked.value = next
}
const entryState = (row) => {
  const open = row.meanings.filter((m) => !m.tagged)
  const off = open.filter((m) => unticked.value.has(m.id)).length
  return { checked: off < open.length, indeterminate: off > 0 && off < open.length, disabled: !open.length }
}
watch([bulkTag, bulkText], () => { preview.value = null })
async function bulk(apply) {
  busy.value = true
  try {
    const skip = apply ? [...unticked.value] : []
    const result = await api.post(`/tags/${bulkTag.value}/words`, { text: bulkText.value, apply, skip })
    if (apply) {
      done.value = result
      preview.value = null
      bulkText.value = ''
      await loadMeta()
      toast(`Topic added to ${result.meanings_to_tag} ${result.meanings_to_tag === 1 ? 'meaning' : 'meanings'}`)
    } else {
      done.value = null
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
    <h1 class="cds--type-heading-04">Topics &amp; labels</h1>
    <p class="lead">Topics (genai) are assigned to individual meanings, and are the categories of the wiki’s articles. Labels such as <em>poetic</em> are typed into a meaning's label field; here you can choose how each label is styled.</p>

    <section>
      <h2 class="cds--type-heading-03">Topics</h2>
      <table class="sheet">
        <thead><tr><th>emoji</th><th>name</th><th class="num">meanings</th><th></th></tr></thead>
        <tbody>
          <tr v-for="t in tags" :key="t.id">
            <template v-if="editing === t.id">
              <td><input v-model="t.emoji" class="cds--text-input emoji" aria-label="Emoji" /></td>
              <td><input v-model="t.name" class="cds--text-input" aria-label="Name" @keydown.enter="save(t)" /></td>
              <td class="num">{{ t.gloss_count }}</td>
              <td class="actions">
                <button class="cds--btn cds--btn--primary cds--btn--sm" @click="save(t)">Save</button>
                <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="editing = null; loadMeta()">Cancel</button>
              </td>
            </template>
            <template v-else>
              <td class="emoji-cell">{{ t.emoji }}</td>
              <td><RouterLink :to="{ name: 'lexicon', query: { tag: t.id } }">{{ t.name }}</RouterLink></td>
              <td class="num mono">{{ t.gloss_count }}</td>
              <td class="actions">
                <button class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Edit" @click="editing = t.id"><CdsIcon name="Edit" /></button>
                <button class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Delete" @click="remove(t)"><CdsIcon name="TrashCan" /></button>
              </td>
            </template>
          </tr>
          <tr class="new-row">
            <td><input v-model="newEmoji" class="cds--text-input emoji" placeholder="🏷️" aria-label="New topic emoji" /></td>
            <td><input v-model="newName" class="cds--text-input" placeholder="new topic name" aria-label="New topic name" @keydown.enter="newName && create()" /></td>
            <td></td>
            <td class="actions"><button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!newName" @click="create"><CdsIcon name="Add" />&nbsp;Add</button></td>
          </tr>
        </tbody>
      </table>
    </section>

    <section>
      <h2 class="cds--type-heading-03">Add a topic to many words</h2>
      <p class="hint">Paste headwords, one per line. Every meaning of each word gets the topic (sub-senses are left as they are). You see what matches before anything changes.</p>
      <div class="bulk-form">
        <AppDropdown v-model="bulkTag" label="Topic" :options="tagOptions" placeholder="Choose a topic" searchable />
        <label class="cds--label" for="bulk-words">Words <span v-if="wordCount" class="count">({{ wordCount }})</span></label>
        <textarea id="bulk-words" v-model="bulkText" class="cds--text-area bulk-text" rows="8" spellcheck="false" placeholder="aidrnjas&#10;marānā&#10;…"></textarea>
        <div>
          <button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!bulkTag || !wordCount || busy" @click="bulk(false)">Check the list</button>
        </div>
      </div>

      <div v-if="preview" class="bulk-result" aria-live="polite">
        <p>
          <strong>{{ preview.words_found }}</strong> of {{ preview.words }} words found<template v-if="preview.entries !== preview.words_found"> ({{ preview.entries }} entries)</template>.
          <template v-if="toAdd">
            <strong>{{ toAdd }}</strong> {{ toAdd === 1 ? 'meaning' : 'meanings' }} will get “{{ preview.tag }}”<template v-if="unticked.size"> ({{ unticked.size }} unticked)</template>.
          </template>
          <template v-else>Nothing to add.</template>
          <span v-if="preview.already_tagged"> {{ preview.already_tagged }} already {{ preview.already_tagged === 1 ? 'has' : 'have' }} it.</span>
        </p>
        <details v-if="preview.missing.length" open>
          <summary>Not found ({{ preview.missing.length }}): left out</summary>
          <p class="words">{{ preview.missing.join(', ') }}</p>
        </details>
        <details v-if="preview.ambiguous.length" open>
          <summary>Several words match without accents ({{ preview.ambiguous.length }}): left out, write them with their accents</summary>
          <p class="words">{{ preview.ambiguous.join(', ') }}</p>
        </details>
        <details v-if="preview.unaccented.length">
          <summary>Matched ignoring accents or case ({{ preview.unaccented.length }})</summary>
          <p class="words">{{ preview.unaccented.map((u) => `${u.word} → ${oderian(u.headword)}`).join(', ') }}</p>
        </details>
        <div v-if="preview.to_confirm.length" class="confirm">
          <p class="confirm-title">
            Check these ({{ preview.to_confirm.length }}): homonyms, and words with more than one meaning. Untick any meaning that should not get the topic.
          </p>
          <ul class="confirm-list">
            <li v-for="row in preview.to_confirm" :key="row.id">
              <label class="entry-check">
                <input type="checkbox" v-bind="entryState(row)" @change="setEntry(row, $event.target.checked)" />
                <RouterLink :to="{ name: 'entry', params: { id: row.id } }" target="_blank">{{ oderian(row.headword) }}</RouterLink>
                <span v-if="row.homonym" class="badge">homonym</span>
              </label>
              <ul>
                <li v-for="m in row.meanings" :key="m.id">
                  <label>
                    <input type="checkbox" :checked="m.tagged || !unticked.has(m.id)" :disabled="m.tagged" @change="toggleMeaning(m.id, $event.target.checked)" />
                    {{ m.text }}<span v-if="m.tagged" class="already"> (already has it)</span>
                  </label>
                </li>
              </ul>
            </li>
          </ul>
        </div>
        <div class="bulk-actions">
          <button class="cds--btn cds--btn--primary cds--btn--sm" :disabled="!toAdd || busy" @click="bulk(true)">
            Add “{{ preview.tag }}” to {{ toAdd }} {{ toAdd === 1 ? 'meaning' : 'meanings' }}
          </button>
          <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="preview = null">Cancel</button>
        </div>
      </div>
      <p v-else-if="done" class="bulk-result" aria-live="polite">
        Added “{{ done.tag }}” to {{ done.meanings_to_tag }} {{ done.meanings_to_tag === 1 ? 'meaning' : 'meanings' }} in {{ done.entries_to_change }} {{ done.entries_to_change === 1 ? 'entry' : 'entries' }}.
        <RouterLink :to="{ name: 'lexicon', query: { tag: bulkTag } }">Show all words with this topic</RouterLink>
      </p>
    </section>

    <section>
      <h2 class="cds--type-heading-03">Labels</h2>
      <input v-model="labelFilter" class="cds--text-input filter" placeholder="Filter labels…" aria-label="Filter labels" />
      <table class="sheet">
        <thead><tr><th>label</th><th>kind</th></tr></thead>
        <tbody>
          <tr v-for="l in labels" :key="l.id">
            <td><span class="gloss-label" :class="`kind-${l.kind}`">({{ l.name }})</span></td>
            <td>
              <AppDropdown size="sm" :model-value="l.kind" :aria-label="`Kind of ${l.name}`" :options="store.meta.label_kinds" @change="(kind) => setKind(l, kind)" />
            </td>
          </tr>
        </tbody>
      </table>
    </section>
  </div>
</template>

<style scoped>
.page {
  max-width: 52rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.lead {
  margin: 0.5rem 0 2rem;
  color: var(--cds-text-secondary);
}
section {
  margin-bottom: 3rem;
}
h2 {
  margin-bottom: 0.75rem;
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
  width: 6rem;
}
.emoji,
.emoji-cell {
  width: 4rem;
  text-align: center;
}
.actions {
  width: 1%;
  white-space: nowrap;
}
.filter {
  margin-bottom: 0.5rem;
  max-width: 20rem;
}
.hint {
  margin-bottom: 1rem;
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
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
  font-family: var(--cds-code-01-font-family, monospace);
}
.count {
  color: var(--cds-text-secondary);
}
.bulk-result {
  margin-top: 1.25rem;
  padding: 1rem;
  border-left: 3px solid var(--cds-border-interactive);
  background: var(--cds-layer-01);
  font-size: 0.875rem;
}
.bulk-result details {
  margin-top: 0.75rem;
}
.bulk-result summary {
  cursor: pointer;
}
.words {
  margin: 0.25rem 0 0 1rem;
  color: var(--cds-text-secondary);
}
.confirm {
  margin-top: 1rem;
}
.confirm-title {
  font-weight: 600;
}
.confirm-list {
  margin: 0.5rem 0 0;
  padding: 0;
  list-style: none;
  max-height: 28rem;
  overflow: auto;
}
.confirm-list > li {
  padding: 0.4rem 0;
  border-top: 1px solid var(--garina-grid-line);
}
.confirm-list ul {
  margin: 0.25rem 0 0 1.75rem;
  padding: 0;
  list-style: none;
}
.confirm-list label {
  display: flex;
  gap: 0.5rem;
  align-items: baseline;
  cursor: pointer;
}
.confirm-list input {
  accent-color: var(--cds-interactive);
}
.badge {
  font-size: 0.75rem;
  padding: 0 0.35rem;
  border-radius: 0.5rem;
  background: var(--cds-layer-accent-01);
  color: var(--cds-text-secondary);
}
.already {
  color: var(--cds-text-secondary);
}
.bulk-actions {
  display: flex;
  gap: 0.5rem;
  margin-top: 1rem;
}
.gloss-label {
  text-decoration: none;
  cursor: default;
}
</style>
