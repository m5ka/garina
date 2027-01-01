<script setup>
// A part of speech's declension or conjugation in the editor: a line that says how it comes out,
// worked out by the server as one types, and opens into what can be irregular about it.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { CASES, GENDERS, NUMBER_NAMES, STEMS, VERB, cellKey, cellText, editableSections, editableTables, genderName, irregularToPayload, isPersonal, numbersOf, otherGenders, personalCell, presentGiven, principalParts, setPersonalCell, stemParts, verbGroups } from '../lib/inflection.js'
import AppDropdown from './AppDropdown.vue'
import AppIcon from './AppIcon.vue'
import ConjugationTable from './ConjugationTable.vue'

const props = defineProps({
  p: { type: Object, required: true },
  kind: { type: String, default: 'word' },
  headword: { type: String, default: '' },
  derivedFrom: { type: Array, default: () => [] },
  inflects: Boolean, // if not, there is only an old note to read
  named: Boolean, // say which part of speech it is of
})
const isVerb = computed(() => props.p.pos === 'verb')
const isNumeral = computed(() => props.p.pos === 'numeral')
const personal = computed(() => !isAffix.value && isPersonal(props.p))
const isAffix = computed(() => props.kind === 'affix')

const NUMBER_OPTIONS = [{ value: '', label: 'both' }, { value: 'plural', label: 'plural only' }, { value: 'singular', label: 'singular only' }]
const preview = ref(null)
const failed = ref(false)
const editing = ref(false)
const isOpen = ref(false)
const split = ref([]) // genders whose plural is being made different from the singular

const asked = computed(() => JSON.stringify({
  headword: props.headword.trim(), pos: props.p.pos, gender: props.p.gender, stem: props.p.stem, number: props.p.number,
  irregular: irregularToPayload(props.p.irregular),
  ...(isVerb.value && { transitivity: props.p.transitivity, stative_past: props.p.stative_past, derived_from: props.derivedFrom }),
}))
let timer
let running
async function look() {
  running?.abort()
  const mine = running = new AbortController()
  const body = JSON.parse(asked.value)
  if (!body.headword || isAffix.value || !props.inflects) {
    preview.value = null
    return
  }
  try {
    const found = await api.post('/inflection/preview', body, { signal: mine.signal })
    if (mine !== running) return
    preview.value = found
    failed.value = false
  } catch {
    if (mine === running) failed.value = true
  }
}
watch(() => [asked.value, props.inflects], () => {
  clearTimeout(timer)
  timer = setTimeout(look, 250)
})
look()
onBeforeUnmount(() => {
  clearTimeout(timer)
  running?.abort()
})

const values = computed(() => props.p.irregular)
const stems = computed(() => Object.fromEntries(STEMS.map((k) => [k, values.value[k].trim() || (!isVerb.value && preview.value?.automatic[k])])))
const parts = computed(() => {
  const inflection = preview.value?.inflection
  const special = stemParts(stems.value, props.headword, inflection || {}, irregularToPayload(props.p.irregular))
  return [...special.map((s) => ({ ...s, inFields: isVerb.value && !!inflection })), ...(inflection ? principalParts(inflection) : []).filter((f) => f.label !== 'part.' || isOpen.value || !special.some((s) => s.label === 'past participle'))]
})
// A word that doesn't look like its stem type (qi, an i-stem) can be declined if its stem is given. Once
// asked for, the field stays, so that it doesn't go away while one types in it.
const lacksTable = computed(() => !isVerb.value && !isNumeral.value && !personal.value && !!preview.value?.review)
const stemAsked = ref(false)
watch(lacksTable, (lacks) => { if (lacks) stemAsked.value = true })
const showStems = computed(() => isAffix.value || stemAsked.value || props.p.stem === 'cons stem' || editing.value || !!values.value.stem || !!values.value.plural_stem)
const tables = computed(() => editableTables(preview.value?.regular, values.value, props.p, split.value))
const verbTables = computed(() => (isVerb.value ? verbGroups(editableSections(preview.value?.regular, props.p)) : []))
function setCell(gender, number, c, text) {
  const key = cellKey(gender, number, c)
  if (text.trim()) values.value.forms[key] = text
  else delete values.value.forms[key]
}
// genders declined in their own way
const others = computed(() => (isAffix.value || isVerb.value || isNumeral.value ? [] : otherGenders(props.p)))
const othersGiven = computed(() => others.value.some((g) => Object.values(values.value.by_gender[g]).some((v) => v.trim())))
const othersAsked = ref(false)
const showOthers = computed(() => others.value.length > 0 && (othersAsked.value || othersGiven.value))
const ENDING_OPTIONS = {
  feminine: [['', 'regular'], ['a-stem', 'a-stem (-ā)'], ['i-stem', 'i-stem (-ī)'], ['u-stem', 'u-stem (-ū)'], ['cons stem', 'consonant stem']],
  neuter: [['', 'regular'], ['a-stem', 'a-stem (-am)'], ['i-stem', 'i-stem (-i)'], ['u-stem', 'u-stem (-u)'], ['cons stem', 'consonant stem']],
}
const endingOptions = (g) => ENDING_OPTIONS[g].map(([value, label]) => ({ value, label }))
const cellCount = computed(() => Object.keys(values.value.forms).length)
const regularComparative = computed(() => preview.value?.regular?.comparatives?.[0]?.form || '')
const VERB_STEMS = [
  { title: 'Stems', fields: [['stem', 'Main', 'regular'], ['plural_stem', 'Plural', 'the same']] },
  { title: 'Mood stems', fields: [['intentional_stem', 'Intentional', 'regular'], ['optative_stem', 'Optative', 'regular']] },
  { title: 'Participle stems', fields: [['present_participle_stem', 'Present', 'regular'], ['past_participle_stem', 'Past', 'regular']] },
]
const id = (name) => `p-${name}-${props.p._key}`
</script>

