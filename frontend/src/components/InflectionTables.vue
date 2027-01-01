<script>
import { ref } from 'vue'

// whether the visitor wants to see declensions: kept from word to word
const shown = ref(false)
</script>

<script setup>
// A word's declension or conjugation: a line saying it at a glance, which opens into the tables, one
// for each gender with forms of its own, or for each tense and mood of a verb. Of a verb's, one
// is open at a time.
import { computed, ref } from 'vue'
import { oderian } from '../lib/settings.js'
import { CASES, NUMBER_NAMES, cellText, genderName, numbersOf, principalParts, superlatives, firstForm, verbGroups } from '../lib/inflection.js'
import AppIcon from './AppIcon.vue'
import ConjugationTable from './ConjugationTable.vue'

const props = defineProps({ inflection: { type: Object, required: true } })
const parts = computed(() => principalParts(props.inflection))
const comparatives = computed(() => props.inflection.comparatives || [])
// a personal pronoun has a table without numbers, and one for a genitive that differs by gender
const personal = computed(() => props.inflection.personal && props.inflection.tables[0].numbers.both)
const genitives = computed(() => (personal.value ? props.inflection.tables.slice(1) : []))
const possessive = computed(() => props.inflection.possessive)
// (the only table of a noun needs no title: its gender is given with the word)
const titled = (tables) => tables.length > 1
const verb = computed(() => verbGroups(props.inflection.sections))
// one of a verb's tables is open at a time: the first, each time the conjugation is opened
const current = ref(verb.value[0]?.title)
function toggled(e) {
  if (e.target !== e.currentTarget) return
  shown.value = e.target.open
  if (!shown.value) current.value = verb.value[0]?.title
}
function toggledTable(e, { title }) {
  if (e.target.open) current.value = title
  else if (current.value === title) current.value = ''
}
const genders = computed(() => props.inflection.genders?.feminine && props.inflection.genders)
const groups = computed(() => verb.value.length || genders.value ? [] : [
  ...(personal.value ? [] : [{ key: 'word', tables: props.inflection.tables }]),
  ...(possessive.value ? [{ key: 'possessive', possessive: possessive.value, tables: possessive.value.tables }] : []),
  ...comparatives.value.map((c) => ({ key: c.form, comparative: c, tables: c.tables })),
])
</script>

