<script setup>
import { setTitle } from '../lib/title.js'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, tagById, labelKind, period } from '../lib/store.js'
import { oderian, rasnas, respelled } from '../lib/settings.js'
import { affixType, formatDate, genderAbbr, posAbbr, superscript, transAbbr } from '../lib/format.js'
import CdsIcon from '../components/CdsIcon.vue'
import PeriodTimeline from '../components/PeriodTimeline.vue'
import GlossText from '../components/GlossText.vue'
import EntryDetail from '../components/EntryDetail.vue'
// editing happens in the side pane, so the list keeps its place (on narrow screens the pane
// takes the whole width)
const EntryEditor = defineAsyncComponent(() => import('./EntryEditor.vue'))
import ColumnMenu from '../components/ColumnMenu.vue'
import FilterPanel from '../components/FilterPanel.vue'
import SortMenu from '../components/SortMenu.vue'
import {
  BOOLEAN_PARAMS, DEFAULT_SORT, FILTER_PARAMS, columns, describeFilter, filterGroups, sectionParams, sortOptions,
} from '../lib/columns.js'

const route = useRoute()
const router = useRouter()

const PAGE = 100
const rows = ref([])
const count = ref(0)
const loading = ref(false)
const failed = ref('')
const searchInput = ref(null)
const sentinel = ref(null)
const gridScroller = ref(null)
let requestSeq = 0

// Filters and sort live in the URL so that views can be shared and survive reloads.
// Every column header opens a menu that writes to the same query parameters.
const filters = reactive({ q: '', sort: '', kind: '' })
const searchText = ref('')

function readQuery() {
  const q = route.query
  filters.q = q.q || ''
  filters.kind = q.kind === 'affix' ? 'affix' : '' // which sheet: words or derivations
  filters.sort = q.sort && q.sort !== DEFAULT_SORT ? String(q.sort) : ''
  for (const k of FILTER_PARAMS) filters[k] = q[k] ? String(q[k]) : ''
  if (!filters.variety) filters.variety_only = ''
  searchText.value = filters.q
}

function writeQuery(patch) {
  const next = { ...route.query, ...patch }
  for (const k of Object.keys(next)) if (next[k] === '' || next[k] == null || next[k] === false) delete next[k]
  if (!next.variety) delete next.variety_only
  if (next.sort === DEFAULT_SORT) delete next.sort
  router.replace({ name: route.name, params: route.params, query: next })
}

// words are found by the spelling they are shown in, too
const respelledSearch = computed(() => respelled.value && !!(filters.q || filters.starts || filters.ends || filters.contains))
const filterKey = computed(() => JSON.stringify([filters, respelledSearch.value]))

function listParams() {
  const params = { q: filters.q, kind: filters.kind || 'word', sort: filters.sort, respelled: respelledSearch.value }
  for (const k of FILTER_PARAMS) {
    if (filters[k]) params[k] = BOOLEAN_PARAMS.has(k) ? 'true' : filters[k]
  }
  return params
}

async function load(reset) {
  const seq = ++requestSeq
  loading.value = true
  failed.value = ''
  try {
    const page = await api.get('/entries', { ...listParams(), offset: reset ? 0 : rows.value.length, limit: PAGE })
    if (seq !== requestSeq) return
    rows.value = reset ? page.items : rows.value.concat(page.items)
    count.value = page.count
    if (reset && gridScroller.value) gridScroller.value.scrollTop = 0
  } catch (e) {
    if (seq === requestSeq) failed.value = e.message
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

watch(() => route.query, readQuery, { immediate: true })
watch(filterKey, () => load(true), { immediate: true })
watch(() => store.session.editor, () => load(true))

// An entry was saved or deleted (in the pane): fetch the rows shown again, keeping the scroll.
async function refresh() {
  const seq = ++requestSeq
  const params = listParams()
  const want = Math.max(rows.value.length, PAGE)
  try {
    let items = []
    let total = 0
    while (items.length < want) {
      const page = await api.get('/entries', { ...params, offset: items.length, limit: Math.min(200, want - items.length) })
      if (seq !== requestSeq) return
      items = items.concat(page.items)
      total = page.count
      if (!page.items.length) break
    }
    rows.value = items
    count.value = total
  } catch { /* the next scroll or filter loads again */ }
}
watch(() => store.listVersion, refresh)

function clearSearch() {
  clearTimeout(debounce)
  searchText.value = ''
  writeQuery({ q: '' })
  searchInput.value?.focus()
}
// Esc in the search box: the first press clears the search (and the list with it, at once),
// the next leaves the box. Instead of the browser's own clearing of a search field.
function onSearchEscape(e) {
  e.preventDefault()
  if (searchText.value || filters.q) clearSearch()
  else searchInput.value?.blur()
}

let debounce
watch(searchText, (v) => {
  clearTimeout(debounce)
  debounce = setTimeout(() => {
    if (v !== filters.q) writeQuery({ q: v })
  }, 220)
})

// Infinite scroll
let observer
onMounted(() => {
  observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting && !loading.value && rows.value.length < count.value) load(false)
  }, { root: gridScroller.value, rootMargin: '400px' })
  if (sentinel.value) observer.observe(sentinel.value)
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('keydown', onKey)
})

// Selection & keyboard navigation, spreadsheet style.
const selectedId = computed(() => (route.params.id ? Number(route.params.id) : null))
const editing = computed(() => route.name === 'edit' || route.name === 'new')
const activeIndex = ref(-1)
watch([selectedId, rows], () => {
  const i = rows.value.findIndex((r) => r.id === selectedId.value)
  if (i >= 0) activeIndex.value = i
})

function open(row) {
  router.push({ name: 'entry', params: { id: row.id }, query: route.query })
}

