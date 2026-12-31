<script setup>
import { setTitle } from '../lib/title.js'
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store, toast, tagById, labelKind, period } from '../lib/store.js'
import { oderian, respelled, settings } from '../lib/settings.js'
import { affixType, superscript } from '../lib/format.js'
import { formLabels, grammarLines, moreForms, shownWord, standardWord } from '../lib/rows.js'
import { entryOptions, fetchAhead } from '../lib/entry.js'
import { useFloatingMenu } from '../lib/floating.js'
import { searchedText, shorthands, suggestions, typedFilter, withoutTyped } from '../lib/shorthand.js'
import { canMorph, morph as morphInto } from '../lib/morph.js'
import { glide } from '../lib/glide.js'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'
import PeriodTimeline from '../components/PeriodTimeline.vue'
import GlossText from '../components/GlossText.vue'
import EntryDetail from '../components/EntryDetail.vue'
// Entries are read and edited in a dialog over the list, which stays as it is underneath: an entry's
// address shows the same thing whether it is opened from the list or directly.
const loadEditor = () => import('./EntryEditor.vue')
const EntryEditor = defineAsyncComponent(loadEditor)
import EntryDialog from '../components/EntryDialog.vue'
import LetterPicker from '../components/LetterPicker.vue'
import SortControl from '../components/SortControl.vue'
import WordSheet from '../components/WordSheet.vue'
import FilterPanel from '../components/FilterPanel.vue'
import OptionList from '../components/OptionList.vue'
import {
  BOOLEAN_PARAMS, DEFAULT_SORT, FILTER_PARAMS, describeFilter, filterGroups, sortOptions,
} from '../lib/columns.js'

const route = useRoute()
const router = useRouter()

const PAGE = 100
const rows = ref([])
const count = ref(0)
const loading = ref(false)
const failed = ref(null) // { error, reset }: what load() could not do
const searchInput = ref(null)
const sentinel = ref(null)
// as a spreadsheet, the list scrolls by itself below the search; otherwise the page does
const asSheet = computed(() => settings.listView === 'spreadsheet')
const list = ref(null)
// from one to the other, what is above the words moves together into one line, and apart again
const heading = ref(null)
watch(asSheet, async () => {
  const all = (selector) => [...(heading.value?.querySelectorAll(selector) || [])]
  const arrive = glide(() => [
    ...all('.search').map((el) => ({ el, size: true })),
    ...all('.status > *, .active-chip, .filtered > .btn-link').map((el) => ({ el })),
    { el: list.value, fade: true },
  ])
  await nextTick()
  arrive()
})
let requestSeq = 0

// Filters and sort live in the URL so that views can be shared and survive reloads.
const filters = reactive({ q: '', sort: '', kind: '' })
const searchText = ref('')
const typed = ref(null) // the filter being typed in it, “topic:ani” (see lib/shorthand.js)

function readQuery() {
  const q = route.query
  filters.q = q.q || ''
  filters.kind = q.kind === 'affix' ? 'affix' : '' // which sheet: words or derivations
  // the default needs no naming, except in a search, which is otherwise sorted by relevance
  filters.sort = q.sort && (q.sort !== DEFAULT_SORT || q.q) ? String(q.sort) : ''
  for (const k of FILTER_PARAMS) filters[k] = q[k] ? String(q[k]) : ''
  if (!filters.variety) filters.variety_only = ''
  if (searchedFor() !== filters.q) { // (a filter being typed stays)
    typed.value = null
    searchText.value = filters.q
  }
}