<template>
  <p v-if="!inflects" class="help"><strong v-if="named">{{ p.pos || 'unknown' }}: </strong>Old note, no longer used: <span class="old">{{ p.inflection_notes }}</span></p>
  <details v-else class="declension" @toggle.self="isOpen = $event.target.open">
    <summary>
      <AppIcon name="ChevronRight" class="chevron" />
      <strong v-if="named">{{ p.pos || 'unknown' }}</strong>
      <span class="parts" aria-live="polite">
        <span v-for="s in parts" :key="s.label" :class="{ 'in-fields': s.inFields }"><i>{{ s.label }}</i> <span class="word-type">{{ s.form }}</span></span>
        <span v-if="failed">can’t be shown at the moment; worked out when you save</span>
        <span v-else-if="isNumeral && preview?.withheld">one form for every gender</span>
        <span v-else-if="preview?.withheld" class="warning">No table: {{ preview.withheld }}</span>
        <span v-else-if="preview?.warning" class="warning">{{ preview.warning }}</span>
        <span v-else-if="!parts.length">irregular forms</span>
      </span>
    </summary>
    <div class="body">
      <div v-if="isNumeral" class="fields">
        <div v-for="g in ['masculine', 'feminine', 'neuter']" :key="g">
          <label class="label" :for="id(g)">{{ g[0].toUpperCase() + g.slice(1) }}</label>
          <input :id="id(g)" class="input word-type" :value="values.forms[cellKey(GENDERS, g, '')] || ''" :placeholder="headword" @input="(e) => setCell(GENDERS, g, '', e.target.value)" />
        </div>
      </div>
      <div v-else-if="isVerb" class="groups">
        <fieldset v-for="g in VERB_STEMS" :key="g.title">
          <legend>{{ g.title }}</legend>
          <div v-for="[key, label, none] in g.fields" :key="key">
            <label class="label" :for="id(key)">{{ label }}</label>
            <input :id="id(key)" v-model="values[key]" class="input word-type" :class="{ english: !preview?.automatic[key] }" :placeholder="preview?.automatic[key] || none" />
          </div>
        </fieldset>
        <fieldset>
          <legend>Stative past</legend>
          <label class="tick">
            <input v-model="p.stative_past" type="checkbox" />
            <span>Has one <span class="quiet">like <span class="word-type">saqa</span></span></span>
          </label>
          <div v-if="p.stative_past">
            <label class="label" :for="id('past_stem')">Stem</label>
            <input :id="id('past_stem')" v-model="values.past_stem" class="input word-type" :class="{ english: !preview?.automatic.past_stem }" :placeholder="preview?.automatic.past_stem || 'the same'" />
          </div>
        </fieldset>
      </div>
      <div v-else-if="personal" class="fields">
        <div>
          <label class="label" :for="id('possessive')">Possessive determiner</label>
          <input :id="id('possessive')" v-model="values.possessive" class="input word-type english" placeholder="none" />
        </div>
        <div v-if="values.possessive.trim()">
          <label class="label" :for="id('possessive-stem')">Its stem</label>
          <input :id="id('possessive-stem')" v-model="values.possessive_stem" class="input word-type english" placeholder="regular" />
        </div>
      </div>
      <div v-else class="fields">
        <template v-if="showStems">
          <div>
            <label class="label" :for="id('stem')">Irregular stem</label>
            <input :id="id('stem')" v-model="values.stem" class="input word-type" :class="{ english: !preview?.automatic.stem }" :placeholder="preview?.automatic.stem || 'regular'" />
          </div>
          <div>
            <label class="label" :for="id('plural')">Stem in the plural</label>
            <input :id="id('plural')" v-model="values.plural_stem" class="input word-type" :class="{ english: !preview?.automatic.plural_stem }" :placeholder="preview?.automatic.plural_stem || 'the same'" />
          </div>
        </template>
        <AppDropdown v-if="!isAffix" :id="id('number')" v-model="p.number" label="Number" :options="NUMBER_OPTIONS" title="Is the word only used in the plural, like esanes? Then write the word itself in the plural." />
        <div v-if="p.pos === 'adjective' && !isAffix">
          <label class="label" :for="id('comparative')">Comparative (– if none)</label>
          <input :id="id('comparative')" v-model="values.comparatives" class="input word-type" :placeholder="regularComparative" />
        </div>
      </div>
      <p v-if="lacksTable && !values.stem.trim()" class="help">If only the word itself is irregular, give its stem, without the ending: <span class="word-type">q</span> for the i-stem <span class="word-type">qi</span>. The other forms are made from that.</p>
      <div v-if="showOthers" class="groups">
        <fieldset v-for="g in others" :key="g" class="own">
          <legend>{{ g[0].toUpperCase() + g.slice(1) }}</legend>
          <AppDropdown :id="id(`${g}-endings`)" v-model="values.by_gender[g].stem_type" label="Endings" :options="endingOptions(g)" />
          <div>
            <label class="label" :for="id(`${g}-stem`)">Stem</label>
            <input :id="id(`${g}-stem`)" v-model="values.by_gender[g].stem" class="input word-type english" placeholder="the same" />
          </div>
          <div>
            <label class="label" :for="id(`${g}-plural`)">Plural stem</label>
            <input :id="id(`${g}-plural`)" v-model="values.by_gender[g].plural_stem" class="input word-type english" placeholder="the same" />
          </div>
        </fieldset>
      </div>
      <p v-if="preview?.like" class="help">Irregular in the same way as <span class="word-type">{{ preview.like }}</span>, which its etymology says it is formed from.</p>
      <p v-if="p.inflection_notes" class="help">Old note, no longer used: <span class="old">{{ p.inflection_notes }}</span></p>

      <template v-if="editing">
        <p v-if="personal" class="help">Fill in every case. The neuter genitive is only needed if it differs from the masculine and feminine. Separate several forms with commas; – means there is none.</p>
        <p v-else class="help">Fill in only what is irregular. Separate several forms with commas; – means there is none.<template v-if="preview && !preview.regular">{{ isVerb ? (presentGiven(values) ? '' : ' This verb can’t be conjugated by rule, so every form of the present is needed.') : ' This word can’t be declined by rule, so every form is needed.' }}</template></p>
        <div v-if="isVerb" class="tables">
          <section v-for="g in verbTables" :key="g.title">
            <h4>{{ g.title }}</h4>
            <ConjugationTable v-slot="{ cell }" :group="g">
              <input
                class="input input-sm word-type"
                :aria-label="`${g.title}: ${cell.section.replace('_', ' ')}, ${cell.person.replace('_', ' ')}`"
                :value="values.forms[cellKey(VERB, cell.section, cell.person)] || ''"
                :placeholder="cell.forms ? cellText(cell.forms) : ''"
                @input="(e) => setCell(VERB, cell.section, cell.person, e.target.value)"
              />
            </ConjugationTable>
          </section>
        </div>
        <div v-else-if="personal" class="fields">
          <template v-for="c in CASES" :key="c">
            <div>
              <label class="label" :for="id(c)">{{ c[0].toUpperCase() + c.slice(1) }}</label>
              <input :id="id(c)" class="input word-type" :value="personalCell(values.forms, c)" @input="(e) => setPersonalCell(values.forms, c, e.target.value)" />
            </div>
            <div v-if="c === 'genitive'">
              <label class="label" :for="id('genitive-neuter')">Genitive, neuter</label>
              <input :id="id('genitive-neuter')" class="input word-type" :value="values.forms[cellKey('neuter', 'both', c)] || ''" :placeholder="personalCell(values.forms, c)" @input="(e) => setCell('neuter', 'both', c, e.target.value)" />
            </div>
          </template>
        </div>
        <div v-else class="tables">
          <table v-for="t in tables" :key="t.gender">
            <caption :class="{ 'visually-hidden': tables.length === 1 }">{{ genderName(t.gender) || 'Forms' }}</caption>
            <thead>
              <tr>
                <td></td>
                <th v-for="n in numbersOf(t)" :key="n" scope="col">
                  {{ NUMBER_NAMES[n] }}
                  <button v-if="n === 'both'" type="button" class="btn-link" @click="split.push(t.gender)">Different plural</button>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="c in CASES" :key="c">
                <th scope="row"><abbr :title="c">{{ c.slice(0, 3) }}.</abbr></th>
                <td v-for="n in numbersOf(t)" :key="n">
                  <input
                    class="input input-sm word-type"
                    :aria-label="`${genderName(t.gender)} ${c}, ${NUMBER_NAMES[n].toLowerCase()}`.trim()"
                    :value="values.forms[cellKey(t.gender, n, c)] || ''"
                    :placeholder="t.numbers[n][c] ? cellText(t.numbers[n][c]) : ''"
                    @input="(e) => setCell(t.gender, n, c, e.target.value)"
                  />
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </template>
      <div v-if="!isAffix && !isNumeral" class="actions">
        <button type="button" class="add-chip" :aria-expanded="editing" @click="editing = !editing">{{ editing ? 'Hide the forms' : cellCount ? `All forms (${cellCount} irregular)` : 'All forms' }}</button>
        <button v-if="others.length && !othersGiven" type="button" class="add-chip" :aria-expanded="showOthers" @click="othersAsked = !othersAsked">{{ showOthers ? 'Hide the stems by gender' : 'Stems by gender' }}</button>
        <button v-if="cellCount" type="button" class="add-chip" @click="values.forms = {}">Clear the irregular ones</button>
      </div>
    </div>
  </details>
