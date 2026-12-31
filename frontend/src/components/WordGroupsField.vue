<script setup>
// The synonyms of an entry in the editor, or the words under its “See also”: words linked one by
// one, and groups of words that are all linked to each other (see lib/wordGroups.js). One field finds
// both; words linked one by one can be made into a group, and a group of synonyms into one under
// “See also” or the other way round. With `linkKinds`, the field also adds links to pages.
import { computed, nextTick, ref } from 'vue'
import { api } from '../lib/api.js'
import { respelled } from '../lib/settings.js'
import { superscript } from '../lib/format.js'
import { addToGroup, addWord, convertGroup, joinGroup, leaveGroup, makeGroup, otherRelation, RELATIONS, removeFromGroup, sharedMeaning, wordOptions } from '../lib/wordGroups.js'
import AddPicker from './AddPicker.vue'
import EditChip from './EditChip.vue'
import GlossText from './GlossText.vue'

const props = defineProps({
  form: { type: Object, required: true }, // the editor's form: its words and groups of this relation are changed
  relation: { type: String, required: true }, // synonym | see_also
  entryId: { type: Number, default: null }, // null: a new entry
  texts: { type: Array, default: () => [] }, // the entry's meanings
  linkKinds: { type: Array, default: null }, // see `kinds` of AddPicker; their options have a `link`
})
const emit = defineEmits(['link'])

const TEXTS = {
  synonym: {
    add: 'Synonym', addName: 'Add a synonym or join a synonym group', group: 'synonym group', single: 'single synonyms',
    about: 'Words in a group are all synonyms of each other. Which share a meaning with',
    makeTitle: 'For words that are all synonyms of each other',
    shared: 'meaning they share', example: 'window', sharedTitle: 'The meaning they share',
    convert: 'Move to synonyms',
  },
  see_also: {
    add: 'See also', addName: 'Add a word, a group or a link under “See also”', group: 'see-also group', single: 'single words',
    about: 'Words in a group all show each other under “See also”. Which belong with',
    makeTitle: 'For words that should all show each other under “See also”',
    shared: 'what they share', example: 'epithets of the sun god', sharedTitle: 'What they share',
    convert: 'Move to see also',
  },
}
const t = computed(() => TEXTS[props.relation])
const other = computed(() => TEXTS[otherRelation(props.relation)])
const words = computed(() => props.form[RELATIONS[props.relation].words])
const groups = computed(() => props.form[RELATIONS[props.relation].groups])
const removeWord = (l) => { props.form[RELATIONS[props.relation].words] = words.value.filter((x) => x.id !== l.id) }

const name = (l) => l.headword + superscript(l.homonym)
const ownName = computed(() => props.form.headword.trim() || 'this word')

const lookup = (q) => api.get('/synonyms/lookup', { q, limit: 12, respelled: respelled.value, relation: props.relation })
const find = async (q) => wordOptions(await lookup(q), props.form, props.relation, props.entryId, name)
const kinds = computed(() => props.linkKinds && [{ value: 'entry', label: 'Entry', placeholder: 'spelling or meaning', search: find }, ...props.linkKinds])
function pick(o) {
  if (o.link) emit('link', o.link)
  else if (o.group) joinGroup(props.form, props.relation, o.group, props.entryId)
  else addWord(props.form, props.relation, o.entry)
}
const findFor = (group) => async (q) => {
  const taken = new Set([props.entryId, ...group.entries.map((e) => e.id)])
  return (await lookup(q)).entries.filter((e) => !taken.has(e.id))
    .map((e) => ({ value: e.id, label: name(e), hint: e.gloss, serif: true, entry: e }))
}

// --- making a group: which of the words, and the meaning they share
const root = ref(null)
const making = ref(null) // { ids, meaning }
const chosen = computed(() => words.value.filter((l) => making.value?.ids.includes(l.id)))
async function startGroup() {
  making.value = { ids: words.value.map((l) => l.id), meaning: sharedMeaning(words.value, props.texts) }
  await nextTick()
  root.value?.querySelector('.making .input')?.focus()
}
async function stopGroup() {
  making.value = null
  await nextTick()
  root.value?.querySelector('.start-group')?.focus()
}
function finishGroup() {
  if (!chosen.value.length) return
  makeGroup(props.form, props.relation, chosen.value, making.value.meaning.trim())
  stopGroup()
}
async function convert(group) {
  convertGroup(props.form, props.relation, group)
  await nextTick()
  document.querySelector(`[data-group="${group._key}"] .convert`)?.focus() // where it is now
}
</script>