// The pane's own back/forward: entries reached through links inside the pane. Opening the pane,
// or picking an entry from the list, starts a new history.
const paneHistory = ref([])
const paneIndex = ref(-1)
const paneNames = ref({}) // id → headword, for the buttons' tooltips
let paneLinkAt = 0 // when a link inside the pane was last clicked
let paneStep = 0 // a back (-1) or forward (+1) under way
function onPaneClick(e) {
  const a = e.target.closest?.('a[href]')
  if (a && !a.target) paneLinkAt = Date.now()
}
watch(selectedId, (id, prev) => {
  const step = paneStep
  const fromLink = Date.now() - paneLinkAt < 2000
  paneStep = 0
  paneLinkAt = 0
  const h = paneHistory.value
  const i = paneIndex.value
  if (!id) {
    paneHistory.value = []
    paneIndex.value = -1
  } else if (step && h[i + step] === id) {
    paneIndex.value = i + step
  } else if (prev && h[i] === id) {
    // same entry, e.g. after a reload
  } else if (prev && fromLink) {
    paneHistory.value = [...h.slice(0, i + 1), id]
    paneIndex.value = i + 1
  } else if (prev && h[i - 1] === id) {
    paneIndex.value = i - 1 // the browser's back button
  } else if (prev && h[i + 1] === id) {
    paneIndex.value = i + 1 // … and forward button
  } else {
    paneHistory.value = [id]
    paneIndex.value = 0
  }
}, { immediate: true })
const paneBack = computed(() => paneHistory.value[paneIndex.value - 1] ?? null)
const paneForward = computed(() => paneHistory.value[paneIndex.value + 1] ?? null)
function paneGo(step) {
  const id = paneHistory.value[paneIndex.value + step]
  if (!id) return
  paneStep = step
  router.push({ name: 'entry', params: { id }, query: route.query })
}
function closePanel() {
  router.push({ name: 'lexicon', query: route.query })
}

function onKey(e) {
  if (e.defaultPrevented) return // handled where it happened (Esc in the search box)
  if (e.target.closest?.('.filter-panel, .sort-menu, .dd-menu')) return
  const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
  if (e.key === '/' && !typing) {
    e.preventDefault()
    searchInput.value?.focus()
    return
  }
  if (openColumn.value) return
  if (editing.value) return // keys belong to the form (leaving it is the editor's Cancel)
  if (e.key === 'Escape') {
    if (typing && document.activeElement === searchInput.value) {
      searchInput.value.blur()
    } else if (selectedId.value && !store.signInOpen) {
      closePanel()
    }
    return
  }
  if (typing && document.activeElement !== searchInput.value) return
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const next = Math.min(rows.value.length - 1, Math.max(0, activeIndex.value + (e.key === 'ArrowDown' ? 1 : -1)))
    activeIndex.value = next
    if (selectedId.value) open(rows.value[next])
    nextTick(() => document.querySelector(`[data-row="${next}"]`)?.scrollIntoView({ block: 'nearest' }))
  } else if (e.key === 'Enter' && activeIndex.value >= 0 && rows.value[activeIndex.value]) {
    e.preventDefault()
    open(rows.value[activeIndex.value])
  }
}

const periods = computed(() => store.meta.periods)
const activeRow = computed(() => rows.value[activeIndex.value])
const nameBox = computed(() => (activeRow.value ? `#${activeRow.value.id}` : '—'))

function grammar(p) {
  return [genderAbbr(p.gender), transAbbr(p.transitivity)].filter(Boolean).join(' ')
}
const stemLabel = (s) => (s === 'cons stem' ? 'cons. stem' : s || '')
// one line per part of speech, as a dictionary has it: “n. m · a-stem”, “v. tr.”, “adj.”
function grammarLines(r) {
  const lines = r.parts_of_speech.map((p) => ({
    pos: r.kind === 'affix' ? (p.pos ? posAbbr(p.pos) : '') : posAbbr(p.pos),
    rest: [grammar(p), stemLabel(p.stem)].filter(Boolean).join(' · '),
  })).filter((l) => l.pos || l.rest)
  if (!lines.length && r.kind === 'affix') lines.push({ pos: affixType(r.headword), rest: '' })
  const seen = new Set()
  return lines.filter((l) => !seen.has(l.pos + '|' + l.rest) && seen.add(l.pos + '|' + l.rest))
}

// --- column headers: sort & filter menus
const affixSheet = computed(() => filters.kind === 'affix')
const listOptions = computed(() => ({ affixes: affixSheet.value, editor: store.session.editor }))
const COLUMNS = computed(() => columns(store.meta, listOptions.value))
const GROUPS = computed(() => filterGroups(store.meta, listOptions.value))
const SORTS = computed(() => sortOptions(listOptions.value))
const DATA_COLUMNS = computed(() => COLUMNS.value.filter((c) => c.key !== 'id'))
const ID_COLUMN = computed(() => COLUMNS.value.find((c) => c.key === 'id'))
const LETTERS = 'ABCDEFGHIJ'

const openColumn = ref(null)
const headerButtons = {}
const menuAnchor = computed(() => (openColumn.value ? headerButtons[openColumn.value.key] : null))

