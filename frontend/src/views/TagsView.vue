<script setup>
// Topics (genai) of meanings and articles, and the labels typed before a meaning: a list each, under a
// tab of its own (?tab=labels). Adding, editing and giving a topic to many words each have a dialog.
import { computed, nextTick, reactive, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { askConfirm } from '../lib/confirm.js'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import { oderian } from '../lib/settings.js'
import ActionMenu from '../components/ActionMenu.vue'
import AppIcon from '../components/AppIcon.vue'
import AppModal from '../components/AppModal.vue'
import EmojiPicker from '../components/EmojiPicker.vue'
import GlossText from '../components/GlossText.vue'

const route = useRoute()
const onLabels = computed(() => route.query.tab === 'labels')
const count = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`
const byName = (a, b) => a.name.localeCompare(b.name)
const matches = (item, filter) => item.name.toLowerCase().includes(filter.trim().toLowerCase())

// --- the topics
const filter = ref('')
const sort = ref('name')
const SORTS = [{ value: 'name', label: 'Alphabetical' }, { value: 'meanings', label: 'Most meanings' }]
const tags = computed(() => [...store.meta.tags].sort(byName))
const shownTags = computed(() => {
  const found = tags.value.filter((t) => matches(t, filter.value))
  return sort.value === 'meanings' ? found.sort((a, b) => b.gloss_count - a.gloss_count) : found
})
const tagOptions = computed(() => tags.value.map((t) => ({ value: t.id, label: `${t.emoji} ${t.name}`.trim() })))
const pageActions = [{ label: 'Add a topic to many words…', icon: 'ListBulleted', run: () => openWords() }]
const actionsFor = (t) => [
  { label: 'Edit…', icon: 'Edit', run: () => openEdit(t) },
  { label: 'Add to many words…', icon: 'ListBulleted', run: () => openWords(t) },
  { label: 'Delete…', icon: 'TrashCan', danger: true, run: () => remove(t) },
]

// --- the dialogs: one at a time
const dialog = ref(null) // edit | words
const current = ref(null) // the topic it is about; null: a new one, or one still to choose
const added = ref(null) // the id of the topic just added, pointed out until the next dialog
const busy = ref(false)
const error = ref('')
function openDialog(name, tag = null) {
  current.value = tag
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

// --- adding, editing and deleting a topic
const draft = reactive({ name: '', emoji: '' })
function openEdit(t) {
  Object.assign(draft, { name: t.name, emoji: t.emoji })
  openDialog('edit', t)
}
function openAdd(name = '') {
  Object.assign(draft, { name, emoji: '' })
  openDialog('edit')
}
async function save() {
  if (!draft.name.trim()) return
  if (current.value) return submit(() => api.put(`/tags/${current.value.id}`, { ...draft }), 'Topic saved')
  let id = null
  await submit(async () => { id = (await api.post('/tags', { ...draft })).id }, 'Topic added')
  if (!id) return
  filter.value = ''
  added.value = id
  await nextTick()
  document.getElementById(`topic-${id}`)?.scrollIntoView({ block: 'center' })
}
async function remove(t) {
  const ok = await askConfirm({
    label: 'Delete topic',
    title: `Delete the topic “${t.name}”?`,
    body: t.gloss_count || t.article_count || t.culture_count
      ? `It will be removed from ${[count(t.gloss_count, 'meaning'), t.article_count && count(t.article_count, 'encyclopedia article'),
        t.culture_count && count(t.culture_count, 'culture article')].filter(Boolean).join(' and ')}.`
      : 'Nothing has this topic.',
    confirmText: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await api.delete(`/tags/${t.id}`)
    toast('Topic deleted')
    await loadMeta()
  } catch (e) {
    toast('Not deleted', { kind: 'error', subtitle: e.message })
  }
}

// --- one topic for many words: a pasted list, then what it matches
const bulkTag = ref(null)
const bulkText = ref('')
const preview = ref(null)
const unticked = ref(new Set()) // meanings (of homonyms and words with several) to leave out
const wordCount = computed(() => new Set(bulkText.value.split(/[\n,;\t]/).map((w) => w.trim()).filter((w) => w && !w.startsWith('#'))).size)
const toAdd = computed(() => (preview.value ? preview.value.meanings_to_tag - unticked.value.size : 0))
watch([bulkTag, bulkText], () => { preview.value = null })
function openWords(t = null) {
  bulkTag.value = t?.id ?? null
  bulkText.value = ''
  preview.value = null
  openDialog('words', t)
}
function toggleMeaning(id, on) {
  const next = new Set(unticked.value)
  if (on) next.delete(id)
  else next.add(id)
  unticked.value = next
}
function setEntry(row, on) {
  const next = new Set(unticked.value)
  for (const m of row.meanings) if (!m.tagged) on ? next.delete(m.id) : next.add(m.id)
  unticked.value = next
}
function entryState(row) {
  const open = row.meanings.filter((m) => !m.tagged)
  const off = open.filter((m) => unticked.value.has(m.id)).length
  return { checked: off < open.length || !open.length, indeterminate: off > 0 && off < open.length, disabled: !open.length }
}
const sendWords = (apply) => api.post(`/tags/${bulkTag.value}/words`, { text: bulkText.value, apply, skip: apply ? [...unticked.value] : [] })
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
const addToWords = () => submit(() => sendWords(true), `“${preview.value.tag}” added to ${count(toAdd.value, 'meaning')}`)

// --- the labels
const labelFilter = ref('')
const kind = ref('')
const kindOptions = computed(() => [{ value: '', label: 'All kinds' }, ...store.meta.label_kinds])
const shownLabels = computed(() => store.meta.labels.filter((l) => matches(l, labelFilter.value) && (!kind.value || l.kind === kind.value)))
async function setKind(l, to) {
  try {
    await api.put(`/labels/${l.id}`, { kind: to })
    toast(`“${l.name}” is now: ${store.meta.label_kinds.find((k) => k.value === to)?.label}`)
    await loadMeta()
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
  }
}
</script>

<template>
  <div class="page">
    <header class="head">
      <h1 class="title-1">Topics &amp; labels</h1>
      <div v-if="!onLabels" class="head-actions">
        <button type="button" class="btn btn-primary" @click="openAdd()"><AppIcon name="Add" />Add topic</button>
        <ActionMenu label="More actions" :items="pageActions" />
      </div>
    </header>

    <nav class="tabs" aria-label="Topics or labels">
      <RouterLink :to="{ name: 'tags' }" :class="{ here: !onLabels }" :aria-current="onLabels ? null : 'page'">Topics <span>{{ tags.length }}</span></RouterLink>
      <RouterLink :to="{ name: 'tags', query: { tab: 'labels' } }" :class="{ here: onLabels }" :aria-current="onLabels ? 'page' : null">Labels <span>{{ store.meta.labels.length }}</span></RouterLink>
    </nav>

    <template v-if="!onLabels">
      <p class="lead">What meanings and articles are about. Choose a topic to see its words.</p>
      <div class="tools">
        <input v-model="filter" type="search" class="input search" placeholder="Search topics" aria-label="Search topics" autocomplete="off" spellcheck="false" />
        <span v-if="filter.trim()" class="total" role="status">{{ shownTags.length }} of {{ tags.length }}</span>
        <AppDropdown v-model="sort" class="choose" size="sm" aria-label="Sort topics by" :options="SORTS" />
      </div>
      <ul v-if="shownTags.length" class="rows">
        <li v-for="t in shownTags" :id="`topic-${t.id}`" :key="t.id" :class="{ added: added === t.id }">
          <span class="emoji" aria-hidden="true">{{ t.emoji }}</span>
          <RouterLink class="name" :to="{ name: 'lexicon', query: { tag: t.id } }" :title="`Words with the topic ${t.name}`">{{ t.name }}</RouterLink>
          <span class="uses">
            <span>{{ t.gloss_count ? count(t.gloss_count, 'meaning') : 'no meanings' }}</span>
            <RouterLink v-if="t.article_count" :to="{ name: 'wiki-category', params: { name: t.name } }">{{ count(t.article_count, 'article') }}</RouterLink>
            <RouterLink v-if="t.culture_count" :to="{ name: 'culture-category', params: { name: t.name } }">{{ count(t.culture_count, 'culture article') }}</RouterLink>
          </span>
          <ActionMenu :label="`Actions for ${t.name}`" :items="actionsFor(t)" />
        </li>
      </ul>
      <div v-else class="none">
        <p>{{ filter.trim() ? `No topic matches “${filter.trim()}”.` : 'No topics yet.' }}</p>
        <button v-if="filter.trim()" type="button" class="btn btn-secondary btn-sm" @click="openAdd(filter.trim())"><AppIcon name="Add" />Add it as a new topic</button>
      </div>
    </template>

    <template v-else>
      <p class="lead">Notes on usage before a meaning, such as <span class="gloss-label kind-register">(poetic)</span>. New ones are added by typing them in the entry editor; the kind chosen here sets how a label looks.</p>
      <div class="tools">
        <input v-model="labelFilter" type="search" class="input search" placeholder="Search labels" aria-label="Search labels" autocomplete="off" spellcheck="false" />
        <span v-if="labelFilter.trim() || kind" class="total" role="status">{{ shownLabels.length }} of {{ store.meta.labels.length }}</span>
        <AppDropdown v-model="kind" class="choose" size="sm" aria-label="Show labels of kind" :options="kindOptions" />
      </div>
      <ul v-if="shownLabels.length" class="rows labels">
        <li v-for="l in shownLabels" :key="l.id">
          <RouterLink class="label-link" :to="{ name: 'lexicon', query: { label: l.name } }" :title="`Words labelled ${l.name}`"><span class="gloss-label" :class="`kind-${l.kind}`">({{ l.name }})</span></RouterLink>
          <AppDropdown class="choose" size="sm" :model-value="l.kind" :aria-label="`Kind of ${l.name}`" :options="store.meta.label_kinds" @change="(to) => setKind(l, to)" />
        </li>
      </ul>
      <p v-else class="none">{{ labelFilter.trim() || kind ? 'No labels match.' : 'No labels yet.' }}</p>
    </template>

    <AppModal :open="dialog === 'edit'" :title="current ? `Edit “${current.name}”` : 'Add a topic'" sticky @close="closeDialog">
      <form id="topic-form" class="fields" @submit.prevent="save">
        <div class="name-row">
          <div class="name-field">
            <label class="label" for="topic-name">Name</label>
            <input id="topic-name" v-model="draft.name" class="input" placeholder="e.g. astronomy" autocomplete="off" />
          </div>
          <div class="emoji-field">
            <span class="label" aria-hidden="true">Emoji</span>
            <EmojiPicker v-model="draft.emoji" :meaning="draft.name" />
          </div>
        </div>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </form>
      <template #footer="{ close }">
        <button type="button" class="btn" @click="close">Cancel</button>
        <button type="submit" form="topic-form" class="btn btn-primary" :disabled="!draft.name.trim() || busy">{{ current ? 'Save' : 'Add topic' }}</button>
      </template>
    </AppModal>

    <AppModal :open="dialog === 'words'" size="sm" :title="current ? `Add “${current.name}” to many words` : 'Add a topic to many words'" sticky @close="closeDialog">
      <div v-if="!preview" class="fields">
        <AppDropdown v-if="!current" v-model="bulkTag" label="Topic" :options="tagOptions" placeholder="Choose a topic" searchable />
        <div>
          <label class="label" for="bulk-words">Words, one per line</label>
          <textarea id="bulk-words" v-model="bulkText" class="input" rows="8" spellcheck="false"></textarea>
          <p class="help">Every meaning of each word gets the topic, except sub-senses. Next you see which words match, before anything is saved.</p>
        </div>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <div v-else class="fields">
        <p>
          {{ preview.words_found }} of {{ count(preview.words, 'word') }} found.
          <template v-if="toAdd">{{ count(toAdd, 'meaning') }} will get “{{ preview.tag }}”.</template>
          <template v-else>Nothing to add.</template>
          {{ preview.already_tagged ? `${preview.already_tagged} already ${preview.already_tagged === 1 ? 'has' : 'have'} it.` : '' }}
        </p>
        <p v-if="preview.missing.length" class="soft">Not found: {{ preview.missing.join(', ') }}</p>
        <p v-if="preview.ambiguous.length" class="soft">Several words match without accents, so write the accents: {{ preview.ambiguous.join(', ') }}</p>
        <details v-if="preview.unaccented.length" class="soft">
          <summary>Matched ignoring accents or case ({{ preview.unaccented.length }})</summary>
          <p>{{ preview.unaccented.map((u) => `${u.word} → ${oderian(u.headword)}`).join(', ') }}</p>
        </details>
        <div v-if="preview.to_confirm.length">
          <p class="confirm-title">Untick any meaning that should not get the topic</p>
          <p class="help">Only homonyms and words with several meanings are listed.</p>
          <ul class="matches">
            <li v-for="row in preview.to_confirm" :key="row.id">
              <div class="entry">
                <input type="checkbox" v-bind="entryState(row)" :aria-label="`All meanings of ${row.headword}`" @change="setEntry(row, $event.target.checked)" />
                <RouterLink :to="{ name: 'entry', params: { id: row.id } }" target="_blank">{{ oderian(row.headword) }}</RouterLink>
                <span v-if="row.homonym" class="chip">homonym</span>
              </div>
              <label v-for="m in row.meanings" :key="m.id">
                <input type="checkbox" :checked="m.tagged || !unticked.has(m.id)" :disabled="m.tagged" @change="toggleMeaning(m.id, $event.target.checked)" />
                <span><GlossText :text="m.text" /><span v-if="m.tagged" class="soft"> (already has it)</span></span>
              </label>
            </li>
          </ul>
        </div>
        <p v-if="error" class="notice tone-error" role="alert">{{ error }}</p>
      </div>
      <template #footer="{ close }">
        <template v-if="!preview">
          <button type="button" class="btn" @click="close">Cancel</button>
          <button type="button" class="btn btn-primary" :disabled="!bulkTag || !wordCount || busy" @click="checkWords">Check {{ wordCount ? count(wordCount, 'word') : 'words' }}</button>
        </template>
        <template v-else>
          <button type="button" class="btn" @click="preview = null">Back</button>
          <button type="button" class="btn btn-primary" :disabled="!toAdd || busy" @click="addToWords">Add to {{ count(toAdd, 'meaning') }}</button>
        </template>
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
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
}
.head {
  justify-content: space-between;
  min-height: var(--spacing-control); /* the same with and without its buttons */
}
.tabs {
  display: flex;
  gap: 1.5rem;
  margin-top: 1rem;
  border-bottom: 1px solid var(--color-line);

  a {
    margin-bottom: -1px;
    padding: 0.5rem 0;
    border-bottom: 2px solid transparent;
    color: var(--color-ink-soft);
    text-decoration: none;
  }
  a:hover {
    color: var(--color-ink);
  }
  .here {
    border-color: var(--color-accent);
    color: var(--color-accent);
    font-weight: 700;
  }
  span {
    margin-left: 0.25rem;
    color: var(--color-ink-faint);
    font-size: 0.8125rem;
    font-weight: 400;
  }
}
.lead {
  margin: 1rem 0 1.25rem;
  color: var(--color-ink-soft);
}
.tools {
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
.choose {
  flex: none;
  width: 10.5rem;
  margin-left: auto;
}
.rows li {
  display: grid;
  grid-template-columns: 2rem 1fr auto 2rem;
  align-items: center;
  gap: 0.5rem;
  min-height: 3rem;
  padding-block: 0.375rem;
  border-top: 1px solid var(--color-line);
}
.rows li.added {
  background: var(--color-selected);
}
.rows.labels li {
  grid-template-columns: 1fr auto;
}
.emoji {
  font-size: 1.25rem;
  text-align: center;
}
.name {
  min-width: 0;
  font-size: 1.0625rem;
  overflow-wrap: anywhere;
}
.uses {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0 0.75rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.label-link {
  justify-self: start;
  text-decoration: none;

  &:hover {
    text-decoration: underline;
  }
}
.none {
  display: grid;
  justify-items: center;
  gap: 0.75rem;
  padding: 2.5rem 1rem;
  border-top: 1px solid var(--color-line);
  color: var(--color-ink-soft);
}
.fields {
  display: grid;
  gap: 1rem;
}
.name-row {
  display: flex;
  gap: 0.75rem;
}
.name-field {
  flex: 1;
  min-width: 0;
}
.emoji-field {
  flex: 0 0 4rem;
}
.soft {
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.soft summary {
  cursor: pointer;
}
.confirm-title {
  font-weight: 600;
}
.matches {
  max-height: 18rem;
  margin-top: 0.5rem;
  overflow: auto;

  li {
    padding: 0.375rem 0;
    border-top: 1px solid var(--color-line);
  }
  .entry,
  label {
    display: flex;
    gap: 0.5rem;
    align-items: baseline;
    padding: 0.125rem 0;
  }
  label {
    margin-left: 1.5rem;
    cursor: pointer;
  }
}
</style>