</template>

<style scoped>
.declension {
  min-width: 0;
}
summary {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  padding-block: 0.25rem;
  cursor: pointer;
  list-style: none;
  &::-webkit-details-marker { display: none; }
}
.chevron {
  align-self: center;
  flex: none;
  width: 1rem;
  height: 1rem;
  color: var(--color-ink-soft);
  transition: transform 110ms;
}
details[open] > summary > .chevron {
  transform: rotate(90deg);
}
details[open] > summary .in-fields {
  display: none; /* the fields below say it */
}
.parts {
  display: flex;
  flex-wrap: wrap;
  gap: 0 0.875rem;
  color: var(--color-ink-soft);
  i { font-style: italic; font-size: 0.875rem; }
  .word-type { color: var(--color-ink); }
}
.body {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding: 0.5rem 0 0.25rem;
}
.old {
  font-family: var(--font-data);
  white-space: pre-line;
}
.fields {
  display: flex;
  flex-wrap: wrap;
  gap: 0.75rem 1rem;
  > * { flex: 1 1 9rem; min-width: 0; max-width: 16rem; }
}
.groups {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, max(16rem, 34%)), 1fr)); /* two by two, or one below another */
  gap: 1rem 2rem;
}
fieldset {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0 0.75rem;
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
.own {
  grid-column: 1 / -1; /* three fields need the width */
  grid-template-columns: repeat(3, minmax(0, 1fr));
  max-width: 40rem;
}
legend {
  padding: 0 0 0.25rem;
  font-weight: 700;
  font-size: 0.875rem;
}
.word-type {
  font-size: 1.0625rem;
}
.input::placeholder {
  color: var(--color-ink-faint);
}
.english::placeholder {
  font-family: var(--font-text);
  font-weight: 400;
  font-size: 0.875rem;
}
.tick {
  display: flex;
  align-items: center;
  align-self: end;
  gap: 0.5rem;
  min-height: 2.5rem;
  line-height: 1.2;
}
.quiet {
  display: block;
  font-size: 0.8125rem;
  .word-type { font-size: inherit; }
  color: var(--color-ink-soft);
}
.tables section {
  min-width: 0;
  overflow-x: auto;
  table { min-width: 21rem; }
  :deep(td) { padding-inline: 0.125rem; }
  .input { padding-inline: 0.625rem; }
}
h4 {
  margin: 0;
  font-weight: 700;
  font-size: 0.875rem;
}
.help {
  margin: 0;
}
.warning {
  color: var(--color-ink);
  &::before { content: '⚠ '; color: var(--color-warning); }
}
.tables {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 17rem), 1fr));
  gap: 0.75rem 1.25rem;
}
table {
  width: 100%;
  max-width: 28rem;
  align-self: start;
  table-layout: fixed;
}
caption {
  text-align: left;
  font-weight: 700;
  font-size: 0.875rem;
  &::first-letter { text-transform: uppercase; }
}
th,
td {
  padding: 0.125rem 0.25rem 0.125rem 0;
  text-align: left;
}
th {
  font-weight: 400;
  font-size: 0.8125rem;
  color: var(--color-ink-soft);
}
thead td,
tbody th {
  width: 2.5rem;
  font-style: italic;
  abbr { text-decoration: none; }
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.375rem;
}
@container editor (max-width: 40rem) {
  summary { min-height: 2.5rem; align-items: center; }
  .fields { gap: 0.75rem 0.5rem; }
  .fields > * { flex-basis: 7rem; max-width: none; }
  .own { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem; }
  .own > .app-dropdown { grid-column: 1 / -1; }
  table { max-width: none; }
  /* the tables of verbs fit without scrolling sideways */
  .tables section table { min-width: 0; }
  .tables section .input { padding-inline: 0.5rem; }
}
</style>
