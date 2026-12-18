<script setup>
import { askConfirm } from '../lib/confirm.js'
import { computed, reactive, ref } from 'vue'
import { api } from '../lib/api.js'
import { store, loadMeta, toast } from '../lib/store.js'
import CdsIcon from '../components/CdsIcon.vue'
import { titleName } from '../lib/wiktionary.js'

const filter = ref('')
const editing = ref(null) // language id being edited
const draftName = ref('')
const draft = reactive({ wiktionary_name: '', strip_marks: false, aliases: [], ancestor: false })
const newAlias = ref('')
const mergeTarget = reactive({}) // language id → id to merge into

// ignored (not a borrowing source) but with cognates: still listed, for its Wiktionary settings
const active = computed(() =>
  store.meta.languages
    .filter((l) => !l.ignored || l.cognate_count)
    .filter((l) => {
      const needle = filter.value.trim().toLowerCase()
      return !needle || [l.name, ...l.aliases].some((n) => n.toLowerCase().includes(needle))
    })
    .sort((a, b) => b.entry_count + b.cognate_count - a.entry_count - a.cognate_count || a.name.localeCompare(b.name)),
)
const ignored = computed(() => store.meta.languages.filter((l) => l.ignored && !l.cognate_count))
const targets = computed(() =>
  store.meta.languages.filter((l) => !l.ignored).sort((a, b) => a.name.localeCompare(b.name)),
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
function startRename(l) {
  editing.value = l.id
  draftName.value = l.name
  draft.wiktionary_name = l.wiktionary_name
  draft.strip_marks = l.strip_marks
  draft.aliases = [...l.aliases]
  draft.ancestor = l.ancestor
  newAlias.value = ''
}
// Other names and abbreviations the language is recognised by in etymologies (fr → French).
function addAlias() {
  const name = newAlias.value.trim().replace(/\.+$/, '')
  if (name && !draft.aliases.some((a) => a.toLowerCase() === name.toLowerCase())) draft.aliases.push(name)
  newAlias.value = ''
}
async function rename(l) {
  addAlias() // a name typed but not yet added counts too
  try {
    const saved = await api.put(`/languages/${l.id}`, { name: draftName.value, ...draft })
    editing.value = null
    await loadMeta()
    toast('Language saved', saved.linked ? { subtitle: `${words(saved.linked)} using a new name now linked to ${saved.name}` } : {})
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
  }
}
const words = (n) => `${n} ${n === 1 ? 'word' : 'words'}`
async function merge(l) {
  const into = store.meta.languages.find((t) => t.id === Number(mergeTarget[l.id]))
  if (!into) return
  const ok = await askConfirm({
    label: 'Merge languages',
    title: `Merge “${l.name}” into “${into.name}”?`,
    body: `Its borrowings (${words(l.entry_count)}) and cognates (${words(l.cognate_count)}) move to “${into.name}”, and “${l.name}” is recognised as “${into.name}” from now on, also by future imports.`,
    confirmText: 'Merge',
  })
  if (!ok) return
  run(() => api.post(`/languages/${l.id}/merge`, { into: into.id }), `Merged into ${into.name}`)
}
async function ignore(l) {
  const ok = await askConfirm({
    label: 'Ignore language',
    title: `Ignore “${l.name}”?`,
    body: `Its ${l.entry_count} ${l.entry_count === 1 ? 'word loses' : 'words lose'} this link, and imports will no longer treat “${l.name}” as a source language. Useful for a language words are inherited from. You can restore it later.`,
    confirmText: 'Ignore',
    danger: true,
  })
  if (!ok) return
  run(() => api.post(`/languages/${l.id}/ignore`), `${l.name} ignored`)
}
const restore = (l) => run(() => api.post(`/languages/${l.id}/restore`), `${l.name} restored`)
</script>

<template>
  <div class="page">
    <h1 class="cds--type-heading-04">Languages</h1>
    <p class="lead">
      Source languages of borrowed and calqued words, as found at the start of etymologies (“romani ćhaj”, “calque latin …”),
      and the languages of cognates.
      Merge abbreviations into one name (<em>agk</em> → <em>Ancient Greek</em>): the merged names stay recognised, also by future imports.
      Cognates link to Wiktionary under the language’s <em>Wiktionary name</em>.
    </p>

    <input v-model="filter" class="cds--text-input filter" placeholder="Filter languages…" aria-label="Filter languages" />
    <table class="sheet">
      <thead><tr><th>language</th><th class="num" title="Words inherited, borrowed or calqued from it">words</th><th class="num" title="Words with a cognate in it">cognates</th><th>Wiktionary</th><th>merge into</th><th></th></tr></thead>
      <tbody>
        <tr v-for="l in active" :key="l.id">
          <td>
            <template v-if="editing === l.id">
              <div class="edit-form" @keydown.esc="editing = null">
                <label class="cds--label" :for="`ln-${l.id}`">Name</label>
                <input :id="`ln-${l.id}`" v-model="draftName" class="cds--text-input" @keydown.enter="rename(l)" />
                <span class="cds--label" :id="`la-${l.id}`">Other names and abbreviations</span>
                <div class="alias-chips" role="group" :aria-labelledby="`la-${l.id}`">
                  <span v-for="(a, i) in draft.aliases" :key="a" class="cds--tag cds--tag--md alias-chip">
                    <span class="cds--tag__label">{{ a }}</span>
                    <button type="button" class="alias-remove" :title="`Remove ${a}`" :aria-label="`Remove ${a}`" @click="draft.aliases.splice(i, 1)"><CdsIcon name="Close" /></button>
                  </span>
                  <span class="alias-add">
                    <input v-model="newAlias" class="cds--text-input" placeholder="e.g. fr" :aria-label="`Add another name for ${draftName || l.name}`" @keydown.enter.prevent="addAlias" />
                    <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" :disabled="!newAlias.trim()" @click="addAlias"><CdsIcon name="Add" />&nbsp;Add</button>
                  </span>
                </div>
                <p class="field-hint">Etymologies naming the language this way (“calque fr oxygène”) are linked to it, now and in future imports.</p>
                <label class="cds--label" :for="`lw-${l.id}`">Wiktionary name</label>
                <input :id="`lw-${l.id}`" v-model="draft.wiktionary_name" class="cds--text-input" :placeholder="titleName(draftName)" @keydown.enter="rename(l)" />
                <label class="check">
                  <input v-model="draft.strip_marks" type="checkbox" />
                  <span>Leave length marks out of links (<em>mālum</em> → <em>malum</em>, as for Latin)</span>
                </label>
                <label class="check">
                  <input v-model="draft.ancestor" type="checkbox" />
                  <span>An ancestor of Oderian (like Proto-Indo-European): its words are <em>inherited</em>, not borrowed</span>
                </label>
                <span class="edit-buttons">
                  <button class="cds--btn cds--btn--primary cds--btn--sm" :disabled="!draftName.trim()" @click="rename(l)">Save</button>
                  <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="editing = null">Cancel</button>
                </span>
              </div>
            </template>
            <template v-else>
              <span class="lang-name">{{ l.name }}</span>
              <span v-if="l.aliases.length" class="aliases">also {{ l.aliases.join(', ') }}</span>
              <span v-if="l.ancestor" class="aliases" title="Words from it are inherited, not borrowed">ancestor: words are inherited</span>
              <span v-if="l.ignored" class="aliases" title="Imports and “Detect in etymology” don’t treat it as a borrowing source">not a borrowing source</span>
            </template>
          </td>
          <td class="num mono">
            <RouterLink v-if="l.entry_count" :to="{ name: 'lexicon', query: { language: l.id } }" :title="`Words ${l.ancestor ? 'inherited' : 'borrowed or calqued'} from ${l.name}`">{{ l.entry_count }}</RouterLink>
            <span v-else class="zero">0</span>
          </td>
          <td class="num mono">
            <RouterLink v-if="l.cognate_count" :to="{ name: 'lexicon', query: { cognate: l.id } }" :title="`Words with cognates in ${l.name}`">{{ l.cognate_count }}</RouterLink>
            <span v-else class="zero">0</span>
          </td>
          <td class="wikt">
            {{ l.link_name }}
            <span v-if="l.strip_marks" class="tag" title="Length marks are left out of Wiktionary links">ā → a</span>
          </td>
          <td>
            <div class="merge">
            <AppDropdown
              v-model="mergeTarget[l.id]"
              class="merge-target"
              size="sm"
              searchable
              :aria-label="`Merge ${l.name} into`"
              placeholder="choose a language…"
              :options="targets.filter((t) => t.id !== l.id).map((t) => ({ value: t.id, label: t.name }))"
            />
            <button class="cds--btn cds--btn--tertiary cds--btn--sm" :disabled="!mergeTarget[l.id]" @click="merge(l)">Merge</button>
            </div>
          </td>
          <td class="actions">
            <button class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="`Edit ${l.name}: name, other names, Wiktionary name`" @click="startRename(l)"><CdsIcon name="Edit" /></button>
            <button v-if="l.ignored" class="cds--btn cds--btn--ghost cds--btn--sm" :title="`Treat ${l.name} as a borrowing source again`" @click="restore(l)">Restore</button>
            <button v-else-if="l.entry_count" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="`Ignore ${l.name}: not a source language`" @click="ignore(l)"><CdsIcon name="TrashCan" /></button>
          </td>
        </tr>
        <tr v-if="!active.length"><td colspan="6" class="none">No languages{{ filter ? ' match' : ' yet' }}.</td></tr>
      </tbody>
    </table>

    <section v-if="ignored.length" class="ignored">
      <h2 class="cds--type-heading-02">Ignored</h2>
      <p class="lead">Not treated as source languages: imports and “Detect in etymology” skip them.</p>
      <ul>
        <li v-for="l in ignored" :key="l.id">
          {{ l.name }}<span v-if="l.aliases.length" class="aliases">also {{ l.aliases.join(', ') }}</span>
          <button class="cds--btn cds--btn--ghost cds--btn--sm" @click="restore(l)">Restore and relink</button>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.page {
  max-width: 56rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.lead {
  margin: 0.5rem 0 1.5rem;
  color: var(--cds-text-secondary);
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
.sheet a {
  color: var(--cds-link-primary);
}
.num {
  text-align: right !important;
  width: 5rem;
}
.aliases {
  margin-left: 0.5rem;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.merge {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}
.merge-target {
  width: 13rem;
}
.merge .cds--btn,
.rename .cds--btn {
  min-height: 2rem;
  padding-block: 0;
  align-items: center;
}
.rename {
  display: flex;
  gap: 0.5rem;
  align-items: center;
}
.actions {
  width: 1%;
  white-space: nowrap;
}
.none {
  color: var(--cds-text-helper);
}
.ignored {
  margin-top: 2.5rem;
}
.ignored ul {
  list-style: none;
  padding: 0;
}
.ignored li {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.lang-name {
  font-weight: 600;
}
.zero {
  color: var(--cds-text-disabled);
}
.wikt {
  font-size: 0.8125rem;
  color: var(--cds-text-secondary);
  white-space: nowrap;
}
.tag {
  margin-left: 0.375rem;
  padding: 0 0.375rem;
  border-radius: 0.5rem;
  background: var(--cds-layer-accent-01);
  font-size: 0.6875rem;
}
.edit-form {
  display: grid;
  gap: 0.25rem;
  min-width: 16rem;
}
.edit-form .cds--label {
  margin: 0.25rem 0 0;
}
.edit-form .check {
  display: flex;
  gap: 0.5rem;
  align-items: flex-start;
  margin-top: 0.375rem;
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
}
.edit-form .check input {
  accent-color: var(--cds-interactive, var(--cds-focus));
}
.edit-buttons {
  display: flex;
  gap: 0.25rem;
  margin-top: 0.5rem;
}
.alias-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem;
}
.alias-chip {
  gap: 0.125rem;
  padding-right: 0.125rem;
  margin: 0;
}
.alias-remove {
  display: inline-flex;
  padding: 0.125rem;
  border: 0;
  border-radius: 50%;
  background: none;
  color: inherit;
  cursor: pointer;
}
.alias-remove:hover {
  background: var(--cds-layer-hover-01, rgba(0, 0, 0, 0.08));
}
.alias-remove:focus-visible {
  outline: 2px solid var(--cds-focus);
}
.alias-add {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
}
.alias-add .cds--text-input {
  width: 9rem;
  height: 2rem;
}
.field-hint {
  margin: 0;
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
}
</style>