function toggleMenu(c) {
  openColumn.value = openColumn.value?.key === c.key ? null : c
}
function closeMenu(refocus) {
  const key = openColumn.value?.key
  openColumn.value = null
  if (refocus && key) nextTick(() => headerButtons[key]?.focus())
}
function sortState(c) {
  const sort = effectiveSort.value
  if (c.sorts.some((s) => sort === s.field)) return 'asc'
  if (c.sorts.some((s) => sort === `-${s.field}`)) return 'desc'
  return ''
}
// '' while searching means “by relevance”
const effectiveSort = computed(() => filters.sort || (filters.q ? '' : DEFAULT_SORT))
function isFiltered(c) {
  return c.sections.some((sec) => sectionParams(sec).some((p) => filters[p]))
}
function ariaSort(c) {
  return { asc: 'ascending', desc: 'descending' }[sortState(c)] || null
}
function headerTitle(c) {
  const bits = [`${c.en}: click to sort`]
  if (c.sections.length) bits[0] += ' or filter'
  return bits.join('')
}

// --- active filter chips
const chips = computed(() =>
  FILTER_PARAMS.filter((k) => filters[k] && (k !== 'review' || store.session.editor))
    .map((k) => ({ param: k, ...describeFilter(k, filters[k], GROUPS.value, shownNames.value) })),
)
// Headwords for “formed with #id” chips.
const entryNames = reactive({})
const shownNames = computed(() => Object.fromEntries(Object.entries(entryNames).map(([id, word]) => [id, oderian(word)])))
watch(() => filters.formed_with, async (id) => {
  if (id && !entryNames[id]) {
    try {
      entryNames[id] = (await api.get(`/entries/${id}`)).headword
    } catch { /* the chip falls back to the number */ }
  }
}, { immediate: true })
function showSheet(patch) {
  writeQuery({ origin: '', kind: '', formed_with: '', ...patch })
}
// the word as the list shows it: its first form in the chosen variety, if it has one
const shownWord = (r) => r.variety_forms[0] || r.headword
const moreForms = (r) => oderian((r.variety_forms.length ? r.variety_forms.slice(1) : r.forms).join(', '))
const hasFilters = computed(() => filters.q || chips.value.length || filters.sort)
function clearAll() {
  const patch = { q: '', sort: '' }
  for (const k of FILTER_PARAMS) patch[k] = ''
  searchText.value = ''
  writeQuery(patch)
}

// --- the Filters panel (every filter, grouped)
const filtersOpen = ref(false)
const panelFocus = ref(null)
const filterButton = ref(null)
function openFilters(focus = null) {
  closeMenu(false)
  panelFocus.value = focus
  filtersOpen.value = true
}
function closeFilters() {
  filtersOpen.value = false
  panelFocus.value = null
  nextTick(() => filterButton.value?.focus())
}
function toggleFilters() {
  if (filtersOpen.value) closeFilters()
  else openFilters()
}
function chipEdit(c) {
  openFilters({ group: c.group, param: c.param === 'date_to' ? 'date_from' : c.param })
}
// “All filters & sorts…” in a column menu: open the panel at that column's filters
function allFiltersFrom(column) {
  const param = column.sections[0]?.param
  const group = GROUPS.value.find((g) => g.sections.some((s) => s.param === param))
  openFilters(group ? { group: group.key, param } : null)
}
const nounPlural = computed(() => (affixSheet.value ? 'affixes' : 'words'))

// Tab title of the list itself (an open entry sets its own headword as the title)
const listTitle = computed(() => {
  const sheet = affixSheet.value
    ? 'Derivation'
    : filters.origin && !filters.origin.includes(',') ? `${period(filters.origin)?.name} words` : ''
  return [filters.q && `“${filters.q}”`, sheet]
})
watch([selectedId, listTitle], () => {
  if (!selectedId.value && !editing.value) setTitle(...listTitle.value)
}, { immediate: true })
</script>

