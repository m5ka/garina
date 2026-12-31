<script setup>
// The word list as a spreadsheet: a line for each word and a column for each thing known about it.
// A heading sorts by its column, and turns the order round; the button beside it opens the filters.
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { labelKind, period, tagById } from '../lib/store.js'
import { oderian, rasnas } from '../lib/settings.js'
import { affixType, superscript } from '../lib/format.js'
import { formLabels, grammarLines, moreForms, shownWord, standardWord } from '../lib/rows.js'
import { entryMatches } from '../lib/etymology.js'
import { sheetColumns } from '../lib/columns.js'
import AppIcon from './AppIcon.vue'
import GlossText from './GlossText.vue'
import PeriodTimeline from './PeriodTimeline.vue'

const props = defineProps({
  rows: { type: Array, required: true },
  route: { type: Function, required: true }, // id → where its entry is
  selected: { type: Number, default: null },
  sort: { type: String, default: '' }, // the one in effect, with - if turned round; '' = relevance
  filters: { type: Object, required: true },
  affixes: Boolean,
})
const emit = defineEmits(['open', 'at', 'sort', 'filter'])
const router = useRouter()

const columns = computed(() => sheetColumns({ affixes: props.affixes }))
const field = computed(() => props.sort.replace(/^-/, ''))
const down = computed(() => !props.sort.startsWith('-'))
const sorted = (c) => c.sorts.includes(field.value)
const filtered = (c) => c.params?.some((p) => props.filters[p])
const sortBy = (c) => emit('sort', sorted(c) && down.value ? `-${field.value}` : sorted(c) ? field.value : c.sorts[0])

const href = (r) => router.resolve(props.route(r.id)).href
// The word is a link; the rest of its line opens it too, as far as a click there means that.
function onClick(e, r, i) {
  const modified = e.metaKey || e.ctrlKey || e.shiftKey || e.altKey
  if (e.target.closest('a')) {
    if (modified) return // a new tab or window
    e.preventDefault()
  } else if (!getSelection().isCollapsed) return // text was selected, to copy it
  else if (modified) return void window.open(href(r), '_blank', 'noopener')
  emit('open', i)
}

// the etymology, its Oderian words in the chosen spelling
function etymology(r) {
  let out = ''
  let last = 0
  for (const m of entryMatches(r.etymology, r.etymology_words.map((headword) => ({ headword })))) {
    out += r.etymology.slice(last, m.start) + oderian(r.etymology.slice(m.start, m.end))
    last = m.end
  }
  return out + r.etymology.slice(last)
}
</script>

<template>
  <table class="word-sheet">
    <thead>
      <tr>
        <th v-for="c in columns" :key="c.key" scope="col" :class="[`c-${c.key}`, { sorted: sorted(c), filtered: filtered(c) }]" :aria-sort="sorted(c) ? (down ? 'ascending' : 'descending') : null">
          <span class="heading">
            <button type="button" class="by" :title="sorted(c) ? 'Turn the order round' : `Sort by ${c.label}`" @click="sortBy(c)">
              <span v-if="c.native" class="names"><span class="word-type">{{ oderian(c.native) }}</span> {{ c.label }}</span>
              <span v-else :aria-label="c.label" role="img">#</span>
              <AppIcon v-if="sorted(c)" :name="down ? 'ArrowDown' : 'ArrowUp'" :size="14" />
            </button>
            <button v-if="c.group" type="button" class="narrow" :title="filtered(c) ? 'Filtered. Change' : 'Filter'" :aria-label="`Filter by ${c.label}${filtered(c) ? ' (filtered)' : ''}`" @click="emit('filter', { group: c.group, param: c.param })">
              <AppIcon name="Filter" :size="14" />
            </button>
          </span>
        </th>
      </tr>
    </thead>
    <tbody>
      <tr v-for="(r, i) in rows" :key="r.id" :class="{ open: r.id === selected }" @click="onClick($event, r, i)">
        <td class="c-id mono">{{ r.id }}</td>
        <th scope="row" class="c-word">
          <a :href="href(r)" :data-row="i" @focus="emit('at', i)"><span class="word word-type" :title="standardWord(r)">{{ oderian(shownWord(r)) }}<sup v-if="r.homonym && !r.variety_forms.length">{{ superscript(r.homonym) }}</sup></span></a>
          <AppIcon v-if="r.needs_review" name="WarningAlt" class="review-icon" label="Needs review" />
          <span class="rasnas" aria-hidden="true">{{ rasnas(shownWord(r)) }}</span>
          <span v-if="moreForms(r)" class="also">also <span class="word-type">{{ moreForms(r) }}</span></span>
          <span v-for="m in r.inflected" :key="m.form" class="also inflected" :title="m.labels.join('; ')"><span class="word-type">{{ oderian(m.form) }}</span>: {{ formLabels(m) }}</span>
          <span v-if="r.kind === 'affix' && !affixes" class="tag">{{ affixType(r.headword) }}</span>
          <span v-for="v in r.varieties" :key="v.id" class="tag" :title="`Belongs to ${v.name}, a variety of Oderian`">{{ v.name }}</span>
        </th>
        <td class="c-grammar"><div v-for="l in grammarLines(r)" :key="l">{{ l }}</div></td>
        <td class="c-meaning">
          <ul>
            <li v-for="(g, gi) in r.glosses" :key="gi" :class="`period-${g.first_period}`">
              <span class="emoji" aria-hidden="true">{{ g.emoji }}</span>
              <span>
                <span v-for="v in g.varieties" :key="v.id" class="tag" :title="`Only in ${v.name}, a variety of Oderian`">{{ v.name }}</span>
                <span v-for="l in g.labels" :key="l" class="gloss-label" :class="`kind-${labelKind(l)}`">({{ l }}) </span>
                <GlossText :text="g.text" />
                <span v-if="g.first_period !== r.first_period" class="period-badge" :title="`This meaning is first attested in the ${period(g.first_period)?.name} period`"> {{ period(g.first_period)?.name }}</span>
              </span>
            </li>
          </ul>
        </td>
        <td class="c-etymology"><span class="clamp" :title="r.etymology.length > 60 ? etymology(r) : null">{{ etymology(r) }}</span></td>
        <td class="c-period"><PeriodTimeline :first="r.first_period" :last="r.last_period" /></td>
        <td class="c-tags"><div v-for="t in r.tags" :key="t"><span class="emoji" aria-hidden="true">{{ tagById(t)?.emoji }}</span> {{ tagById(t)?.name }}</div></td>
        <td class="c-date mono">{{ r.date_added || '' }}</td>
      </tr>
    </tbody>
  </table>