function writeQuery(patch) {
  const next = { ...route.query, ...patch }
  for (const k of Object.keys(next)) if (next[k] === '' || next[k] == null || next[k] === false) delete next[k]
  if (!next.variety) delete next.variety_only
  if (next.sort === DEFAULT_SORT && !next.q) delete next.sort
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
  const wasShown = rows.value.length > 0
  loading.value = true
  failed.value = null
  try {
    const page = await api.get('/entries', { ...listParams(), offset: reset ? 0 : rows.value.length, limit: PAGE })
    if (seq !== requestSeq) return
    rows.value = reset ? page.items : rows.value.concat(page.items)
    count.value = page.count
    if (reset && wasShown) (asSheet.value ? list.value : window)?.scrollTo(0, 0) // (on the first load, the router puts the page where it was)
  } catch (e) {
    if (seq !== requestSeq) return
    failed.value = { error: e, reset }
    if (reset) rows.value = [] // they were of other filters
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

watch(() => route.query, readQuery, { immediate: true })
watch(filterKey, () => load(true), { immediate: true })
watch(() => store.session.editor, () => load(true))

// An entry was saved or deleted: fetch the rows shown again, keeping the scroll.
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
  typed.value = null
  hideSuggested()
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
watch(searchText, () => {
  clearTimeout(debounce)
  debounce = setTimeout(() => {
    const q = searchedFor()
    if (q !== filters.q) writeQuery({ q })
  }, 220)
})

// --- filters typed into the search: “topic:ani” suggests topics, and the one picked becomes a filter
function searchedFor() {
  return typed.value ? searchedText(searchText.value, typed.value, SHORTHANDS.value) : searchText.value
}
const searchBox = ref(null)
const suggestedList = ref(null)
const suggestedAt = ref(0)
const suggestedEntries = ref([])
const { open: suggesting, style: suggestedStyle, show: showSuggested, hide: hideSuggested } = useFloatingMenu(searchBox, computed(() => suggestedList.value?.el))
const suggested = computed(() => (typed.value
  ? suggestions(typed.value, { known: SHORTHANDS.value, groups: GROUPS.value, query: filters, entries: suggestedEntries.value })
  : []))
const noneSuggested = computed(() => {
  const section = typed.value?.of?.section
  return section?.placeholder && !typed.value.value ? `${section.label}: ${section.placeholder}` : 'Nothing matches.'
})
function suggest(filter) {
  typed.value = filter
  suggestedAt.value = 0
  if (filter) showSuggested()
  else hideSuggested()
}
function onSearchInput(e) {
  suggest(typedFilter(e.target.value, e.target.selectionStart, SHORTHANDS.value))
}
let entriesDebounce
watch(() => (typed.value?.of?.section?.type === 'entry' ? typed.value.value : ''), (q) => {
  clearTimeout(entriesDebounce)
  suggestedEntries.value = []
  if (!q) return
  entriesDebounce = setTimeout(async () => {
    const found = await entryOptions(q).catch(() => [])
    if (typed.value?.of?.section?.type === 'entry' && typed.value.value === q) suggestedEntries.value = found
  }, 160)
})
async function pickSuggested(o) {
  const { start, end } = typed.value
  const text = searchText.value
  let caret
  if (o.insert) {
    searchText.value = text.slice(0, start) + o.insert + text.slice(end)
    caret = start + o.insert.length
  } else {
    searchText.value = withoutTyped(text, typed.value)
    caret = text.slice(0, start).trimEnd().length
  }
  // the filter whose name was picked, or one typed before this and not picked yet
  suggest(typedFilter(searchText.value, caret, SHORTHANDS.value))
  if (o.patch) {
    clearTimeout(debounce)
    if (o.headword) entryNames[o.value] = o.headword
    writeQuery({ ...o.patch, q: searchedFor() })
  }
  await nextTick()
  searchInput.value?.focus()
  searchInput.value?.setSelectionRange(caret, caret)
}
function onSearchKeydown(e) {
  if (e.isComposing) return
  const n = suggested.value.length
  if (suggesting.value) {
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      if (!n) return
      suggestedAt.value = (suggestedAt.value + (e.key === 'ArrowDown' ? 1 : n - 1)) % n
      suggestedList.value?.scrollToActive()
    } else if (e.key === 'Enter' && n) {
      e.preventDefault()
      pickSuggested(suggested.value[suggestedAt.value])
    } else if (e.key === 'Escape') {
      e.preventDefault()
      hideSuggested()
    }
  } else if (typed.value && e.key === 'ArrowDown') {
    e.preventDefault()
    showSuggested()
  } else if (e.key === 'Escape') onSearchEscape(e)
}

// Infinite scroll
let observer
function watchEnd() {
  observer?.disconnect()
  observer = new IntersectionObserver((entries) => {
    if (entries[0].isIntersecting && !loading.value && rows.value.length < count.value) load(false)
  }, { root: asSheet.value ? list.value : null, rootMargin: '800px' })
  if (sentinel.value) observer.observe(sentinel.value)
}
watch(asSheet, watchEnd, { flush: 'post' })
onMounted(() => {
  watchEnd()
  window.addEventListener('keydown', onKey)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  window.removeEventListener('keydown', onKey)
})

// The entry open, and the word of the list it was opened from or that has the keyboard's focus.
const selectedId = computed(() => (route.params.id ? Number(route.params.id) : null))
const editing = computed(() => route.name === 'edit' || route.name === 'new')
const activeIndex = ref(-1)
watch([selectedId, rows], () => {
  const i = rows.value.findIndex((r) => r.id === selectedId.value)
  if (i >= 0) activeIndex.value = i
})
const rowElement = (i = activeIndex.value) => document.querySelector(`[data-row="${i}"]`)
// what the row says of the entry, to show while the rest loads
const seed = computed(() => {
  const r = rows.value[activeIndex.value]
  if (r?.id !== selectedId.value) return undefined
  const { headword, homonym, kind, forms, first_period, last_period } = r
  return { headword, homonym, kind, forms, first_period, last_period }
})

const dialog = ref(null)
const still = ref(!!selectedId.value || editing.value) // the page was opened at an entry: it is just there
watch(() => route.path, () => dialog.value?.toTop())

// The word in the list grows into the word at the head of the dialog, and back.
function morph(change, from, to) {
  const word = (el) => el?.querySelector('.word')
  if (canMorph()) still.value = true
  return morphInto('headword', async () => {
    await change()
    await nextTick()
  }, () => ({ headword: word(from) }), () => ({ headword: word(to) }))
}

// Between reading an entry and editing it, however one gets there: the headword, its Etruscan and
// the periods are at the top of both, and move from one place to the other as the dialog changes.
const IN_DIALOG = ['entry', 'edit', 'new']
let loaded = () => {} // what the dialog now shows is there
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))
function headParts() {
  const panel = document.querySelector('dialog.panel')
  const head = panel?.querySelector('.entry .head, .editor-head')
  const parts = { sheet: panel }
  if (!head) return parts
  // (the entry may have been scrolled: what is out of sight does not come flying in)
  const top = panel.getBoundingClientRect().top + (panel.querySelector('.entry-toolbar')?.offsetHeight || 0)
  const seen = (el) => (el && el.getBoundingClientRect().top >= top - 1 ? el : null)
  parts.headword = seen(head.querySelector('h1.word-type, .headword'))
  parts.rasnas = seen(head.querySelector('.rasnas'))
  head.querySelectorAll('.timeline .mark').forEach((el, i) => { parts[`period-${i + 1}`] = seen(el) })
  return parts
}
let going = 0
const stopGuard = router.beforeResolve(async (to, from) => {
  if (to.name === from.name || !IN_DIALOG.includes(to.name) || !IN_DIALOG.includes(from.name) || !canMorph()) return
  const mine = ++going
  // the page stands still during the change itself: what it needs is fetched first
  const ready = [to.name !== 'entry' && loadEditor(), to.params.id && fetchAhead(to.params.id)]
  await Promise.race([Promise.all(ready).catch(() => {}), wait(1000)]) // (an error is shown where it is loaded)
  if (mine !== going) return // on the way elsewhere by now
  return new Promise((go) => {
    morphInto('edit', async () => {
      const there = new Promise((resolve) => { loaded = resolve })
      go()
      await Promise.race([there, wait(500)])
      await nextTick()
    }, headParts, headParts)
  })
})
onBeforeUnmount(stopGuard)
const entryRoute = (id) => ({ name: 'entry', params: { id }, query: route.query })
function open(i) {
  activeIndex.value = i
  return morph(() => router.push(entryRoute(rows.value[i].id)), rowElement(i))
}
async function randomWord() {
  try {
    const { id } = await api.get('/entries/random')
    router.push(entryRoute(id))
  } catch (e) {
    toast('No random word', { kind: 'error', subtitle: e.message })
  }
}
function onRowClick(e, i) {
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return // a new tab or window
  e.preventDefault()
  open(i)
}