<template>
  <div class="lexicon" :class="{ 'has-panel': selectedId || editing }">
    <section class="sheet" aria-label="Word list">
      <!-- Formula bar: name box + search -->
      <div class="formula-bar">
        <div class="name-box mono" aria-hidden="true">{{ nameBox }}</div>
        <label class="fx" for="search">
          <span class="fx-label">fx</span>
          <span class="visually-hidden">Search the dictionary</span>
        </label>
        <span class="search-field">
        <input
          id="search"
          ref="searchInput"
          v-model="searchText"
          class="search-input"
          type="search"
          autocomplete="off"
          spellcheck="false"
          placeholder="Search Oderian words or English meanings… (press / to focus)"
          @keydown.esc="onSearchEscape"
        />
        <button
          v-if="searchText"
          type="button"
          class="search-clear"
          aria-label="Clear search"
          title="Clear search"
          @click="clearSearch"
        >
          <CdsIcon name="Close" />
        </button>
        </span>
        <div class="count mono" aria-live="polite">
          <cds-inline-loading v-if="loading && !rows.length" status="active"></cds-inline-loading>
          <template v-else>{{ count.toLocaleString('en-GB') }} {{ affixSheet ? (count === 1 ? 'affix' : 'affixes') : (count === 1 ? 'word' : 'words') }}</template>
        </div>
      </div>

      <!-- Filters, sorting and the active filters -->
      <div class="toolbar" :class="{ 'has-chips': chips.length }" aria-label="Filter and sort">
        <button
          ref="filterButton"
          type="button"
          class="filters-button"
          :class="{ on: filtersOpen, active: chips.length }"
          :aria-expanded="filtersOpen"
          @click="toggleFilters"
        >
          <CdsIcon name="Filter" />
          <span>Filters</span>
          <span v-if="chips.length" class="filters-count">{{ chips.length }}</span>
        </button>
        <SortMenu :options="SORTS" :sort="effectiveSort" :searching="!!filters.q" @update="writeQuery" />
        <span class="toolbar-sep" aria-hidden="true"></span>
        <div class="chips" aria-label="Active filters">
          <span v-for="c in chips" :key="c.param" class="chip">
            <button type="button" class="chip-body" title="Change this filter" @click="chipEdit(c)">{{ c.text }}</button>
            <button type="button" class="chip-x" :aria-label="`Remove filter: ${c.text}`" @click="writeQuery({ [c.param]: '' })"><CdsIcon name="Close" /></button>
          </span>
          <span v-if="!chips.length" class="toolbar-hint">
            No filters. Filter by anything, etymology and borrowings included, or click a column heading.
          </span>
        </div>
        <button v-if="hasFilters" type="button" class="clear-all" @click="clearAll">Clear all</button>
      </div>

      <!-- The grid, with the Filters panel sliding over its left side -->
      <div class="sheet-body">
      <FilterPanel
        v-if="filtersOpen"
        :groups="GROUPS"
        :query="filters"
        :names="entryNames"
        :count="count"
        :noun="count === 1 ? nounPlural.replace(/es$|s$/, '') : nounPlural"
        :loading="loading"
        :focus="panelFocus"
        @update="writeQuery"
        @clear="clearAll"
        @close="closeFilters"
      />
      <div ref="gridScroller" class="grid-scroller" tabindex="-1">
        <table class="grid">
          <thead>
            <tr class="letters" aria-hidden="true">
              <th class="gutter"></th>
              <th v-for="(c, i) in DATA_COLUMNS" :key="c.key" :class="[c.cls, { lit: openColumn?.key === c.key || isFiltered(c) || (filters.sort && sortState(c)) }]">{{ LETTERS[i] }}</th>
            </tr>
            <tr class="names">
              <th v-for="c in [ID_COLUMN, ...DATA_COLUMNS]" :key="c.key" :class="[c.cls, { open: openColumn?.key === c.key, filtered: isFiltered(c) }]" scope="col" :aria-sort="ariaSort(c)">
                <button
                  :ref="(el) => (headerButtons[c.key] = el)"
                  type="button"
                  class="col-button"
                  :title="headerTitle(c)"
                  aria-haspopup="dialog"
                  :aria-expanded="openColumn?.key === c.key"
                  @click="toggleMenu(c)"
                >
                  <span class="col-text">
                    <span class="col-name">{{ oderian(c.label) }}</span><span v-if="c.key !== 'id'" class="col-en">{{ c.en }}</span>
                  </span>
                  <span class="col-state">
                    <CdsIcon v-if="isFiltered(c)" name="Filter" class="state-on" label="Filtered" />
                    <CdsIcon v-if="sortState(c) === 'asc'" name="ArrowDown" class="state-on" label="Sorted ascending" />
                    <CdsIcon v-else-if="sortState(c) === 'desc'" name="ArrowUp" class="state-on" label="Sorted descending" />
                    <CdsIcon v-if="c.key !== 'id'" name="ChevronDown" class="caret" />
                  </span>
                </button>
              </th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="(r, i) in rows"
              :key="r.id"
              :data-row="i"
              :class="{ selected: r.id === selectedId, active: i === activeIndex }"
              @click="activeIndex = i; open(r)"
            >
              <th class="gutter mono" scope="row">{{ r.id }}</th>
              <td class="c-word">
                <RouterLink :to="{ name: 'entry', params: { id: r.id }, query: route.query }" class="word" @click.stop="activeIndex = i">{{ oderian(shownWord(r)) }}<sup v-if="r.homonym && !r.variety_forms.length">{{ superscript(r.homonym) }}</sup></RouterLink>
                <span v-if="moreForms(r)" class="other-forms" :title="`Also ${moreForms(r)}`"><span aria-hidden="true">+{{ moreForms(r).split(', ').length }}</span><span class="visually-hidden">, also {{ moreForms(r) }}</span></span>
                <span v-if="r.variety_forms.length" class="standard" title="The word in standard Oderian"><span class="visually-hidden">, in standard Oderian </span>{{ oderian(r.headword) }}<sup v-if="r.homonym">{{ superscript(r.homonym) }}</sup></span>
                <span v-if="r.kind === 'affix' && !affixSheet" class="kind-tag">{{ affixType(r.headword) }}</span>
                <span v-for="v in r.varieties" :key="v.id" class="kind-tag" :title="`Belongs to ${v.name}, a variety of Oderian`">{{ v.name }}</span>
                <CdsIcon v-if="r.needs_review" name="WarningAlt" class="review-icon" label="Needs review" />
                <span class="rasnas word-rasnas" aria-hidden="true">{{ rasnas(shownWord(r)) }}</span>
              </td>
              <td class="c-grammar">
                <span v-for="(g, gi) in grammarLines(r)" :key="gi" class="gram-line"><span v-if="g.pos" class="gram-pos">{{ g.pos }}</span> <span class="gram-rest">{{ g.rest }}</span></span>
              </td>
              <td class="c-meaning">
                <ul class="glosses">
                  <li v-for="(g, gi) in r.glosses.slice(0, 4)" :key="gi" :class="`period-${g.first_period}`">
                    <span class="emoji" aria-hidden="true">{{ g.emoji }}</span>
                    <span v-for="v in g.varieties" :key="v.id" class="kind-tag meaning-tag" :title="`Only in ${v.name}, a variety of Oderian`">{{ v.name }}</span>
                    <span v-for="l in g.labels" :key="l" class="gloss-label" :class="`kind-${labelKind(l)}`">({{ l }})</span>
                    <GlossText :text="g.text" />
                    <span v-if="g.first_period !== r.first_period" class="sense-period" :title="`This meaning is first attested in the ${period(g.first_period)?.name} period`"><span aria-hidden="true">{{ period(g.first_period)?.emoji }}</span> {{ period(g.first_period)?.name }}</span>
                  </li>
                  <li v-if="r.glosses.length > 4" class="more">+{{ r.glosses.length - 4 }} more</li>
                </ul>
              </td>
              <td class="c-period"><PeriodTimeline :first="r.first_period" :last="r.last_period" /></td>
              <td class="c-tags">
                <span class="topic-badges">
                  <span v-for="t in r.tags" :key="t" class="topic-badge"><span v-if="tagById(t)?.emoji" aria-hidden="true">{{ tagById(t).emoji }}</span> {{ tagById(t)?.name }}</span>
                </span>
              </td>
              <td class="c-date mono">{{ r.date_added || '' }}</td>
            </tr>
          </tbody>
        </table>
        <div v-if="!loading && !rows.length && !failed" class="empty">
          <p class="cds--type-heading-03">No words found</p>
          <p v-if="chips.length">No {{ affixSheet ? 'affix' : 'word' }} matches all of these filters. <button type="button" class="linkish" @click="openFilters()">Change filters</button> or <button type="button" class="linkish" @click="clearAll">clear them all</button>.</p>
          <p v-else>Try a different spelling: accents are optional, so <em>bags</em> finds <em>{{ oderian('bāgs') }}</em>.</p>
        </div>
        <div v-if="failed" class="empty error">{{ failed }}</div>
        <div ref="sentinel" class="sentinel">
          <cds-inline-loading v-if="loading && rows.length" status="active">Loading more…</cds-inline-loading>
        </div>
      </div>
      </div>

      <!-- Sheet tabs: where the words come from -->
      <nav class="sheet-tabs" aria-label="First attested in">
        <button :class="{ active: !filters.origin && !affixSheet }" :aria-pressed="!filters.origin && !affixSheet" @click="showSheet({})">All words</button>
        <button
          v-for="p in periods"
          :key="p.slug"
          :class="[`period-${p.slug}`, { active: filters.origin === p.slug && !affixSheet }]"
          :aria-pressed="filters.origin === p.slug && !affixSheet"
          @click="showSheet({ origin: p.slug })"
        >
          {{ p.emoji }} {{ p.name }}
        </button>
        <span class="tab-gap" aria-hidden="true"></span>
        <button
          class="derivations-tab"
          :class="{ active: affixSheet }"
          :aria-pressed="affixSheet"
          title="Prefixes and suffixes from the derivation sheets"
          @click="showSheet({ kind: 'affix' })"
        >
          🧩 Derivation <span v-if="store.meta.affix_count" class="tab-count">{{ store.meta.affix_count }}</span>
        </button>
        <span class="tabs-hint">{{ affixSheet ? 'prefixes and suffixes' : 'words by period of first attestation' }}</span>
      </nav>
    </section>

    <ColumnMenu
      v-if="openColumn"
      :key="openColumn.key"
      :column="openColumn"
      :query="filters"
      :anchor="menuAnchor"
      :searching="!!filters.q"
      :sort="effectiveSort"
      :names="entryNames"
      @update="writeQuery"
      @close="closeMenu"
      @all-filters="allFiltersFrom(openColumn)"
    />

    <aside v-if="editing" class="panel panel-edit" :aria-label="route.name === 'new' ? 'New entry' : 'Edit entry'">
      <EntryEditor :key="`${route.name}/${route.params.id || ''}`" />
    </aside>
    <aside v-else-if="selectedId" class="panel" aria-label="Entry">
      <EntryDetail
        :id="selectedId"
        :query="route.query"
        :back="paneBack ? paneNames[paneBack] || '' : null"
        :forward="paneForward ? paneNames[paneForward] || '' : null"
        @close="closePanel"
        @back="paneGo(-1)"
        @forward="paneGo(1)"
        @loaded="(e) => (paneNames[e.id] = e.headword)"
        @click.capture="onPaneClick"
      />
    </aside>
  </div>