<template>
  <div ref="root" class="word-groups">
    <fieldset v-if="making" class="group making">
      <legend class="visually-hidden">New {{ t.group }}</legend>
      <p class="about">{{ t.about }} {{ ownName }}?</p>
      <div class="chips">
        <label v-for="l in words" :key="l.id" class="choice"><input v-model="making.ids" type="checkbox" :value="l.id" /><strong>{{ name(l) }}</strong> <span class="quiet"><GlossText :text="l.gloss" /></span></label>
      </div>
      <div class="chips">
        <input v-model="making.meaning" class="input input-sm meaning" maxlength="200" :aria-label="t.sharedTitle" :placeholder="`${t.shared}, e.g. ${t.example}`" autocomplete="off" @keydown.enter.prevent="finishGroup" @keydown.esc.stop.prevent="stopGroup" />
        <button type="button" class="add-chip" :disabled="!chosen.length" @click="finishGroup">Make group</button>
        <button type="button" class="add-chip" @click="stopGroup">Cancel</button>
      </div>
    </fieldset>

    <div v-else class="chips">
      <EditChip v-for="l in words" :key="l.id" :name="l.headword" @remove="removeWord(l)"><strong>{{ name(l) }}</strong> <GlossText :text="l.gloss" /></EditChip>
      <AddPicker :label="t.add" :name="t.addName" placeholder="spelling or meaning" :search="find" :kinds="kinds" @pick="pick" />
      <button v-if="words.length" type="button" class="add-chip start-group" :title="t.makeTitle" @click="startGroup">Make a group…</button>
    </div>

    <div v-for="g in groups" :key="g._key" class="group" role="group" :data-group="g._key" :aria-label="`${t.group} ${g.meaning}`">
      <div class="group-head">
        <input v-model="g.meaning" class="input input-sm meaning" maxlength="200" :aria-label="t.sharedTitle" :title="`${t.sharedTitle}; changes for every word in the group`" :placeholder="t.shared" autocomplete="off" />
        <div class="group-buttons">
          <button type="button" class="add-chip convert" :title="`Makes it a ${other.group}, for every word in it`" @click="convert(g)">{{ other.convert }}</button>
          <button type="button" class="add-chip" :title="g.id ? `Takes only ${ownName} out: the others stay together` : `Back to ${t.single}`" @click="leaveGroup(form, relation, g)">{{ g.id ? 'Leave group' : 'Ungroup' }}</button>
        </div>
      </div>
      <div class="chips">
        <EditChip v-for="l in g.entries" :key="l.id" :name="l.headword" :removable="g.added.includes(l.id)" @remove="removeFromGroup(form, relation, g, l)"><strong>{{ name(l) }}</strong> <GlossText :text="l.gloss" /></EditChip>
        <AddPicker label="Word" name="Add a word to this group" placeholder="spelling or meaning" :search="findFor(g)" @pick="(o) => addToGroup(form, relation, g, o.entry)" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.word-groups {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-width: 0;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
}
.group {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  min-width: 0;
  margin: 0;
  padding: 0.625rem 0.75rem;
  border: 1px solid var(--color-line);
  border-radius: var(--radius-control);
}
.group-head,
.group-buttons {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.375rem;
}
.meaning {
  flex: 0 1 20rem;
  width: auto;
  min-width: 0;
}
.about,
.quiet {
  color: var(--color-ink-soft);
}
.choice {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 1.75rem;
  margin: 0 0.75rem 0 0;
  cursor: pointer;
  strong { font-family: var(--font-word); font-weight: 600; }
}
@container editor (max-width: 40rem) {
  .meaning { flex: 1 1 100%; }
  .choice { min-height: 2.25rem; }
}
</style>
