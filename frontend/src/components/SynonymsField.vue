<script setup>
// The synonyms of an entry in the editor: words linked one by one, and groups of words that all
// share a meaning (see lib/synonyms.js). One field finds both; words linked one by one can be made
// into a group.
import { computed, nextTick, ref } from 'vue'
import { api } from '../lib/api.js'
import { respelled } from '../lib/settings.js'
import { superscript } from '../lib/format.js'
import { addSynonym, addToGroup, joinGroup, leaveGroup, makeGroup, removeFromGroup, sharedMeaning, synonymOptions } from '../lib/synonyms.js'
import AddPicker from './AddPicker.vue'
import EditChip from './EditChip.vue'

const props = defineProps({
  form: { type: Object, required: true }, // the editor's form: its synonyms and synonym_groups are changed
  entryId: { type: Number, default: null }, // null: a new entry
  texts: { type: Array, default: () => [] }, // the entry's meanings
})

const name = (l) => l.headword + superscript(l.homonym)
const ownName = computed(() => props.form.headword.trim() || 'this word')

const lookup = (q) => api.get('/synonyms/lookup', { q, limit: 12, respelled: respelled.value })
const find = async (q) => synonymOptions(await lookup(q), props.form, props.entryId, name)
const pick = (o) => (o.group ? joinGroup(props.form, o.group, props.entryId) : addSynonym(props.form, o.entry))
const findFor = (group) => async (q) => {
  const taken = new Set([props.entryId, ...group.entries.map((e) => e.id)])
  return (await lookup(q)).entries.filter((e) => !taken.has(e.id))
    .map((e) => ({ value: e.id, label: name(e), hint: e.gloss, serif: true, entry: e }))
}

// --- making a group: which of the synonyms, and the meaning they share
const root = ref(null)
const making = ref(null) // { ids, meaning }
const chosen = computed(() => props.form.synonyms.filter((l) => making.value?.ids.includes(l.id)))
async function startGroup() {
  making.value = { ids: props.form.synonyms.map((l) => l.id), meaning: sharedMeaning(props.form.synonyms, props.texts) }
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
  makeGroup(props.form, chosen.value, making.value.meaning.trim())
  stopGroup()
}
</script>

<template>
  <div ref="root" class="synonyms">
    <fieldset v-if="making" class="group making">
      <legend class="visually-hidden">New synonym group</legend>
      <p class="about">Words in a group are all synonyms of each other. Which share a meaning with {{ ownName }}?</p>
      <div class="chips">
        <label v-for="l in form.synonyms" :key="l.id" class="choice"><input v-model="making.ids" type="checkbox" :value="l.id" /><strong>{{ name(l) }}</strong> <span class="quiet">{{ l.gloss }}</span></label>
      </div>
      <div class="chips">
        <input v-model="making.meaning" class="input input-sm meaning" maxlength="200" aria-label="Meaning they share" placeholder="meaning they share, e.g. window" autocomplete="off" @keydown.enter.prevent="finishGroup" @keydown.esc.stop.prevent="stopGroup" />
        <button type="button" class="add-chip" :disabled="!chosen.length" @click="finishGroup">Make group</button>
        <button type="button" class="add-chip" @click="stopGroup">Cancel</button>
      </div>
    </fieldset>

    <div v-else class="chips">
      <EditChip v-for="l in form.synonyms" :key="l.id" :name="l.headword" @remove="form.synonyms = form.synonyms.filter((x) => x.id !== l.id)"><strong>{{ name(l) }}</strong> {{ l.gloss }}</EditChip>
      <AddPicker label="Synonym" name="Add a synonym or join a synonym group" placeholder="spelling or meaning" :search="find" @pick="pick" />
      <button v-if="form.synonyms.length" type="button" class="add-chip start-group" title="For words that are all synonyms of each other" @click="startGroup">Make a group…</button>
    </div>

    <div v-for="g in form.synonym_groups" :key="g._key" class="group" role="group" :aria-label="`Synonym group ${g.meaning}`">
      <div class="group-head">
        <input v-model="g.meaning" class="input input-sm meaning" maxlength="200" aria-label="Meaning the group shares" title="The meaning they share; changes for every word in the group" placeholder="meaning they share" autocomplete="off" />
        <button type="button" class="add-chip" :title="g.id ? `Takes only ${ownName} out: the others stay together` : 'Back to single synonyms'" @click="leaveGroup(form, g)">{{ g.id ? 'Leave group' : 'Ungroup' }}</button>
      </div>
      <div class="chips">
        <EditChip v-for="l in g.entries" :key="l.id" :name="l.headword" :removable="g.added.includes(l.id)" @remove="removeFromGroup(form, g, l)"><strong>{{ name(l) }}</strong> {{ l.gloss }}</EditChip>
        <AddPicker label="Word" name="Add a word to this group" placeholder="spelling or meaning" :search="findFor(g)" @pick="(o) => addToGroup(form, g, o.entry)" />
      </div>
    </div>
  </div>
</template>

<style scoped>
.synonyms {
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
.group-head {
  display: flex;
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
</style>