</template>

<style scoped lang="scss">
.lexicon {
  display: flex;
  height: calc(100dvh - var(--garina-header-height));
  overflow: hidden;
}
.sheet {
  flex: 1 1 auto;
  min-width: 0;
  /* The rightmost visible column's border would double the open entry's border (or sit on the
     window edge). Which column that is depends on the width (some are hidden), so instead the
     sheet's last pixel tucks under the entry panel, or past the edge (.lexicon clips it). */
  margin-right: -1px;
  display: flex;
  flex-direction: column;
}
.panel {
  flex: 0 0 min(44rem, 48vw);
  transition: flex-basis 0.15s ease;
  position: relative;
  z-index: 4; /* above the grid's sticky headers, over the sheet's last pixel */
  border-left: 1px solid var(--cds-border-subtle-01);
  background: var(--cds-background);
  overflow-y: auto;
}
.panel-edit {
  flex-basis: min(64rem, 62vw);
}
@media (prefers-reduced-motion: reduce) {
  .panel { transition: none; }
}

/* --- formula bar --- */
.formula-bar {
  display: flex;
  align-items: stretch;
  border-bottom: 1px solid var(--garina-grid-line);
  background: var(--cds-layer-01);
  height: 3rem;
}
.name-box {
  flex: 0 0 6rem;
  display: flex;
  align-items: center;
  padding: 0 1rem;
  border-right: 1px solid var(--garina-grid-line);
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
}
.fx {
  display: flex;
  align-items: center;
  padding: 0 0.75rem;
  border-right: 1px solid var(--garina-grid-line);
}
.fx-label {
  font-family: var(--garina-serif);
  font-style: italic;
  font-weight: 600;
  color: var(--cds-text-secondary);
}
/* the field and its clear button share one focus underline, which keeps its length when the
   button appears */