</template>

<style scoped>
.word-sheet {
  --rule: 1px solid var(--color-selected);
  width: 100%;
  min-width: 71rem; /* below this it scrolls sideways, and the word stays */
  table-layout: fixed;
  border-collapse: separate; /* (collapsed lines do not stick with their cells) */
  border-spacing: 0;
  font-size: 0.9375rem;
  line-height: 1.35;
}
th,
td {
  border-right: var(--rule);
  border-bottom: var(--rule);
  text-align: left;
  vertical-align: top;
  font-weight: 400;
  overflow-wrap: anywhere;
  &:last-child { border-right: 0; }
}
.c-id { width: 3.5rem; }
.c-word { width: clamp(11rem, 14cqi, 18rem); }
.c-grammar { width: 8rem; }
.c-etymology { width: clamp(11rem, 16cqi, 24rem); }
.c-period { width: 6.75rem; }
.c-tags { width: 8.75rem; }
.c-date { width: 6.5rem; }

/* --- headings --- */
thead th {
  position: sticky;
  top: 0;
  z-index: 2;
  padding: 0;
  background: var(--color-fill);
  overflow-wrap: normal;
}
.heading {
  display: flex;
  height: 2.875rem;
}
.by {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0 0.25rem 0 0.75rem;
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
  line-height: 1.2;
  text-align: left;
  white-space: nowrap;
  .word-type { display: block; color: var(--color-ink); font-size: 1.0625rem; }
  svg { flex: none; }
}
.sorted .by { color: var(--color-accent); font-weight: 700; }
.narrow {
  flex: none;
  display: grid;
  place-items: center;
  width: 1.75rem;
  color: var(--color-ink-soft);
}
.by,
.narrow {
  &:hover { background: var(--color-fill-strong); }
  &:focus-visible { outline-offset: -3px; }
}
.filtered .narrow { color: var(--color-accent); }
/* the way to a column's filters shows where the pointer or the keyboard is */
@media (hover: hover) {
  thead th:not(.filtered, :hover, :focus-within) .narrow { opacity: 0; }
}

/* --- words --- */
tbody {
  tr {
    --ground: var(--color-surface);
    cursor: pointer;
    scroll-margin-top: 3rem; /* the headings */
    &:hover { --ground: var(--color-fill); }
    &:focus-within,
    &.open { --ground: var(--color-fill-strong); }
  }
  th,
  td {
    padding: 0.4375rem 0.75rem;
    background: var(--ground);
  }
  /* the line is what has the focus, not only its word */
  a:focus-visible { outline: 0; }
  tr:has(a:focus-visible) > * {
    box-shadow: inset 0 2px var(--color-focus), inset 0 -2px var(--color-focus);
  }
}
.c-word {
  position: sticky;
  left: 0;
  z-index: 1;
}
thead .c-word { z-index: 3; }
a {
  color: inherit;
  text-decoration: none;
}
.word {
  font-size: 1.25rem;
  line-height: 1.2;
  sup { font-size: 0.7em; }
}
.rasnas,
.also {
  display: block;
  color: var(--color-ink-faint);
  font-size: 0.8125rem;
}
.also .word-type { font-size: 0.9375rem; }
.inflected { color: var(--color-ink-soft); }
.c-id,
.c-date,
.c-grammar,
.c-etymology,
.c-tags { color: var(--color-ink-soft); }
td.c-id { text-align: right; }
.c-meaning li {
  display: grid;
  grid-template-columns: 1.375rem minmax(0, 1fr);
}
.emoji { font-size: 0.875em; }
.clamp {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 4;
  overflow: hidden;
}
.tag {
  margin-right: 0.25rem;
  padding: 0 0.5rem;
  border-radius: 1rem;
  background: var(--color-fill-strong);
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
}
.review-icon {
  margin-left: 0.375rem;
  color: var(--color-warning);
  vertical-align: middle;
}
@media (max-width: 640px) {
  .c-word { width: 8.5rem; }
}
</style>