<template>
  <details class="inflection-tables" :open="shown" @toggle="toggled">
    <summary>
      <AppIcon name="ChevronRight" class="chevron" />
      <span class="title">{{ verb.length ? 'Conjugation' : 'Declension' }}</span>
      <span class="parts">
        <span v-for="p in parts" :key="p.label"><i>{{ p.label }}</i> <span class="word-type">{{ oderian(p.form) }}</span></span>
        <span v-if="comparatives.length"><i>comp.</i> <span class="word-type">{{ comparatives.map((c) => oderian(c.form)).join(' / ') }}</span></span>
      </span>
    </summary>
    <table v-if="genders" class="genders">
      <thead><tr><th v-for="(_, g) in genders" :key="g" scope="col">{{ g[0].toUpperCase() + g.slice(1) }}</th></tr></thead>
      <tbody><tr><td v-for="(forms, g) in genders" :key="g" class="word-type">{{ oderian(cellText(forms)) }}</td></tr></tbody>
    </table>
    <details v-for="g in verb" :key="g.title" class="group" :open="current === g.title" @toggle="(e) => toggledTable(e, g)">
      <summary>
        <span class="title">{{ g.title }}</span> <span class="word-type first">{{ oderian(firstForm(g)) }}</span>
        <AppIcon name="ChevronRight" class="chevron" />
      </summary>
      <ConjugationTable :group="g" :spell="oderian" />
    </details>
    <template v-if="personal">
      <div class="group">
        <table>
          <caption class="visually-hidden">Declension</caption>
          <tbody>
            <tr v-for="c in CASES.filter((c) => personal[c])" :key="c">
              <th scope="row"><abbr :title="c">{{ c.slice(0, 3) }}.</abbr></th>
              <td class="word-type">{{ oderian(cellText(personal[c])) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <details v-if="genitives.length" class="group">
        <summary>
          <span class="title">Genitive pronoun</span> <span class="word-type">{{ genitives.map((t) => oderian(cellText(t.numbers.both.genitive))).join(' / ') }}</span>
          <AppIcon name="ChevronRight" class="chevron" />
        </summary>
        <table>
          <thead><tr><th v-for="t in genitives" :key="t.gender" scope="col">{{ genderName(t.gender)[0].toUpperCase() + genderName(t.gender).slice(1) }}</th></tr></thead>
          <tbody><tr><td v-for="t in genitives" :key="t.gender" class="word-type">{{ oderian(cellText(t.numbers.both.genitive)) }}</td></tr></tbody>
        </table>
      </details>
    </template>
    <component :is="g.comparative || g.possessive ? 'details' : 'div'" v-for="g in groups" :key="g.key" class="group">
      <summary v-if="g.possessive">
        <span class="title">Possessive pronoun</span> <span class="word-type">{{ oderian(g.possessive.form) }}</span>
        <AppIcon name="ChevronRight" class="chevron" />
      </summary>
      <summary v-if="g.comparative">
        <span class="title">Comparative</span> <span class="word-type">{{ oderian(g.comparative.form) }}</span>
        <AppIcon name="ChevronRight" class="chevron" />
      </summary>
      <p v-if="g.comparative" class="superlative">
        Superlative:
        <template v-for="(s, i) in superlatives(g.comparative)" :key="s"><template v-if="i">, </template><span class="word-type">{{ oderian(s) }}</span></template>
      </p>
      <div class="tables">
        <table v-for="t in g.tables" :key="t.gender">
          <caption :class="{ 'visually-hidden': !titled(g.tables) }">{{ genderName(t.gender) || 'Declension' }}</caption>
          <thead>
            <tr>
              <td></td>
              <th v-for="n in numbersOf(t)" :key="n" scope="col">{{ NUMBER_NAMES[n] }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in CASES" :key="c">
              <th scope="row"><abbr :title="c">{{ c.slice(0, 3) }}.</abbr></th>
              <td v-for="n in numbersOf(t)" :key="n" class="word-type">{{ oderian(cellText(t.numbers[n][c])) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </component>
  </details>
</template>

<style scoped>
.inflection-tables {
  margin-top: 0.75rem;
}
summary {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 0.5rem;
  width: fit-content;
  padding-block: 0.25rem;
  cursor: pointer;
  list-style: none;
  &::-webkit-details-marker { display: none; }
  &:hover .title { text-decoration: underline; }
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
.title {
  color: var(--color-link);
}
.parts {
  display: inline-flex;
  flex-wrap: wrap;
  gap: 0 0.75rem;
  color: var(--color-ink-soft);
  i { font-style: italic; font-size: 0.875rem; }
}
details[open] > summary > .parts,
details[open] > summary > .first {
  display: none;
}
/* the parts within: quieter than the line that opens it all, as bars with the arrow at the end */
.group > summary {
  width: 100%;
  max-width: 28rem;
  padding: 0.375rem 0.5rem;
  border-radius: 0.375rem;
  background: color-mix(in srgb, var(--color-line) 35%, transparent);
  .title {
    color: var(--color-ink);
    font-weight: 700;
    font-size: 0.9375rem;
  }
  .chevron { margin-left: auto; }
  &:hover { background: color-mix(in srgb, var(--color-line) 65%, transparent); }
  &:hover .title { text-decoration: none; }
}
summary + .group {
  margin-top: 0.25rem;
}
.group + .group {
  margin-top: 0.5rem;
}
/* room around a table that is open, but none to waste between closed bars */
div.group + .group {
  margin-top: 1rem;
}
details.group[open] {
  > summary { margin-bottom: 0.5rem; }
  + .group { margin-top: 1.5rem; }
}
.superlative {
  margin: 0.125rem 0 0.5rem;
  color: var(--color-ink-soft);
  .word-type { color: var(--color-ink); }
}
/* side by side where there is room */
.tables {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 15rem), 1fr));
  gap: 1.5rem 2rem;
  max-width: 48rem;
}
table {
  width: 100%;
  max-width: 28rem; /* as wide as the bars */
  border-collapse: collapse;
  align-self: start;
}
caption {
  padding: 0.25rem 0.5rem;
  text-align: left;
  font-weight: 700;
  font-size: 0.9375rem;
  &::first-letter { text-transform: uppercase; }
}
th,
td {
  padding: 0.4375rem 0.5rem;
  text-align: left;
  border-top: 1px solid var(--color-line);
  overflow-wrap: anywhere;
}
thead th,
thead td {
  border-top: 0;
}
th {
  font-weight: 400;
  font-size: 0.875rem;
  color: var(--color-ink-soft);
}
tbody th {
  width: 3rem;
  font-style: italic;
  abbr { text-decoration: none; }
}
td {
  font-size: 1.0625rem;
}
</style>