.search-field {
  flex: 1;
  min-width: 0;
  display: flex;
  align-self: stretch;
}
.search-field:focus-within {
  box-shadow: inset 0 -2px 0 var(--cds-focus);
}
.search-clear {
  flex: 0 0 auto;
  align-self: center;
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  margin-right: 0.25rem;
  border: 0;
  border-radius: 50%;
  background: transparent;
  color: var(--cds-icon-secondary);
  cursor: pointer;
}
.search-clear:hover {
  background: var(--cds-layer-hover-01);
  color: var(--cds-icon-primary);
}
.search-clear:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.search-input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--cds-text-primary);
  padding: 0 1rem;
  font: inherit;
  font-size: 1rem;
  outline: none;
  &::placeholder {
    color: var(--cds-text-placeholder);
  }
  /* the browser's own clear mark: replaced by .search-clear */
  &::-webkit-search-cancel-button {
    appearance: none;
    display: none;
  }
}
.count {
  display: flex;
  align-items: center;
  padding: 0 1rem;
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
  white-space: nowrap;
}

/* --- toolbar: active filters --- */
.toolbar {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-height: 2.75rem;
  padding: 0.375rem 0.5rem;
  border-bottom: 1px solid var(--garina-grid-line);
  background: var(--cds-background);
  font-size: 0.8125rem;
}
.filters-button {
  display: inline-flex;
  align-items: center;
  gap: 0.5rem;
  height: 2rem;
  padding: 0 0.75rem;
  border: 1px solid var(--cds-border-strong-01);
  background: transparent;
  color: var(--cds-text-primary);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
  flex: 0 0 auto;
}
.filters-button:hover {
  background: var(--cds-layer-hover-01);
}
.filters-button.active,
.filters-button.on {
  border-color: var(--cds-border-interactive, var(--cds-focus));
}
.filters-button.on {
  background: var(--cds-layer-selected-01);
}
.filters-button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.filters-count {
  min-width: 1.25rem;
  height: 1.25rem;
  padding: 0 0.375rem;
  border-radius: 0.625rem;
  background: var(--cds-interactive, var(--cds-focus));
  color: var(--cds-text-on-color, #fff);
  font-size: 0.6875rem;
  display: inline-grid;
  place-items: center;
}
.toolbar-sep {
  width: 1px;
  align-self: stretch;
  margin: 0.25rem 0.375rem;
  background: var(--cds-border-subtle-01);
  flex: 0 0 auto;
}
.chips {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
}
.toolbar-hint {
  color: var(--cds-text-helper);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.chip {
  display: inline-flex;
  align-items: stretch;
  border-radius: 1rem;
  background: var(--cds-layer-selected-01, var(--cds-layer-accent-01));
  color: var(--cds-text-primary);
  max-width: 24rem;
}
.chip button {
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
}
.chip-body {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.1875rem 0.25rem 0.1875rem 0.625rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  border-radius: 1rem 0 0 1rem;
}
.chip-x {
  display: inline-flex;
  align-items: center;
  padding: 0 0.375rem;
  border-radius: 0 1rem 1rem 0;
}
.chip button:hover {
  background: var(--cds-layer-selected-hover-01, var(--cds-layer-hover-01));
}
.chip button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.clear-all {
  flex: 0 0 auto;
  height: 2rem;
  padding: 0 0.75rem;
  border: 0;
  background: none;
  color: var(--cds-link-primary);
  font: inherit;
  cursor: pointer;
}
.clear-all:hover {
  background: var(--cds-layer-hover-01);
}
.clear-all:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
@media (max-width: 880px) {
  .toolbar-hint {
    display: none;
  }
}
/* Phones: Filters and Sort share the first row as two equal, comfortably tappable buttons; the
   active filters follow on a row of their own, scrolling sideways, with Clear all at its end. */
@media (max-width: 640px) {
  .toolbar {
    flex-wrap: wrap;
    row-gap: 0.5rem;
    column-gap: 0.5rem;
    padding: 0.5rem;
  }
  .filters-button,
  .toolbar .sort-control {
    flex: 1 1 0;
    min-width: 0;
    height: 2.5rem;
  }
  .filters-button {
    justify-content: center;
    padding: 0; /* equal halves: the width comes from flex alone */
  }
  .toolbar .sort-control {
    border: 1px solid var(--cds-border-subtle-01);
  }
  .toolbar .sort-control :deep(svg) {
    flex: 0 0 auto;
  }
  .toolbar:not(.has-chips) .chips {
    display: none;
  }
  .toolbar .sort-control :deep(.sort-button) {
    flex: 1;
    min-width: 0;
    justify-content: center;
  }
  .toolbar .sort-control :deep(.value) {
    overflow: hidden;
    text-overflow: ellipsis;
  }
  .toolbar-sep {
    display: none;
  }
  .toolbar.has-chips .toolbar-sep {
    display: block;
    flex-basis: 100%;
    height: 0;
    margin: 0;
  }
  .chips {
    flex: 1 1 0;
    flex-wrap: nowrap;
    overflow-x: auto;
    scrollbar-width: none;
    overscroll-behavior-x: contain;
    /* a soft edge shows there is more to scroll to */
    mask-image: linear-gradient(to right, #000 calc(100% - 1.5rem), transparent);
    padding-right: 1.5rem;
  }
  .chips::-webkit-scrollbar {
    display: none;
  }
  .chip {
    flex: 0 0 auto;
    max-width: 15rem;
  }
  .chip-body {
    padding-top: 0.3125rem;
    padding-bottom: 0.3125rem;
  }
  .chip-x {
    padding: 0 0.5rem;
  }
  .clear-all {
    padding: 0 0.25rem 0 0.5rem;
  }
}
.linkish {
  border: 0;
  background: none;
  padding: 0;
  font: inherit;
  color: var(--cds-link-primary);
  text-decoration: underline;
  cursor: pointer;
}

/* --- grid --- */
.sheet-body {
  flex: 1;
  min-height: 0;
  position: relative;
  display: flex;
  flex-direction: column;
}
.grid-scroller {
  flex: 1;
  overflow: auto;
  position: relative;
  outline: none;
  background: var(--garina-row);
}
.grid {
  border-collapse: separate;
  border-spacing: 0;
  width: 100%;
  font-size: 0.875rem;
  table-layout: auto;
}
.grid th,
.grid td {
  border-right: 1px solid var(--garina-grid-line);
  border-bottom: 1px solid var(--garina-grid-line);
  padding: 0.3125rem 0.5rem;
  text-align: left;
  vertical-align: top;
}
thead th {
  position: sticky;
  background: var(--garina-gutter);
  z-index: 2;
  font-weight: 400;
  white-space: nowrap;
}
thead tr.letters th {
  top: 0;
  height: 1.25rem;
  padding: 0 0.5rem;
  font-size: 0.6875rem;
  text-align: center;
  color: var(--cds-text-helper);
}
thead tr.names th {
  top: 1.25rem;
  box-shadow: 0 1px 0 var(--garina-grid-line);
  padding: 0;
  /* headers don't inherit their column's cell styling (italics, small dates) */
  font-style: normal;
  font-size: 0.875rem;
}
thead tr.letters th.lit {
  color: var(--cds-text-primary);
  background: var(--garina-header-lit, var(--cds-layer-selected-01));
}
.col-button {
  position: relative;
  display: flex;
  align-items: center;
  gap: 0.375rem;
  width: 100%;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  padding: 0.3125rem 0.375rem 0.3125rem 0.5rem;
  cursor: pointer;
}
.gutter .col-button {
  justify-content: flex-end;
  align-self: stretch;
  min-height: 2.5rem;
}
.col-button:hover {
  background: var(--cds-layer-hover-01);
}
.col-button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
th.open .col-button {
  background: var(--cds-layer-selected-01);
  box-shadow: inset 0 -2px 0 var(--cds-focus);
}
th.filtered .col-button {
  box-shadow: inset 0 -2px 0 var(--cds-border-interactive, var(--cds-focus));
}
.col-text {
  flex: 1 1 auto;
}
.col-state {
  display: inline-flex;
  align-items: center;
  gap: 0.125rem;
  color: var(--cds-icon-secondary);
}
.state-on {
  color: var(--cds-icon-interactive, var(--cds-focus));
}
/* the menu caret appears on hover over the header's right end, without reserving any width */
.caret {
  position: absolute;
  right: 0.25rem;
  top: 50%;
  transform: translateY(-50%);
  padding: 0.125rem;
  box-sizing: content-box;
  background: var(--cds-layer-hover-01);
  border-radius: 2px;
  opacity: 0;
  transition: opacity 0.1s;
}
th.open .caret {
  background: var(--cds-layer-selected-01);
}
.col-button:hover .caret,
.col-button:focus-visible .caret,
th.open .caret {
  opacity: 1;
}
.col-name {
  display: block;
  font-weight: 600;
  color: var(--cds-text-primary);
}
.col-en {
  display: block;
  font-size: 0.6875rem;
  color: var(--cds-text-helper);
}
.gutter {
  position: sticky;
  left: 0;
  z-index: 1;
  background: var(--garina-gutter);
  color: var(--cds-text-helper);
  text-align: right !important;
  font-weight: 400;
  width: 3.5rem;
  font-size: 0.75rem;
}
thead .gutter {
  z-index: 3;
}
tbody tr {
  cursor: pointer;
  background: var(--garina-row);
}
tbody tr:nth-child(even) {
  background: var(--garina-row-alt);
}
tbody tr:hover td {
  background: var(--garina-row-hover);
}
tbody tr.active td,
tbody tr.active .gutter {
  box-shadow: inset 0 1px 0 var(--cds-focus), inset 0 -1px 0 var(--cds-focus);
}
tbody tr.selected td {
  background: var(--garina-row-selected);
}
tbody tr.selected .gutter {
  background: var(--cds-background-brand, #0f62fe); /* blue in both themes (focus is white in dark) */
  color: var(--cds-text-on-color);
}
/* single words stay on one line; long phrases wrap instead of widening the grid */
.c-word {
  min-width: 6rem;
  max-width: 13rem;
}
.word-rasnas {
  display: block;
  font-size: 0.8125rem;
  line-height: 1.2;
  color: var(--cds-text-helper);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.word {
  font-family: var(--garina-serif);
  font-weight: 600;
  font-size: 1rem;
  color: var(--cds-text-primary);
  text-decoration: none;
}
.word:hover {
  color: var(--cds-link-primary);
  text-decoration: underline;
}
/* the standard word beside its form in the chosen variety */
.standard {
  display: inline-block; /* wraps to the next line whole */
  font-family: var(--garina-serif);
  font-size: 0.875rem;
  color: var(--cds-text-helper);
}
.kind-tag {
  display: inline-block; /* wraps to the next line whole */
  max-width: 100%;
  margin-left: 0.375rem;
  padding: 0 0.375rem;
  border-radius: 0.75rem;
  background: var(--cds-layer-accent-01);
  font-size: 0.6875rem;
  color: var(--cds-text-secondary);
}
.meaning-tag {
  margin: 0 0.25rem 0 0;
}
/* other forms collapse to a “+1” beside the headword; hover lists them, the entry spells them out */
.other-forms {
  margin-left: 0.25rem;
  padding: 0 0.3125rem;
  border: 1px solid var(--garina-grid-line);
  border-radius: 0.75rem;
  font-family: var(--garina-mono);
  font-size: 0.6875rem;
  color: var(--cds-text-secondary);
  vertical-align: 1px;
  cursor: help;
  white-space: nowrap;
}
.other-forms:hover {
  border-color: var(--cds-border-strong-01);
  color: var(--cds-text-primary);
}
.tab-gap {
  flex: 0 0 1px;
  margin: 0.375rem 0.5rem;
  background: var(--garina-grid-line);
}
.tab-count {
  margin-left: 0.25rem;
  font-family: var(--garina-mono);
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
.review-icon {
  margin-left: 0.25rem;
  vertical-align: -2px;
  color: var(--cds-support-warning-inverse, #f1c21b);
}
.c-grammar {
  color: var(--cds-text-secondary);
  font-size: 0.8125rem;
}
/* spare width goes to the meaning: the other columns take only what their content needs */
.c-word,
.c-grammar,
.c-period,
.c-date {
  width: 1%;
}
.c-tags {
  width: 1%;
  min-width: 9rem;
}

.gram-line {
  display: block;
  white-space: nowrap;
  line-height: 1.5;
}
.gram-pos {
  font-style: italic;
  color: var(--cds-text-primary);
}
/* the meaning takes whatever width the other columns leave */
.c-meaning {
  min-width: 18rem;
}
.glosses {
  list-style: none;
  margin: 0;
  padding: 0;
}
.glosses li {
  line-height: 1.35;
}
.glosses .emoji {
  display: inline-block;
  width: 1.4em;
}
.gloss-label {
  margin-right: 0.25em;
}
.sense-period {
  display: inline-flex;
  align-items: center;
  gap: 0.25em;
  margin-left: 0.375em;
  padding: 0 0.375rem;
  border-radius: 0.75rem;
  border: 1px solid color-mix(in srgb, var(--period) 45%, transparent);
  background: color-mix(in srgb, var(--period) 14%, transparent);
  color: var(--cds-text-primary);
  font-size: 0.6875rem;
  line-height: 1.125rem;
  white-space: nowrap;
  vertical-align: 1px;
}
.glosses .more {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  padding-left: 1.4em;
}
.c-period {
  white-space: nowrap;
  vertical-align: middle;
}
.c-tags {
  min-width: 8rem;
  max-width: 16rem;
}
.topic-badges {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
}
.topic-badge {
  display: inline-flex;
  align-items: center;
  gap: 0.25em;
  padding: 0 0.375rem;
  border-radius: 0.75rem;
  background: var(--cds-layer-accent-01);
  color: var(--cds-text-primary);
  font-size: 0.6875rem;
  line-height: 1.125rem;
  white-space: nowrap;
}
.c-date {
  white-space: nowrap;
  color: var(--cds-text-secondary);
  font-size: 0.75rem;
}
.empty {
  padding: 3rem 2rem;
  color: var(--cds-text-secondary);
  p + p {
    margin-top: 0.5rem;
  }
}
.empty.error {
  color: var(--cds-text-error);
}
.sentinel {
  min-height: 2rem;
  padding: 0.5rem 1rem;
}

/* --- sheet tabs --- */
.sheet-tabs {
  display: flex;
  align-items: stretch;
  gap: 1px;
  padding: 0 0 0 3.5rem;
  background: var(--garina-gutter);
  border-top: 1px solid var(--garina-grid-line);
  overflow-x: auto;
  flex: 0 0 auto;
}
.sheet-tabs button {
  font: inherit;
  font-size: 0.875rem;
  border: 0;
  background: transparent;
  color: var(--cds-text-secondary);
  padding: 0.5rem 1rem;
  cursor: pointer;
  white-space: nowrap;
  border-top: 3px solid transparent;
}
.sheet-tabs button:hover {
  background: var(--cds-layer-hover-01);
}
.sheet-tabs button.active {
  background: var(--cds-background);
  color: var(--cds-text-primary);
  font-weight: 600;
  border-top-color: var(--period, var(--cds-focus));
  box-shadow: 0 1px 3px rgba(0, 0, 0, 0.15);
}
.sheet-tabs button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.tabs-hint {
  margin-left: auto;
  align-self: center;
  padding: 0 1rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
  white-space: nowrap;
}

/* --- responsive --- */
/* Which columns show depends on the width of the word list itself (narrower when an entry is
   open), so whatever fits beside a comfortable meaning column is shown. */
.sheet {
  container: sheet / inline-size;
}
@container sheet (max-width: 960px) {
  .c-date, .tabs-hint { display: none; }
}
@container sheet (max-width: 800px) {
  .c-tags { display: none; }
}
@container sheet (max-width: 700px) {
  .gram-rest { display: none; } /* only the part of speech: “n.” */
}
@container sheet (max-width: 560px) {
  .c-period { display: none; }
  /* beside the word on a phone, wrapping: alternatives joined by slashes (“amantini/amantes”) and
     long labels break too, so the table never grows wider than the screen */
  .grid .c-meaning { min-width: 7rem; overflow-wrap: anywhere; }
  .grid .c-meaning .gloss-label { white-space: normal; }
  /* only the longest compounds (“cernumntkaimas”) break; their Etruscan line is cut short with “…” */
  .grid .c-word { min-width: 7.5rem; overflow-wrap: anywhere; }
  .grid .word-rasnas { width: 0; min-width: 100%; }
}
@container sheet (max-width: 359px) {
  .grid .c-meaning { min-width: 5.5rem; }
  .grid .c-word { min-width: 6.5rem; }
}
@media (max-width: 760px) {
  .name-box, .letters { display: none; }
  thead tr.names th { top: 0; }
  .has-panel .sheet { display: none; }
  .panel { flex: 1 1 auto; border-left: 0; }
  .sheet-tabs { padding-left: 0; }
}
</style>
