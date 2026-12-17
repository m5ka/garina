<script setup>
import { askConfirm } from '../lib/confirm.js'
import { computed, ref } from 'vue'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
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
    body: `It will be removed from ${t.gloss_count} ${t.gloss_count === 1 ? 'meaning' : 'meanings'}.`,
    confirmText: 'Delete',
    danger: true,
  })
  if (!ok) return
  run(() => api.delete(`/tags/${t.id}`), 'Topic deleted')
}
const setKind = (l, kind) => run(() => api.put(`/labels/${l.id}`, { kind }))
</script>

<template>
  <div class="page">
    <h1 class="cds--type-heading-04">Topics &amp; labels</h1>
    <p class="lead">Topics (genai) are assigned to individual meanings. Labels such as <em>poetic</em> are typed into a meaning's label field; here you can choose how each label is styled.</p>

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
.gloss-label {
  text-decoration: none;
  cursor: default;
}
</style>