// from the dialog to the word before or after in the list, which follows along underneath
const canStep = (d) => rows.value[activeIndex.value]?.id === selectedId.value && !!rows.value[activeIndex.value + d]
function step(d) {
  if (!canStep(d)) return
  const i = activeIndex.value + d
  router.replace(entryRoute(rows.value[i].id))
  reveal(rowElement(i))
  if (i > rows.value.length - 5 && !loading.value && rows.value.length < count.value) load(false)
}

// The dialog's own back and forward: entries reached through links in it. Opening it, or going to
// another entry of the list, starts a new history.
const paneHistory = ref([])
const paneIndex = ref(-1)
const paneNames = ref({}) // id → headword, for the buttons' tooltips
let paneLinkAt = 0 // when a link inside the pane was last clicked
let paneStep = 0 // a back (-1) or forward (+1) under way
function onPaneClick(e) {
  const a = e.target.closest?.('a[href]')
  if (!a || a.target) return
  paneLinkAt = Date.now()
  // links written in notes are plain ones, which would load the whole page again
  if (a.closest('.notes') && a.origin === location.origin && !(e.metaKey || e.ctrlKey || e.shiftKey || e.altKey)) {
    e.preventDefault()
    router.push(a.pathname + a.search + a.hash)
  }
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
async function closePanel() {
  const row = rows.value[activeIndex.value]?.id === selectedId.value ? rowElement() : null
  await morph(() => router.push({ name: 'lexicon', query: route.query }), null, row)
  still.value = false
}
// Esc in the form is its Cancel, which may ask first (no movement then: the page would stand still meanwhile)
const editor = ref(null)
const closeDialog = () => (editor.value ? editor.value.cancel() : closePanel())

// --- the keyboard. The word it is at is the one that has the focus, whether it was reached with the
// arrows, with Tab or by closing its entry: there is no other mark of a current word.
// below the header and the search, which cover the words that scroll by
const inView = (row) => {
  const { top, bottom } = row.getBoundingClientRect()
  return bottom <= window.innerHeight && top >= document.querySelector(asSheet.value ? '.words thead th' : '.search-row').getBoundingClientRect().bottom
}
// (in the spreadsheet, a row is known by its word)
const reveal = (row) => (row?.closest('tr') || row)?.scrollIntoView({ block: 'nearest' })
function focusRow(row) {
  if (!row) return
  row.focus({ preventScroll: true })
  reveal(row)
}
// however an entry is closed, the keyboard goes on from its word (the last one, after stepping)
watch(selectedId, (id, prev) => {
  if (id || editing.value) return
  const row = rowElement(rows.value.findIndex((r) => r.id === prev))
  if (row && inView(row)) row.focus({ preventScroll: true })
}, { flush: 'post' })

function onKey(e) {
  if (e.defaultPrevented) return // handled where it happened (Esc in the search box)
  if (e.target.closest?.('.filter-panel, .dd-menu, .action-menu, .letter-picker')) return
  const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)
  if (editing.value) return // keys belong to the form (leaving it is the editor's Cancel, or Esc)
  if (document.querySelector('dialog:modal')) {
    // in an entry, unless another dialog lies over it
    const d = { ArrowLeft: -1, ArrowRight: 1 }[e.key]
    if (d && !typing && !e.altKey && !e.ctrlKey && !e.metaKey && document.querySelectorAll('dialog:modal').length === 1) step(d)
    return
  }
  if (e.key === '/' && !typing) {
    e.preventDefault()
    searchInput.value?.focus()
    return
  }
  if (!['ArrowDown', 'ArrowUp'].includes(e.key) || e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return
  const at = document.activeElement
  const inSearch = at === searchInput.value
  const down = e.key === 'ArrowDown'
  if (at?.matches('[data-row]')) {
    e.preventDefault()
    const i = Number(at.dataset.row)
    if (!down && !i) searchInput.value?.focus() // up from the first word: back to the search
    else focusRow(rowElement(i + (down ? 1 : -1)))
  } else if (inSearch ? down : at === document.body) {
    // into the list: to the first word in sight
    const first = [...document.querySelectorAll('[data-row]')].find(inView)
    if (!first) return
    e.preventDefault()
    focusRow(first)
  }
}

// In alphabetical order, the words stand under their letters.
const letterOf = (r) => [...oderian(shownWord(r)).normalize('NFD').replace(/[\p{M}\p{P}\s]/gu, '')][0]?.toLowerCase() || ''
const groups = computed(() => {
  const letters = effectiveSort.value.replace(/^-/, '') === 'headword'
  const out = []
  rows.value.forEach((row, i) => {
    const letter = letters ? letterOf(row) : ''
    if (!out.length || out.at(-1).letter !== letter) out.push({ letter, items: [] })
    out.at(-1).items.push({ row, i })
  })
  return out
})
// The letters to choose from: those of the words the other filters leave, as they are shown (in the
// medieval spelling u is also what is stored as w).
async function loadLetters() {
  try {
    const found = {}
    for (const [stored, n] of Object.entries(await api.get('/letters', { ...listParams(), starts: '' }))) {
      const letter = oderian(stored)
      found[letter] = (found[letter] || 0) + n
    }
    return Object.entries(found).map(([letter, n]) => ({ letter, count: n }))
  } catch (e) {
    toast('Could not load the letters', { kind: 'error', subtitle: e.message })
    return null
  }
}
function pickLetter(letter) {
  writeQuery({ starts: letter })
  // the letter clicked may go with its words: the keyboard goes on from the first one shown
  const stop = watch(rows, () => {
    stop()
    if (document.activeElement === document.body) document.querySelector('.letter-button')?.focus({ preventScroll: true })
  }, { flush: 'post' })
}
// what the list is sorted by, if a line does not show it otherwise
const sortedValue = (r) => ({ id: `#${r.id}`, date: r.date_added || '' })[effectiveSort.value.replace(/^-/, '')]

// --- what is shown, and in what order
const affixSheet = computed(() => filters.kind === 'affix')
const listOptions = computed(() => ({ affixes: affixSheet.value, editor: store.session.editor }))
const GROUPS = computed(() => filterGroups(store.meta, listOptions.value))
const SHORTHANDS = computed(() => shorthands(GROUPS.value, filters))
const SORTS = computed(() => sortOptions(listOptions.value))
// '' while searching means “by relevance”
const effectiveSort = computed(() => filters.sort || (filters.q ? '' : DEFAULT_SORT))
// all that the list is filtered by, each as a chip: a click opens the panel there
const chips = computed(() => {
  const out = []
  if (affixSheet.value) out.push({ param: 'kind', group: 'kind', text: 'affixes only' })
  for (const k of FILTER_PARAMS) {
    if (filters[k] && (k !== 'review' || store.session.editor)) out.push({ param: k, ...describeFilter(k, filters[k], GROUPS.value, shownNames.value) })
  }
  return out
})
function removeChip(c) {
  writeQuery({ [c.param]: '' })
  filterButton.value?.focus({ preventScroll: true })
}
const filterCount = computed(() => FILTER_PARAMS.filter((k) => filters[k]).length)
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
// (what is searched for stays, and the order)
function clearAll() {
  const patch = { kind: '' }
  for (const k of FILTER_PARAMS) patch[k] = ''
  writeQuery(patch)
}

// --- the panel to filter in
const filtersOpen = ref(false)
const panelFocus = ref(null)
const filterButton = ref(null)
function openFilters(focus = null) {
  panelFocus.value = focus
  filtersOpen.value = true
}
function closeFilters() {
  filtersOpen.value = false
  panelFocus.value = null
  nextTick(() => filterButton.value?.focus({ preventScroll: true }))
}
function toggleFilters() {
  if (filtersOpen.value) closeFilters()
  else openFilters()
}
function editFilter(c) {
  openFilters({ group: c.group, param: c.param })
}
const nounFor = (n) => (affixSheet.value ? 'affix' : 'word') + (n === 1 ? '' : affixSheet.value ? 'es' : 's')
const noun = computed(() => nounFor(count.value))
const howMany = (n) => `${n.toLocaleString('en-GB')} ${nounFor(n)}`

// Tab title of the list itself (an open entry sets its own headword as the title)
const listTitle = computed(() => {
  const sheet = affixSheet.value
    ? 'Affixes'
    : filters.origin && !filters.origin.includes(',') ? `${period(filters.origin)?.name} words` : ''
  return [filters.q && `“${filters.q}”`, sheet, 'Dictionary']
})
watch([selectedId, listTitle], () => {
  if (!selectedId.value && !editing.value) setTitle(...listTitle.value)
}, { immediate: true })
</script>

<template>
  <div class="lexicon" :class="{ filtering: filtersOpen, 'as-sheet': asSheet }">
    <section class="column" aria-label="Word list">
      <div ref="heading" class="heading">
      <div class="search-row">
        <div ref="searchBox" class="search">
          <AppIcon name="Search" :size="20" class="search-icon" />
          <label for="search" class="visually-hidden">Search the dictionary</label>
          <input
            id="search"
            ref="searchInput"
            v-model="searchText"
            type="search"
            autocomplete="off"
            spellcheck="false"
            placeholder="Look up a word or a meaning"
            title="Press / to search; type : to filter"
            role="combobox"
            aria-autocomplete="list"
            :aria-expanded="suggesting"
            aria-controls="search-filters"
            :aria-activedescendant="suggesting && suggested.length ? `search-filters-opt-${suggestedAt}` : undefined"
            @input="onSearchInput"
            @focus="typed && showSuggested()"
            @blur="hideSuggested"
            @keydown="onSearchKeydown"
          />
          <OptionList
            v-if="suggesting"
            id="search-filters"
            ref="suggestedList"
            :options="suggested"
            :active="suggestedAt"
            :is-selected="(o) => !!o.on"
            :menu-style="suggestedStyle"
            label="Filters"
            :empty-text="noneSuggested"
            @choose="pickSuggested"
            @hover="(i) => (suggestedAt = i)"
          />
          <button v-if="searchText" type="button" class="btn btn-icon btn-sm" aria-label="Clear search" title="Clear search" @click="clearSearch"><AppIcon name="Close" /></button>
        </div>
      </div>

      <div class="status">
        <span class="count" aria-live="polite">{{ (loading || failed) && !rows.length ? '…' : howMany(count) }}</span>
        <SortControl :sorts="SORTS" :sort="effectiveSort" :searching="!!filters.q" @update="(sort) => writeQuery({ sort })" />
        <div class="actions">
          <button ref="filterButton" type="button" class="btn btn-secondary btn-sm filter-button" title="Filter" :aria-expanded="filtersOpen" @click="toggleFilters">
            <AppIcon name="SettingsAdjust" /><span class="action-label">Filter</span><span v-if="chips.length" class="badge" :aria-label="`${chips.length} active`">{{ chips.length }}</span>
          </button>
          <button type="button" class="btn btn-secondary btn-sm" title="Random word" @click="randomWord"><AppIcon name="Shuffle" /><span class="action-label">Random word</span></button>
          <RouterLink v-if="store.session.editor" :to="{ name: 'new', query: route.query }" class="btn btn-primary btn-sm" title="New entry"><AppIcon name="Add" /><span class="action-label">New entry</span></RouterLink>
        </div>
      </div>
      <div v-if="chips.length" class="filtered">
        <ul class="chips" aria-label="Active filters">
          <li v-for="c in chips" :key="c.param" class="active-chip">
            <button type="button" class="change" title="Change" @click="editFilter(c)">{{ c.text }}</button>
            <button type="button" class="remove" :aria-label="`Remove: ${c.text}`" title="Remove" @click="removeChip(c)"><AppIcon name="Close" :size="14" /></button>
          </li>
        </ul>
        <button v-if="chips.length > 1" type="button" class="btn-link" @click="clearAll">Clear all</button>
      </div>

      </div>

      <div ref="list" class="words">
        <WordSheet
          v-if="asSheet"
          :rows="rows"
          :route="entryRoute"
          :selected="selectedId"
          :sort="effectiveSort"
          :filters="filters"
          :affixes="affixSheet"
          @open="open"
          @at="(i) => (activeIndex = i)"
          @sort="(sort) => writeQuery({ sort })"
          @filter="openFilters"
        />
        <section v-for="g in asSheet ? [] : groups" :key="g.items[0].row.id" class="letter" :class="{ plain: !g.letter }">
          <h2 v-if="g.letter"><LetterPicker :letter="g.letter" :chosen="filters.starts.toLowerCase()" :load="loadLetters" :noun="howMany" @pick="pickLetter" /></h2>
          <ul>
            <li v-for="{ row: r, i } in g.items" :key="r.id">
              <a :href="router.resolve(entryRoute(r.id)).href" class="line" :class="{ open: r.id === selectedId }" :data-row="i" :aria-labelledby="`w-${r.id} m-${r.id}`" @focus="activeIndex = i" @click="onRowClick($event, i)">
                <span :id="`w-${r.id}`" class="top">
                  <span class="word word-type" :title="standardWord(r)">{{ oderian(shownWord(r)) }}<sup v-if="r.homonym && !r.variety_forms.length">{{ superscript(r.homonym) }}</sup></span>
                  <span v-if="moreForms(r)" class="also">also <span class="word-type">{{ moreForms(r) }}</span></span>
                  <span v-for="m in r.inflected" :key="m.form" class="also inflected" :title="m.labels.join('; ')"><span class="word-type">{{ oderian(m.form) }}</span>: {{ formLabels(m) }}</span>
                  <span v-if="r.kind === 'affix' && !affixSheet" class="tag">{{ affixType(r.headword) }}</span>
                  <span v-for="v in r.varieties" :key="v.id" class="tag" :title="`Belongs to ${v.name}, a variety of Oderian`">{{ v.name }}</span>
                  <AppIcon v-if="r.needs_review" name="WarningAlt" class="review-icon" label="Needs review" />
                </span>
                <span :id="`m-${r.id}`" class="meanings">
                  <i v-if="grammarLines(r).length" class="grammar">{{ grammarLines(r).join(', ') }}</i>
                  <span v-for="(g2, gi) in r.glosses.slice(0, 4)" :key="gi" class="meaning" :class="`period-${g2.first_period}`">
                    <span v-if="g2.emoji" class="emoji" aria-hidden="true">{{ g2.emoji }}</span>
                    <span v-for="v in g2.varieties" :key="v.id" class="tag" :title="`Only in ${v.name}, a variety of Oderian`">{{ v.name }}</span>
                    <span v-for="l in g2.labels" :key="l" class="gloss-label" :class="`kind-${labelKind(l)}`">({{ l }}) </span>
                    <GlossText :text="g2.text.replace(/:\s*$/, '')" />
                    <span v-if="g2.first_period !== r.first_period" class="period-badge" :title="`This meaning is first attested in the ${period(g2.first_period)?.name} period`"> {{ period(g2.first_period)?.name }}</span>
                    <span v-if="gi < Math.min(r.glosses.length, 4) - 1">;</span>
                  </span>
                  <span v-if="r.glosses.length > 4" class="meaning more">+{{ r.glosses.length - 4 }} more</span>
                </span>
                <span class="aside">
                  <PeriodTimeline :first="r.first_period" :last="r.last_period" />
                  <span v-if="sortedValue(r)" class="mono">{{ sortedValue(r) }}</span>
                  <span v-else-if="r.tags.length" class="topics"><span v-for="t in r.tags" :key="t">{{ tagById(t)?.name }}</span></span>
                </span>
              </a>
            </li>
          </ul>
        </section>

        <div v-if="!loading && !rows.length && !failed" class="empty">
          <h2 class="title-2">No words found</h2>
          <p v-if="filterCount">No {{ affixSheet ? 'affix' : 'word' }} matches all of these filters. <button type="button" class="btn-link" @click="openFilters()">Change filters</button> or <button type="button" class="btn-link" @click="clearAll">clear them all</button>.</p>
          <p v-else>Try a different spelling: accents are optional, so <em>bags</em> finds <span class="word-type">{{ oderian('bāgs') }}</span>.</p>
        </div>
        <LoadError v-if="failed" v-show="!selectedId && !editing" :error="failed.error" @retry="load(failed.reset)" />
        <div v-if="loading && !rows.length" class="skeleton" style="--lines: 14" role="status" aria-label="Loading"></div>
        <div ref="sentinel" class="sentinel">
          <span v-if="loading && rows.length" role="status"><span class="spinner"></span> Loading more…</span>
        </div>
      </div>
    </section>

    <FilterPanel
      v-if="filtersOpen"
      :groups="GROUPS"
      :query="filters"
      :names="entryNames"
      :count="count"
      :noun="noun"
      :loading="loading"
      :focus="panelFocus"
      @update="writeQuery"
      @clear="clearAll"
      @close="closeFilters"
    />

    <EntryDialog v-if="selectedId || editing" ref="dialog" :label="route.name === 'new' ? 'New entry' : editing ? 'Edit entry' : 'Entry'" :still="still" :keep="editing" @close="closeDialog">
      <EntryEditor v-if="editing" ref="editor" :key="`${route.name}/${route.params.id || ''}`" @loaded="loaded()" />
      <EntryDetail
        v-else
        :id="selectedId"
        :seed="seed"
        :previous="canStep(-1)"
        :next="canStep(1)"
        :back="paneBack ? paneNames[paneBack] || '' : null"
        :forward="paneForward ? paneNames[paneForward] || '' : null"
        @close="closePanel"
        @step="step"
        @back="paneGo(-1)"
        @forward="paneGo(1)"
        @loaded="(e) => { paneNames[e.id] = e.headword; loaded() }"
        @click.capture="onPaneClick"
      />
    </EntryDialog>
  </div>
</template>

<style scoped>
.lexicon {
  max-width: 56rem;
  margin: auto;
  padding: 1.25rem 1.25rem 4rem;
}
/* the panel to filter in stands beside the list where there is room, and over it elsewhere */
@media (min-width: 72rem) {
  .lexicon.filtering {
    margin-right: max(25.5rem, (100% - 56rem) / 2);
  }
}

/* As a spreadsheet: what is asked for above, the words below, from one side of the window to the
   other. Only they scroll. */
.heading { display: contents; }
.as-sheet {
  max-width: none;
  height: calc(100dvh - var(--spacing-header));
  padding: 0;
  overflow: clip; /* the words come from further down */

  .column {
    display: flex;
    flex-direction: column;
    height: 100%;
  }
  /* all in one line, as far as it fits */
  .heading {
    flex: none;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: 0.375rem 1.25rem;
    padding: 0.5rem 0.75rem;
    container-type: inline-size;
  }
  .status {
    flex: 1 0 auto; /* the buttons end at the right on a line of their own, too */
    container-type: normal;
  }
  .search-row {
    position: static;
    flex: 1 1 20rem;
    min-width: 0;
    max-width: 34rem;
    gap: 0.5rem;
    box-shadow: none;
  }
  .search {
    height: 2.25rem;
    padding-inline: 0.75rem 0.125rem;
    font-size: 1rem;
    input { padding-inline: 0.5rem; }
  }
  .status,
  .filtered { margin: 0; }
  .words {
    flex: 1;
    min-height: 0;
    overflow: auto;
    container-type: inline-size; /* the columns are as wide as it allows */
    overscroll-behavior: contain;
    background: var(--color-surface);
  }
  .empty,
  .skeleton,
  .sentinel {
    position: sticky;
    left: 0;
    padding-inline: 1.25rem;
  }
  .empty { text-align: center; }
}
@media (min-width: 72rem) {
  .as-sheet.filtering { margin-right: 25.5rem; }
}

/* --- search --- */
.search-row {
  position: sticky;
  top: calc(var(--spacing-header) + 0.25rem);
  z-index: 3;
  display: flex;
  align-items: center;
  gap: 0.625rem;
  /* hides the words that scroll by above and beside it */
  background: var(--color-page);
  box-shadow: 0 0 0 0.5rem var(--color-page);
}
.search {
  flex: 1;
  min-width: 0;
  display: flex;
  align-items: center;
  height: 3.25rem;
  padding-inline: 1.125rem 0.625rem;
  border: 1.5px solid var(--color-line-strong);
  border-radius: 2rem;
  font-size: 1.125rem;

  &:focus-within {
    border-color: var(--color-accent);
    outline: 4px solid color-mix(in oklab, var(--color-accent) 28%, transparent);
  }
  input {
    flex: 1;
    min-width: 0;
    height: 100%;
    padding-inline: 0.75rem;
    background: none;
    font-size: inherit;
    outline: 0;
    &::-webkit-search-cancel-button { display: none; }
  }
}
.search-icon {
  flex: none;
  color: var(--color-ink-faint);
}

/* --- how much is shown, in what order, and the chips of what it is filtered by --- */
.status {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem 1rem;
  container-type: inline-size;
  min-height: 2rem;
  margin: 0.875rem 0 1.25rem;
  color: var(--color-ink-soft);
  .count { margin-right: auto; white-space: nowrap; }
}
.actions {
  display: flex;
  gap: 0.375rem;
}
/* where there is no room for their names, the buttons are icons */
@container (max-width: 48rem) {
  .actions .btn {
    position: relative;
    aspect-ratio: 1;
    padding: 0;
  }
  .action-label {
    position: absolute;
    width: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .actions .badge {
    position: absolute;
    top: -0.1875rem;
    right: -0.375rem;
  }
}
/* on a phone, the sorting goes below them */
@container (max-width: 28rem) {
  .sort {
    order: 1;
    margin-left: auto;
  }
}
.filtered {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem 0.75rem;
  margin: -0.625rem 0 1.25rem;
}
.chips { display: contents; }
.active-chip {
  display: inline-flex;
  max-width: 100%;
  border-radius: var(--radius-chip);
  background: var(--color-fill);
  color: var(--color-ink);
  font-size: 0.9375rem;

  button {
    display: flex;
    align-items: center;
    min-height: 2rem;
    border-radius: inherit;
    &:hover { background: var(--color-fill-strong); }
    &:focus-visible { outline-offset: -2px; }
  }
  .change {
    gap: 0.25rem;
    min-width: 0;
    padding: 0.125rem 0.25rem 0.125rem 0.875rem;
    text-align: left;
    overflow-wrap: anywhere;
  }
  .remove {
    flex: none;
    justify-content: center;
    width: 2rem;
    color: var(--color-ink-soft);
  }
}
.badge {
  min-width: 1.25rem;
  padding: 0 0.375rem;
  border-radius: 1rem;
  background: var(--color-accent);
  color: var(--color-on-accent);
  font-size: 0.8125rem;
  line-height: 1.25rem;
}

/* --- the words --- */
.letter {
  display: grid;
  grid-template-columns: 4rem minmax(0, 1fr);
  margin-bottom: 1.25rem;
  &.plain { grid-template-columns: minmax(0, 1fr); }

  > h2 {
    position: sticky;
    top: calc(var(--spacing-header) + 4.25rem);
    align-self: start;
    color: var(--color-rubric);
    font-size: 3.25rem;
    line-height: 1;
  }
}
.line {
  display: grid;
  grid-template: 'top aside' 'meanings aside' / minmax(0, 1fr) auto;
  gap: 0 1.25rem;
  margin-inline: -1.125rem;
  padding: 0.4375rem 1.125rem 0.5625rem;
  border-radius: 1.5rem;
  color: inherit;
  text-decoration: none;
  scroll-margin: calc(var(--spacing-header) + 4.5rem) 0 1rem;

  &:hover { background: var(--color-surface); color: inherit; }
  &:focus,
  &.open { background: var(--color-fill); }
}
.top {
  grid-area: top;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 0.625rem;
}
.word {
  font-size: 1.4375rem;
  line-height: 1.25;
  overflow-wrap: anywhere;
  sup { font-size: 0.7em; }
}
.also {
  color: var(--color-ink-faint);
  .word-type { font-size: 1.0625rem; }
}
.inflected {
  color: var(--color-ink-soft);
}
.meanings {
  grid-area: meanings;
  color: var(--color-ink-soft);
  font-size: 1rem;
  line-height: 1.4;
}
.grammar {
  margin-right: 0.5rem;
  color: var(--color-ink-faint);
}
.meaning {
  margin-right: 0.375rem;
  overflow-wrap: anywhere;
}
.emoji {
  margin-right: 0.1875rem;
  font-size: 0.8125em;
}
.more { color: var(--color-ink-faint); }
.tag {
  padding: 0 0.5rem;
  border-radius: 1rem;
  background: var(--color-fill);
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
}
.meaning .tag { margin-right: 0.25rem; }
.line:is(:hover, :focus, .open) .tag { background: var(--color-fill-strong); }
.review-icon { color: var(--color-warning); align-self: center; }
.aside {
  grid-area: aside;
  align-self: center;
  display: grid;
  justify-items: end;
  gap: 0.5rem;
  color: var(--color-ink-faint);
  font-size: 0.875rem;
  line-height: 1.2;
}
.topics {
  text-align: right;
  span:not(:last-child)::after { content: ', '; }
}
.empty {
  padding-block: 2rem;
  color: var(--color-ink-soft);
  p { margin-top: 0.5rem; }
  .word-type { font-size: 1.125em; }
}
.sentinel {
  min-height: 2rem;
  text-align: center;
}

@media (max-width: 640px) {
  .lexicon:not(.as-sheet) { padding: 0.5rem 0.875rem 3rem; }
  .as-sheet {
    .heading { padding: 0.375rem 0.875rem; }
    .search-row { flex-basis: 100%; max-width: none; }
    .status { flex: 1 0 100%; }
    .search { height: 2.5rem; }
  }
  .status { margin-block: 0.75rem 1rem; }
  .letter {
    grid-template-columns: 2.25rem minmax(0, 1fr);
    > h2 { font-size: 2.25rem; }
  }
  .line {
    margin-inline: -0.625rem;
    padding-inline: 0.625rem;
    gap: 0 0.75rem;
  }
  .topics { display: none; }
}
</style>

<style>
/* the spreadsheet reaches the edge of the window: the page has no scrollbar to keep room for */
html:has(.as-sheet) { scrollbar-gutter: auto; }

/* the word that grows into the dialog's (see morph), and the page around it */
.entry .headword {
  width: fit-content;
}
[data-morph='headword'] .entry .headword {
  view-transition-name: headword;
}
::view-transition-group(headword) {
  animation-duration: 0.28s;
  animation-timing-function: cubic-bezier(0.2, 0, 0, 1);
}
::view-transition-old(root),
::view-transition-new(root) {
  animation-duration: 0.2s;
}

/* from reading to editing and back (see headParts): the dialog changes its height, its contents
   cross-fade, and what is at the head of both moves */
[data-morph='edit'] {
  &::view-transition-group(*) {
    animation-duration: 0.32s;
    animation-timing-function: cubic-bezier(0.2, 0, 0, 1);
  }
  &::view-transition-group(sheet) {
    overflow: clip;
    border-radius: 2rem;
    background: var(--color-raised);
    box-shadow: var(--shadow-float);
  }
  /* one after the other, not two texts over each other */
  &::view-transition-old(sheet) {
    animation-duration: 0.1s;
    animation-timing-function: ease-in;
  }
  &::view-transition-new(sheet) {
    animation-duration: 0.2s;
    animation-delay: 0.1s;
    animation-fill-mode: both;
    animation-timing-function: ease-out;
  }
  .toasts { view-transition-name: toasts; } /* stays above the dialog */
  dialog.panel { box-shadow: none; } /* the frame that grows has it */
  /* by their height: a homonym's number makes one of them wider */
  &::view-transition-old(headword),
  &::view-transition-new(headword),
  &::view-transition-old(rasnas),
  &::view-transition-new(rasnas) {
    width: auto;
    height: 100%;
  }
  @media (max-width: 640px) {
    &::view-transition-group(sheet) { border-radius: 0; }
  }
}
</style>
