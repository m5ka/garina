<script setup>
// Adding and editing a word. What a word always has is in fields; the rest are “+ Something”
// buttons until they are used, and lists are lines that open into their fields when clicked.
import { setTitle } from '../lib/title.js'
import { askConfirm } from '../lib/confirm.js'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { renderMarkdown } from '../lib/markdown.js'
import { api } from '../lib/api.js'
import { store, toast, loadMeta } from '../lib/store.js'
import { toRasnas } from '../lib/rasnas.js'
// (the form shows words as they are stored, whatever spelling the visitor chose: only messages use it)
import { oderian, respelled } from '../lib/settings.js'
import { classical } from '../lib/oderian.js'
import { superscript } from '../lib/format.js'
import { allGlosses, blankEntry, cognateTree, newCognate, newSeeAlso, newGloss, newPos, newVarietyForms, openInvalid, spanText, toForm, toPayload, validate } from '../lib/editing.js'
import { safeUrl, wiktionaryUrl } from '../lib/wiktionary.js'
import ActionMenu from '../components/ActionMenu.vue'
import AddPicker from '../components/AddPicker.vue'
import CdsIcon from '../components/CdsIcon.vue'
import EditChip from '../components/EditChip.vue'
import VarietyPicker from '../components/VarietyPicker.vue'
import GlossEditor from '../components/GlossEditor.vue'
import PeriodTimeline from '../components/PeriodTimeline.vue'

const route = useRoute()
const router = useRouter()

const isNew = computed(() => route.name === 'new')
const form = ref(null)
const original = ref('')
const error = ref('')
const saving = ref(false)
const previewNotes = ref(false)
const confirmDelete = ref(false)
const filling = ref(false)
const choosingId = ref(false)
const showNotes = ref(false)
const showReview = ref(false)

// New entries: an optional number (#id), checked as you type
const idCheck = ref(null) // { id, available, taken_by, next_free }
const chosenId = computed(() => {
  const n = Number(String(form.value?.id ?? '').trim())
  return form.value?.id !== '' && Number.isInteger(n) ? n : null
})
const idProblem = computed(() => {
  const raw = String(form.value?.id ?? '').trim()
  if (!raw) return ''
  if (!/^\d+$/.test(raw) || Number(raw) < 1) return 'The number must be a whole number from 1 up.'
  if (idCheck.value?.id === chosenId.value && !idCheck.value.available) {
    return `#${chosenId.value} is already taken by “${idCheck.value.taken_by}”.`
  }
  return ''
})
let idTimer
let idSeq = 0
async function checkId() {
  const seq = ++idSeq
  try {
    const result = await api.get('/entries/id-check', chosenId.value ? { id: chosenId.value } : {})
    if (seq === idSeq) idCheck.value = result
  } catch { /* checked again on saving */ }
}
watch(() => (isNew.value ? form.value?.id : null), () => {
  if (!isNew.value) return
  clearTimeout(idTimer)
  idTimer = setTimeout(checkId, 250)
}, { immediate: true })

async function load() {
  error.value = ''
  if (isNew.value) {
    form.value = blankEntry(route.query.kind === 'affix' ? 'affix' : 'word')
  } else {
    const entry = await api.get(`/entries/${route.params.id}`)
    form.value = toForm(entry)
  }
  showNotes.value = !!form.value.notes
  showReview.value = form.value.needs_review || !!form.value.review_note
  original.value = JSON.stringify(toPayload(form.value, store.meta))
  setTitle(isNew.value ? 'New entry' : `Edit ${form.value.headword}`)
}
// not on every change of the query: that is the word list beside the form being filtered
watch(() => `${route.name}/${route.params.id || ''}`, load, { immediate: true })

const dirty = computed(() => form.value && JSON.stringify(toPayload(form.value, store.meta)) !== original.value)

onBeforeRouteLeave(() => {
  if (dirty.value && !saving.value) {
    return askConfirm({
      label: 'Unsaved changes',
      title: 'Leave without saving?',
      body: 'Your changes to this entry will be lost.',
      confirmText: 'Leave',
      cancelText: 'Keep editing',
      danger: true,
    })
  }
})
function beforeUnload(e) {
  if (dirty.value) {
    e.preventDefault()
    e.returnValue = ''
  }
}
function onKey(e) {
  if ((e.ctrlKey || e.metaKey) && e.key === 's') {
    e.preventDefault()
    save()
  }
}
onMounted(() => {
  window.addEventListener('beforeunload', beforeUnload)
  window.addEventListener('keydown', onKey)
  document.addEventListener('scroll', markSection, true) // the pane scrolls
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', onKey)
  document.removeEventListener('scroll', markSection, true)
})

const meta = computed(() => store.meta)
const hasGender = (p) => meta.value.gendered_pos.includes(p.pos)
const hasValency = (p) => meta.value.verbal_pos.includes(p.pos)
const hasStem = (p) => meta.value.stemmed_pos.includes(p.pos)

// The word's own period follows from its earliest sense.
const span = computed(() => {
  const all = form.value ? allGlosses(form.value) : []
  const order = (slug) => meta.value.periods.find((p) => p.slug === slug)?.order ?? 99
  const first = all.reduce((a, g) => (!a || order(g.first_period) < order(a) ? g.first_period : a), null)
  const still = all.some((g) => !g.last_period)
  const last = still ? null : all.reduce((a, g) => (!a || order(g.last_period) > order(a) ? g.last_period : a), null)
  return { first, last }
})
const spanSummary = computed(() => (span.value.first ? spanText(span.value.first, span.value.last, meta.value.periods) : ''))

// --- the links to the sections at the top; the one being read is marked
const editor = ref(null)
const head = ref(null)
const current = ref('word')
const sections = computed(() => {
  const f = form.value
  const related = f.synonyms.length + f.cognates.length + f.see_also.length
  const origins = f.etymology_links.length + f.borrowings.length + f.roots.length
  return [
    { id: 'word', label: 'Word' },
    { id: 'meanings', label: 'Meanings', count: allGlosses(f).filter((g) => g.text.trim()).length },
    { id: 'etymology', label: 'Etymology', count: origins },
    { id: 'related', label: 'Related', count: related },
    { id: 'notes', label: 'Notes' },
  ]
})
const sectionEl = (id) => editor.value?.querySelector(`[data-section="${id}"]`)
function goTo(id) {
  const pane = editor.value.closest('.panel')
  const by = sectionEl(id).getBoundingClientRect().top - head.value.getBoundingClientRect().bottom - 12
  pane.scrollBy({ top: by, behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })
}
function markSection(e) {
  const pane = editor.value?.closest('.panel')
  if (!pane || e.target !== pane) return
  const ids = sections.value.map((s) => s.id)
  const line = head.value.getBoundingClientRect().bottom + 48
  const atEnd = pane.scrollTop > 0 && pane.scrollTop + pane.clientHeight >= pane.scrollHeight - 2
  current.value = atEnd ? ids.at(-1) : ids.findLast((id) => sectionEl(id).getBoundingClientRect().top <= line) || ids[0]
}
/** Once drawn, focus something in the form. */
function focusOn(selector) {
  nextTick(() => editor.value?.querySelector(selector)?.focus())
}

function movePos(i, d) {
  const list = form.value.parts_of_speech
  const j = i + d
  if (j < 0 || j >= list.length) return
  ;[list[i], list[j]] = [list[j], list[i]]
}
async function removePos(i) {
  const p = form.value.parts_of_speech[i]
  if (p.glosses.some((g) => g.text)) {
    const ok = await askConfirm({
      title: `Remove the ${p.pos || 'part of speech'} and all its meanings?`,
      body: 'This takes effect when you save the entry.',
      confirmText: 'Remove',
      danger: true,
    })
    if (!ok || form.value.parts_of_speech[i] !== p) return
  }
  form.value.parts_of_speech.splice(i, 1)
}
function addGloss(p) {
  const last = p.glosses[p.glosses.length - 1]
  const g = newGloss(last?.first_period)
  p.glosses.push(g)
  focusOn(`[data-gloss="${g._key}"] .text`)
}
function addPos() {
  const p = newPos('')
  form.value.parts_of_speech.push(p)
  focusOn(`#p-pos-${p._key}`)
}
const posActions = (i) => [
  { label: 'Move up', icon: 'ArrowUp', disabled: i === 0, run: () => movePos(i, -1) },
  { label: 'Move down', icon: 'ArrowDown', disabled: i === form.value.parts_of_speech.length - 1, run: () => movePos(i, 1) },
  { label: 'Remove', icon: 'TrashCan', danger: true, disabled: form.value.parts_of_speech.length === 1, run: () => removePos(i) },
]

// --- what the word is in varieties (dialects): a line for each
function addVarietyForms(variety) {
  form.value.variety_forms.push(newVarietyForms(variety))
  focusOn(`#e-variety-${variety.id}`)
}

// Each link is either a word this one is formed from (derived) or one only compared (“cf. crgān”).
function addLink(link) {
  if (!form.value.etymology_links.some((l) => l.id === link.id)) {
    form.value.etymology_links.push({ ...link, derived: link.derived !== false })
  }
}
const linkKinds = [
  { derived: true, label: 'Built from', name: 'Add a word this one is built from', title: 'This word is listed under their derived terms' },
  { derived: false, label: 'Compare (cf.)', name: 'Add a word to compare', title: 'Only mentioned for comparison: not a derivation' },
]
const linkActions = (l) => linkKinds.map((k) => ({ label: k.label, checked: l.derived === k.derived, run: () => { l.derived = k.derived } }))
const without = (list, item) => list.splice(list.indexOf(item), 1)

const borrowingKinds = [{ value: 'inherited', label: 'Inherited from' }, { value: 'borrowing', label: 'Borrowed from' }, { value: 'calque', label: 'Calque of' }]
const borrowingActions = (b) => borrowingKinds.map((k) => ({ label: k.label, checked: b.kind === k.value, run: () => { b.kind = k.value } }))
function addBorrowing({ language, kind = 'borrowing' }) {
  const same = (b) => languageKey(b.language) === languageKey(language) && b.kind === kind
  if (form.value.borrowings.some(same)) return false
  form.value.borrowings.push({ _key: Math.random(), language, kind })
  return true
}
const pickBorrowing = (o) => addBorrowing({ language: o.create || o.label })
// a language typed but not picked: the one of that name, or a new one
function typedLanguage(text) {
  const k = languageKey(text)
  return sourceLanguages.value.find((o) => [o.label, ...o.also].some((n) => languageKey(n) === k)) || { create: text }
}
// suggestions for language fields: found by any merged name too (“agk” → Ancient Greek)
const languageOption = (l) => ({ value: l.name, label: l.name, also: l.aliases, hint: l.aliases.length ? `also ${l.aliases.join(', ')}` : '' })
const byName = (a, b) => a.name.localeCompare(b.name)
const sourceLanguages = computed(() => store.meta.languages.filter((l) => !l.ignored).sort(byName).map(languageOption))
const allLanguages = computed(() => [...store.meta.languages].sort(byName).map(languageOption))
const newLanguage = (t) => `“${t}” will be added as a new language when you save.`
// etymology links and synonyms: search entries by spelling, leaving out those already there
const entrySearch = (taken) => async (q) => {
  const exclude = new Set([...taken().map((l) => l.id), Number(route.params.id)])
  const found = await api.get('/lookup', { q, limit: 12, respelled: respelled.value })
  return found.filter((r) => !exclude.has(r.id))
    .map((r) => ({ value: r.id, label: r.headword + superscript(r.homonym), hint: r.gloss, serif: true, entry: r }))
}
const findEntries = entrySearch(() => form.value.etymology_links)
const findSynonyms = entrySearch(() => form.value.synonyms)

// --- roots (PIE *h₂wes-): matched ignoring accents and the asterisk, as on the server
const rootKey = (s) => {
  // stress accents on vowels (and on syllabic r̥ l̥ m̥ n̥) don't count; an acute on a consonant is a
  // palatal (ḱ ǵ) and does, like length marks
  const out = []
  let base = ''
  for (const c of s.trim().replace(/^\*+/, '').normalize('NFD')) {
    if (/\p{M}/u.test(c)) {
      if ((c === '\u0301' || c === '\u0300') && (/[aeiouy]/i.test(base) || out[out.length - 1] === '\u0325')) continue
    } else base = c
    out.push(c)
  }
  return out.join('').normalize('NFC').toLowerCase()
}
// what tells two meanings of one form apart (*h₃ed- ‘to bite’, ‘to smell’), as on the server
const meaningKey = (m) => (m || '').toLowerCase().replace(/[‘’'"“”]/g, '').trim().replace(/^to\s+/, '').replace(/\s+/g, ' ')
async function findRoots(q) {
  // “h₃ed- to smell”: a form, then optionally its meaning (to add a second root of that form)
  const [typedForm, ...rest] = q.trim().split(/\s+/)
  const typedMeaning = rest.join(' ').replace(/^[‘'"“]|[’'"”]$/g, '')
  const key = rootKey(typedForm || '')
  if (!key) return []
  const taken = new Set(form.value.roots.map((r) => r.id))
  const all = store.meta.roots || []
  const roots = all.filter((r) => !taken.has(r.id))
  const found = roots.filter((r) => typedMeaning
    ? rootKey(r.form).includes(key) && meaningKey(r.meaning).includes(meaningKey(typedMeaning))
    : rootKey(r.form).includes(key) || r.meaning.toLowerCase().includes(q.trim().toLowerCase()))
    .sort((a, b) => (rootKey(a.form).startsWith(key) ? 0 : 1) - (rootKey(b.form).startsWith(key) ? 0 : 1) || a.form.localeCompare(b.form))
    .slice(0, 12)
    .map((r) => ({ value: r.id, label: r.form, hint: r.meaning, root: r }))
  const sameForm = all.filter((r) => rootKey(r.form) === key)
  const written = typedForm.startsWith('*') ? typedForm : `*${typedForm}`
  if (!sameForm.length) {
    found.push({ value: `new:${key}`, label: `Add ${written}${typedMeaning ? ` ‘${typedMeaning}’` : ''} as a new root`, create: written, meaning: typedMeaning })
  } else if (typedMeaning && !sameForm.some((r) => !r.meaning || meaningKey(r.meaning) === meaningKey(typedMeaning))) {
    found.push({ value: `new:${key}:${typedMeaning}`, label: `Add another ${written}, ‘${typedMeaning}’`, create: written, meaning: typedMeaning })
  }
  return found
}
async function addRoot(option) {
  let root = option.root
  if (option.create) {
    try {
      root = await api.post('/roots', { form: option.create, meaning: option.meaning || '' })
      await loadMeta()
    } catch (e) {
      toast('Could not add the root', { kind: 'error', subtitle: e.message })
      return
    }
  }
  if (root && !form.value.roots.some((r) => r.id === root.id)) form.value.roots.push(root)
}

// --- synonyms: linked both ways when saved
function addSynonym(link) {
  if (!form.value.synonyms.some((l) => l.id === link.id)) form.value.synonyms.push(link)
}
function glossTexts(glosses) {
  return glosses.flatMap((g) => [g.text, ...glossTexts(g.subsenses || [])]).filter((t) => t?.trim())
}
const meaningTexts = computed(() => (form.value ? form.value.parts_of_speech.flatMap((p) => glossTexts(p.glosses)) : []))
const findingSynonyms = ref(false)
async function suggestSynonyms() {
  findingSynonyms.value = true
  try {
    const found = await api.post('/synonyms/suggest', {
      texts: meaningTexts.value, kind: form.value.kind, headword: form.value.headword,
      exclude_id: isNew.value ? null : Number(route.params.id),
    })
    const before = form.value.synonyms.length
    found.forEach(addSynonym)
    const added = form.value.synonyms.length - before
    toast(added ? `Added ${added} ${added === 1 ? 'synonym' : 'synonyms'}` : 'No other words with the same meaning', { kind: added ? 'success' : 'info' })
  } catch (e) {
    toast('Could not look for synonyms', { kind: 'error', subtitle: e.message })
  } finally {
    findingSynonyms.value = false
  }
}

// --- cognates: a tree of rows; a row's `parent` is the `_key` of the row it sits under
const cognateRows = computed(() => cognateTree(form.value?.cognates || []))
const languageKey = (name) => String(name || '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().replace(/\./g, ' ').replace(/\s+/g, ' ').trim()
function cognateLink(c) {
  if (c._custom) return safeUrl(c.url)
  const k = languageKey(c.language)
  const lang = store.meta.languages.find((l) => [l.name, ...l.aliases].some((n) => languageKey(n) === k))
  return c.form.trim() && c.language.trim() ? wiktionaryUrl(lang || c.language, c.form) : ''
}
const shortLink = (url) => decodeURIComponent(url.replace(/^https?:\/\/(www\.)?/, ''))
const openLine = (row) => {
  row._open = true
  focusOn(`[data-line="${row._key}"] input`)
}
const closeLine = (row) => {
  row._open = false
  focusOn(`[data-line="${row._key}"] .summary`)
}
function addCognate(parent = null) {
  const row = newCognate(parent?._key ?? null)
  const list = form.value.cognates
  if (parent) {
    // after the parent's last descendant, so it shows as the last child
    const tree = cognateTree(list)
    const at = tree.findIndex((t) => t.row === parent)
    let end = at + 1
    while (end < tree.length && tree[end].depth > tree[at].depth) end++
    const before = tree[end - 1].row
    list.splice(list.indexOf(before) + 1, 0, row)
  } else {
    list.push(row)
  }
  openLine(row)
}
const descendants = (c) => {
  const out = []
  const walk = (k) => form.value.cognates.filter((x) => x.parent === k).forEach((x) => { out.push(x); walk(x._key) })
  walk(c._key)
  return out
}
async function removeCognate(c) {
  const under = descendants(c)
  if (under.length) {
    const ok = await askConfirm({
      title: `Remove “${c.form || 'this cognate'}” and the ${under.length} under it?`,
      body: 'This takes effect when you save the entry.',
      confirmText: 'Remove',
      danger: true,
    })
    if (!ok) return
  }
  const gone = new Set([c, ...under])
  form.value.cognates = form.value.cognates.filter((x) => !gone.has(x))
}
function siblings(c) {
  return form.value.cognates.filter((x) => (x.parent ?? null) === (c.parent ?? null))
}
function moveCognate(c, step) {
  const sibs = siblings(c)
  const other = sibs[sibs.indexOf(c) + step]
  if (!other) return
  const list = form.value.cognates
  const a = list.indexOf(c)
  const b = list.indexOf(other)
  list[a] = other
  list[b] = c
}
const cognateActions = (c) => [
  { label: 'Add a cognate under it', icon: 'Add', run: () => addCognate(c) },
  { label: c._custom ? 'Link to Wiktionary again' : 'Use a link of my own', icon: 'Link', run: () => { c._custom = !c._custom; c._open = true } },
  { label: 'Move up', icon: 'ArrowUp', disabled: siblings(c)[0] === c, run: () => moveCognate(c, -1) },
  { label: 'Move down', icon: 'ArrowDown', disabled: siblings(c).at(-1) === c, run: () => moveCognate(c, 1) },
  { label: 'Remove', icon: 'TrashCan', danger: true, run: () => removeCognate(c) },
]
// --- see also: links to articles of the wiki and to other sites, with optional labels
// One field takes both: the title of an article, or an address
function asUrl(text) {
  const t = text.trim()
  if (/^https?:\/\/\S+$/i.test(t)) return t
  return /^[\w-]+(\.[\w-]+)+(\/\S*)?$/.test(t) ? `https://${t}` : ''
}
const typedAddress = (text) => (asUrl(text) ? { url: asUrl(text) } : null)
function addSeeAlso(option) {
  const row = newSeeAlso(option.article, option.url)
  form.value.see_also.push(row)
  if (row._open) openLine(row) // to give the address a label
}
async function findArticles(q) {
  const url = asUrl(q)
  if (url) return [{ value: url, label: `Link to ${shortLink(url)}`, url }]
  const taken = new Set(form.value.see_also.map((l) => l.article?.id))
  const page = await api.get('/wiki/articles', { q, limit: 12 })
  return page.items.filter((a) => !taken.has(a.id)).map((a) => ({ value: a.id, label: a.title, hint: a.excerpt.slice(0, 80), article: a }))
}
function moveSeeAlso(l, step) {
  const list = form.value.see_also
  const a = list.indexOf(l)
  const b = a + step
  if (b < 0 || b >= list.length) return
  ;[list[a], list[b]] = [list[b], list[a]]
}
function removeSeeAlso(l) {
  form.value.see_also = form.value.see_also.filter((x) => x !== l)
}
const seeAlsoActions = (l, i) => [
  { label: 'Move up', icon: 'ArrowUp', disabled: i === 0, run: () => moveSeeAlso(l, -1) },
  { label: 'Move down', icon: 'ArrowDown', disabled: i === form.value.see_also.length - 1, run: () => moveSeeAlso(l, 1) },
  { label: 'Remove', icon: 'TrashCan', danger: true, run: () => removeSeeAlso(l) },
]
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`

// Read the etymology's text: link the words it mentions and note the languages it starts with
async function fillFromText() {
  filling.value = true
  const text = form.value.etymology
  try {
    const [words, languages] = await Promise.all([
      api.post('/etymology/suggest', { text, exclude_id: isNew.value ? null : Number(route.params.id) }),
      api.post('/etymology/languages', { text }),
    ])
    const before = form.value.etymology_links.length
    words.forEach(addLink)
    const linked = form.value.etymology_links.length - before
    const noted = languages.filter(addBorrowing).length
    const added = [linked && plural(linked, 'word', 'words'), noted && plural(noted, 'language', 'languages')].filter(Boolean)
    toast(added.length ? `Added ${added.join(' and ')}` : 'Nothing new found in the etymology', { kind: added.length ? 'success' : 'info' })
  } catch (e) {
    toast('Could not read the etymology', { kind: 'error', subtitle: e.message })
  } finally {
    filling.value = false
  }
}

// Words in other languages in the etymology, and whether they will link to Wiktionary.
// The server answers from what it already knows and checks new pages in the background, so
// while some are unchecked the preview asks again a few times.
const wikiWords = ref([]) // [{ form, language, url, status: linked | missing | unchecked }]
let wikiTimer = null
let wikiAbort = null
function fetchWikiWords(text, retries) {
  wikiAbort?.abort()
  const controller = (wikiAbort = new AbortController())
  api.post('/etymology/wiktionary', { text }, { signal: controller.signal })
    .then((words) => {
      if (controller.signal.aborted) return
      wikiWords.value = words
      if (retries > 0 && words.some((w) => w.status === 'unchecked')) {
        wikiTimer = setTimeout(() => fetchWikiWords(text, retries - 1), 4000)
      }
    })
    .catch(() => {
      // only a preview (or replaced by a newer one): the entry page shows what links
    })
}
watch(() => form.value?.etymology, (text) => {
  clearTimeout(wikiTimer)
  wikiAbort?.abort()
  if (!text?.trim()) {
    wikiWords.value = []
    return
  }
  wikiTimer = setTimeout(() => fetchWikiWords(text, 3), 1200)
})
onBeforeUnmount(() => {
  clearTimeout(wikiTimer)
  wikiAbort?.abort()
})

const notesHtml = computed(() => renderMarkdown(form.value?.notes))

// Someone else saved this entry after it was opened here: the save was refused.
const conflict = ref(false)

async function save({ overwrite = false } = {}) {
  if (saving.value || !form.value) return
  // Ctrl+S while adding something: take what is typed there
  if (document.activeElement?.closest('.add-picker')) document.activeElement.blur()
  error.value = validate(form.value) || (isNew.value ? idProblem.value : '')
  conflict.value = false
  if (error.value) {
    openInvalid(form.value)
    return
  }
  saving.value = true
  try {
    const payload = toPayload(form.value, store.meta)
    if (overwrite) payload.base_updated_at = null
    const saved = isNew.value
      ? await api.post('/entries', { ...payload, id: chosenId.value })
      : await api.put(`/entries/${route.params.id}`, payload)
    form.value = toForm(saved)
    // compare against this very form: rows get fresh keys each time a form is built
    original.value = JSON.stringify(toPayload(form.value, store.meta))
    loadMeta() // tag counts, new labels
    store.listVersion++
    toast(isNew.value ? `Added ${oderian(saved.headword)}` : `Saved ${oderian(saved.headword)}`)
    router.push({ name: 'entry', params: { id: saved.id } })
  } catch (e) {
    error.value = e.message
    conflict.value = e.code === 'conflict' && !isNew.value
    if (e.status === 401) store.signInOpen = true
  } finally {
    saving.value = false
  }
}

async function loadLatest() {
  const ok = await askConfirm({
    label: 'Someone else’s changes',
    title: 'Load the latest version?',
    body: 'Your changes in this form will be lost. To keep something, copy it first.',
    confirmText: 'Load latest',
    cancelText: 'Keep editing',
    danger: true,
  })
  if (ok) {
    conflict.value = false
    await load()
  }
}
function viewLatest() {
  window.open(router.resolve({ name: 'entry', params: { id: route.params.id } }).href, '_blank', 'noopener')
}

async function remove() {
  try {
    await api.delete(`/entries/${route.params.id}`)
    original.value = JSON.stringify(toPayload(form.value, store.meta)) // not dirty any more
    confirmDelete.value = false
    toast(`Deleted ${oderian(form.value.headword)}`)
    form.value = null
    store.listVersion++
    router.push({ name: 'lexicon' })
  } catch (e) {
    error.value = e.message
  }
}

function cancel() {
  router.push(isNew.value ? { name: 'lexicon' } : { name: 'entry', params: { id: route.params.id } })
}
</script>

<template>
  <div v-if="form" ref="editor" class="editor">
    <header ref="head" class="editor-head">
      <div class="title-row">
        <h1>{{ classical(form.headword) || (isNew ? 'New entry' : '…') }}</h1>
        <p class="facts">
          <span v-if="form.headword" class="rasnas" title="In the Etruscan alphabet (generated)">{{ toRasnas(classical(form.headword)) }}</span>
          <span v-if="!isNew">#{{ route.params.id }}</span>
          <span v-else-if="!choosingId && idCheck">will be #{{ idCheck.next_free }} · <button type="button" class="text-button" @click="choosingId = true; focusOn('#e-id')">change</button></span>
          <span v-if="spanSummary" class="when" title="From its meanings"><PeriodTimeline :first="span.first" :last="span.last" />{{ spanSummary }}</span>
          <em v-if="dirty">Unsaved changes</em>
        </p>
        <div class="buttons">
          <button class="cds--btn cds--btn--ghost cds--btn--md" type="button" @click="cancel">Cancel</button>
          <button class="cds--btn cds--btn--primary cds--btn--md" type="button" :disabled="saving" title="Save (Ctrl+S)" @click="save">{{ saving ? 'Saving…' : 'Save' }}</button>
        </div>
      </div>
      <nav class="sections" aria-label="Parts of the form">
        <button v-for="s in sections" :key="s.id" type="button" :class="{ on: current === s.id }" :aria-current="current === s.id || undefined" @click="goTo(s.id)">{{ s.label }} <span v-if="s.count" class="count">{{ s.count }}</span></button>
      </nav>
    </header>

    <div v-if="error" class="cds--inline-notification cds--inline-notification--error cds--inline-notification--low-contrast form-error" role="alert">
      <div class="cds--inline-notification__details"><div class="cds--inline-notification__text-wrapper">
        <div class="cds--inline-notification__title">Not saved</div>
        <div class="cds--inline-notification__subtitle">{{ error }}</div>
        <div v-if="conflict" class="conflict-actions">
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="viewLatest">See their version<CdsIcon name="Launch" class="ext" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="loadLatest">Load the latest version</button>
          <button type="button" class="cds--btn cds--btn--danger--ghost cds--btn--sm" @click="save({ overwrite: true })">Save mine anyway</button>
        </div>
      </div></div>
    </div>

    <section class="card" data-section="word" aria-label="Word">
      <div class="word-row">
        <div class="grow">
          <label class="cds--label" for="e-headword">{{ form.kind === 'affix' ? 'Affix, with its hyphen' : 'Word' }}</label>
          <input id="e-headword" v-model="form.headword" @change="form.headword = classical(form.headword)" class="cds--text-input headword-input" title="sraumnas" :placeholder="form.kind === 'affix' ? 'eti-, -tis' : 'sraumnas'" required autocomplete="off" spellcheck="false" />
        </div>
        <div class="kind" role="radiogroup" aria-labelledby="e-kind">
          <span id="e-kind" class="cds--label">Kind</span>
          <div class="switch">
            <label v-for="k in [{ value: 'word', label: 'Word' }, { value: 'affix', label: 'Affix' }]" :key="k.value">
              <input v-model="form.kind" type="radio" name="e-kind" :value="k.value" class="visually-hidden" /><span>{{ k.label }}</span>
            </label>
          </div>
        </div>
      </div>
      <div class="word-row">
        <div class="grow">
          <label class="cds--label" for="e-forms">Other forms</label>
          <input id="e-forms" v-model="form.forms" @change="form.forms = classical(form.forms)" class="cds--text-input" autocomplete="off" spellcheck="false" :placeholder="form.kind === 'affix' ? 'e.g. -i, -us, -u' : 'other spellings, separated by commas'" />
          <div v-if="form.kind === 'affix'" class="cds--form__helper-text">Notation such as -(i)kas or -{t,d}am is understood when linking etymologies.</div>
        </div>
        <div class="coined">
          <label class="cds--label" for="e-date">Coined on</label>
          <input id="e-date" v-model="form.date_added" type="date" class="cds--text-input" title="deinas" />
        </div>
      </div>
      <div class="varieties">
        <div v-for="v in form.variety_forms" :key="v.variety_id" class="variety">
          <label :for="`e-variety-${v.variety_id}`">{{ v.variety }}</label>
          <input :id="`e-variety-${v.variety_id}`" v-model="v.forms" @change="v.forms = classical(v.forms)" class="cds--text-input" autocomplete="off" spellcheck="false" placeholder="forms in this variety, separated by commas" />
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--md cds--btn--icon-only" :title="`Remove ${v.variety}`" :aria-label="`Remove ${v.variety}`" @click="without(form.variety_forms, v)"><CdsIcon name="Close" /></button>
        </div>
        <div v-if="form.varieties.length">
          <span class="cds--label">Belongs to</span>
          <div class="chips">
            <EditChip v-for="v in form.varieties" :key="v.id" :name="v.name" @remove="without(form.varieties, v)">{{ v.name }}</EditChip>
          </div>
          <div class="cds--form__helper-text">Not a word of standard Oderian. For a meaning that only a variety has, open the meaning.</div>
        </div>
        <div class="chips">
          <VarietyPicker label="Form in a variety" name="Add a form in a variety of Oderian" :taken="form.variety_forms.map((v) => v.variety_id)" @pick="addVarietyForms" />
          <VarietyPicker label="Belongs to a variety" name="Add a variety of Oderian this belongs to" :taken="form.varieties.map((v) => v.id)" @pick="(v) => form.varieties.push(v)" />
        </div>
      </div>
      <div v-if="isNew && choosingId" class="id-field">
        <label class="cds--label" for="e-id">Number</label>
        <div class="id-input">
          <span class="hash" aria-hidden="true">#</span>
          <input
            id="e-id"
            v-model.trim="form.id"
            class="cds--text-input mono"
            :class="{ 'cds--text-input--invalid': idProblem }"
            inputmode="numeric"
            autocomplete="off"
            :placeholder="idCheck ? String(idCheck.next_free) : ''"
            :aria-invalid="!!idProblem || null"
            aria-describedby="e-id-help"
          />
        </div>
        <div id="e-id-help" class="id-help" :class="{ bad: idProblem, good: !idProblem && chosenId && idCheck?.id === chosenId && idCheck.available }" aria-live="polite">
          <template v-if="idProblem">
            {{ idProblem }}
            <RouterLink v-if="idCheck?.taken_by && chosenId && idCheck.id === chosenId" :to="{ name: 'entry', params: { id: chosenId } }" target="_blank">Open it</RouterLink>
          </template>
          <template v-else-if="chosenId && idCheck?.id === chosenId">#{{ chosenId }} is free</template>
          <template v-else-if="chosenId">Checking…</template>
          <template v-else>Leave empty for the next free number{{ idCheck ? ` (#${idCheck.next_free})` : '' }}.</template>
        </div>
      </div>
    </section>

    <section class="card" data-section="meanings">
      <div class="card-head">
        <h2 class="cds--type-heading-02">Meanings</h2>
        <button type="button" class="text-button" title="For a word that is, say, both a noun and a verb, with the same etymology" @click="addPos">+ Part of speech</button>
      </div>
      <div v-for="(p, pi) in form.parts_of_speech" :key="p._key" class="pos">
        <div class="pos-fields">
          <AppDropdown :id="`p-pos-${p._key}`" v-model="p.pos" label="Part of speech" title="aktis" :options="[{ value: '', label: '— unknown' }, ...meta.pos]" />
          <AppDropdown v-if="hasGender(p)" :id="`p-g-${p._key}`" v-model="p.gender" label="Gender" title="bugatis" :options="[{ value: '', label: '—' }, ...meta.genders]" />
          <AppDropdown v-if="hasValency(p)" :id="`p-t-${p._key}`" v-model="p.transitivity" label="Transitivity" title="bugatis" :options="[{ value: '', label: '—' }, ...meta.transitivities]" />
          <AppDropdown v-if="hasStem(p)" :id="`p-s-${p._key}`" v-model="p.stem" label="Stem" title="qrtus" :options="[{ value: '', label: '—' }, ...meta.stems]" />
          <div>
            <label class="cds--label" :for="`p-i-${p._key}`">Irregular stem / forms</label>
            <input :id="`p-i-${p._key}`" v-model="p.inflection_notes" class="cds--text-input mono" title="nsaditis" placeholder="e.g. fatar·" />
          </div>
          <ActionMenu v-if="form.parts_of_speech.length > 1" class="pos-menu" :items="posActions(pi)" :label="`Actions for ${p.pos || 'this part of speech'}`" />
        </div>
        <GlossEditor :glosses="p.glosses" />
        <button type="button" class="text-button add-gloss" @click="addGloss(p)">+ Add meaning</button>
      </div>
    </section>

    <section class="card" data-section="etymology">
      <div class="card-head">
        <h2 class="cds--type-heading-02"><label for="e-ety">Etymology</label></h2>
        <button type="button" class="text-button" title="Link the words named in the text, and note the languages it comes from" :disabled="!form.etymology.trim() || filling" @click="fillFromText"><CdsIcon name="MagicWand" />{{ filling ? 'Reading…' : 'Fill in from text' }}</button>
      </div>
      <div>
        <textarea id="e-ety" v-model="form.etymology" class="cds--text-area" rows="2" placeholder='e.g. talkā "collective effort" + -ēnas' aria-describedby="e-ety-wiki"></textarea>
        <div id="e-ety-wiki" class="wiki-preview cds--form__helper-text" aria-live="polite">
          <template v-if="wikiWords.length">
            <span class="wiki-label">On Wiktionary:</span>
            <span v-for="(w, i) in wikiWords" :key="i" class="wiki-item" :class="w.status">
              <a v-if="w.status === 'linked'" :href="w.url" target="_blank" rel="noopener noreferrer" class="wiki-form" :title="`${w.language} ${w.form} on Wiktionary`">{{ w.form }}<CdsIcon name="Launch" class="ext" /><span class="visually-hidden"> (opens in a new tab)</span></a>
              <span v-else class="wiki-form" :title="w.status === 'missing' ? 'Wiktionary has no page for this: it stays plain text' : 'Not checked yet: it is checked when you save'">{{ w.form }}</span>
              <span class="wiki-lang">{{ w.language }}</span>
              <span v-if="w.status === 'missing'" class="wiki-status">no page</span>
              <span v-else-if="w.status === 'unchecked'" class="wiki-status">not checked yet</span>
            </span>
          </template>
        </div>
      </div>
      <!-- those with something in them are rows; the others wait as buttons on the last line -->
      <div class="rows">
        <div v-for="k in linkKinds" :key="k.label" class="row" :class="{ empty: !form.etymology_links.some((l) => l.derived === k.derived) }">
          <span class="row-label" :title="k.title">{{ k.label }}</span>
          <div class="chips">
            <EditChip v-for="l in form.etymology_links.filter((x) => x.derived === k.derived)" :key="l.id" :name="l.headword" :items="linkActions(l)" @remove="without(form.etymology_links, l)"><strong>{{ l.headword }}{{ superscript(l.homonym) }}</strong> {{ l.gloss }}</EditChip>
            <AddPicker :label="form.etymology_links.some((l) => l.derived === k.derived) ? 'Word' : k.label" :name="k.name" placeholder="type its spelling" :search="findEntries" @pick="(o) => addLink({ ...o.entry, derived: k.derived })" />
          </div>
        </div>
        <div class="row" :class="{ empty: !form.borrowings.length }">
          <span class="row-label" title="The languages it was inherited, borrowed or calqued from">Source language</span>
          <div class="chips">
            <EditChip v-for="b in form.borrowings" :key="b._key" :name="b.language" :items="borrowingActions(b)" @remove="without(form.borrowings, b)">{{ borrowingKinds.find((k) => k.value === b.kind)?.label }} <b>{{ b.language }}</b></EditChip>
            <AddPicker :label="form.borrowings.length ? 'Language' : 'Source language'" name="Add a source language" placeholder="e.g. latin" :options="sourceLanguages" :create-label="(t) => `Add “${t}” as a new language`" :keep="typedLanguage" @pick="pickBorrowing" />
          </div>
        </div>
        <div class="row" :class="{ empty: !form.roots.length }">
          <span class="row-label" title="The PIE root it goes back to, to find all words from that root">Root</span>
          <div class="chips">
            <EditChip v-for="r in form.roots" :key="r.id" :name="r.form" @remove="without(form.roots, r)"><strong><em>{{ r.form }}</em></strong> {{ r.meaning }}</EditChip>
            <AddPicker label="Root" name="Add a root" placeholder="h₂wes-, or h₃ed- to smell" :search="findRoots" @pick="addRoot" />
          </div>
        </div>
      </div>
    </section>

    <section class="card" data-section="related">
      <div class="card-head">
        <h2 class="cds--type-heading-02">Related</h2>
        <button type="button" class="text-button" title="Find words with the same meaning" :disabled="!meaningTexts.length || findingSynonyms" @click="suggestSynonyms"><CdsIcon name="MagicWand" />{{ findingSynonyms ? 'Looking…' : 'Find synonyms' }}</button>
      </div>
      <div class="rows">
        <div class="row" :class="{ empty: !form.synonyms.length }">
          <span class="row-label" title="Linked both ways: this word also shows on its synonyms’ pages">Synonyms</span>
          <div class="chips">
            <EditChip v-for="l in form.synonyms" :key="l.id" :name="l.headword" @remove="without(form.synonyms, l)"><strong>{{ l.headword }}{{ superscript(l.homonym) }}</strong> {{ l.gloss }}</EditChip>
            <AddPicker label="Synonym" name="Add a synonym" placeholder="type its spelling" :search="findSynonyms" @pick="(o) => addSynonym(o.entry)" />
          </div>
        </div>

        <div class="row" :class="{ empty: !form.cognates.length }">
          <span class="row-label" title="Related words in other languages">Cognates</span>
          <div class="lines">
            <ul v-if="cognateRows.length">
              <li v-for="{ row: c, depth } in cognateRows" :key="c._key" :data-line="c._key" :style="{ '--depth': depth }">
                <div class="line" :class="{ open: c._open }">
                  <button v-if="!c._open" type="button" class="summary" aria-expanded="false" @click="openLine(c)">
                    <CdsIcon name="ChevronRight" class="chevron" />
                    <span>{{ c.language || 'language?' }} <em class="foreign">{{ c.form || 'form?' }}</em> <span class="quiet">{{ c.gloss }}</span></span>
                  </button>
                  <template v-else>
                    <button type="button" class="close" aria-expanded="true" title="Close" :aria-label="`Close ${c.form || 'this cognate'}`" @click="closeLine(c)"><CdsIcon name="ChevronDown" class="chevron" /></button>
                    <div class="line-fields">
                      <AppCombobox v-model="c.language" :options="allLanguages" :new-hint="newLanguage" :aria-label="`Language of cognate ${c.form || ''}`" placeholder="language" />
                      <input v-model="c.form" class="cds--text-input foreign" :aria-label="`Cognate form in ${c.language || 'this language'}`" placeholder="form, e.g. *abūl" title="A form starting with * (or in a Proto- language) links to Wiktionary’s reconstruction page" autocomplete="off" spellcheck="false" />
                      <input v-model="c.gloss" class="cds--text-input" :aria-label="`Meaning of ${c.form || 'the cognate'}`" placeholder="meaning" autocomplete="off" />
                      <input v-if="c._custom" v-model="c.url" class="cds--text-input all" type="url" :aria-label="`Custom link for ${c.form || 'the cognate'}`" placeholder="https://…" autocomplete="off" spellcheck="false" />
                      <div class="link all">
                        <a v-if="cognateLink(c)" :href="cognateLink(c)" target="_blank" rel="noopener noreferrer" title="Check the link (opens in a new tab)">{{ shortLink(cognateLink(c)) }}<CdsIcon name="Launch" class="ext" /></a>
                        <span v-else-if="c._custom && c.url.trim()" class="bad">A link must start with https://</span>
                        <span v-else>{{ c._custom ? 'Paste a link' : 'Links to Wiktionary once the language and form are filled in' }}</span>
                      </div>
                    </div>
                  </template>
                  <ActionMenu :items="cognateActions(c)" :label="`Actions for ${c.form || 'this cognate'}`" />
                </div>
              </li>
            </ul>
            <button type="button" class="add-chip" title="A related word in another language" @click="addCognate()">+ Cognate</button>
          </div>
        </div>

        <div class="row" :class="{ empty: !form.see_also.length }">
          <span class="row-label" title="Articles about this word or its concept, in the wiki or elsewhere">See also</span>
          <div class="lines">
            <ul v-if="form.see_also.length">
              <li v-for="(l, i) in form.see_also" :key="l._key" :data-line="l._key">
                <div class="line" :class="{ open: l._open }">
                  <button v-if="!l._open" type="button" class="summary" aria-expanded="false" @click="openLine(l)">
                    <CdsIcon name="ChevronRight" class="chevron" />
                    <span class="see">{{ l.label || l.article?.title || shortLink(l.url) || 'link?' }} <span v-if="l.article || l.label" class="quiet">{{ l.article ? 'wiki article' : shortLink(l.url) }}</span></span>
                  </button>
                  <template v-else>
                    <button type="button" class="close" aria-expanded="true" title="Close" :aria-label="`Close link ${i + 1}`" @click="closeLine(l)"><CdsIcon name="ChevronDown" class="chevron" /></button>
                    <div class="line-fields two">
                      <input v-model="l.label" class="cds--text-input" :aria-label="`Label of link ${i + 1}`" :placeholder="l.article ? l.article.title : 'label (optional)'" title="Without a label, the article’s title or the site’s address is shown" autocomplete="off" />
                      <span v-if="l.article" class="article"><CdsIcon name="Document" /><RouterLink :to="{ name: 'wiki-article', params: { slug: l.article.slug } }" target="_blank">{{ l.article.title }}</RouterLink></span>
                      <input v-else v-model="l.url" class="cds--text-input" type="url" :aria-label="`Address of link ${i + 1}`" placeholder="https://…" autocomplete="off" spellcheck="false" />
                      <div v-if="!l.article" class="link all">
                        <a v-if="safeUrl(l.url)" :href="safeUrl(l.url)" target="_blank" rel="noopener noreferrer" title="Check the link (opens in a new tab)">{{ shortLink(safeUrl(l.url)) }}<CdsIcon name="Launch" class="ext" /></a>
                        <span v-else-if="l.url.trim()" class="bad">A link must start with https://</span>
                        <span v-else>Paste a link</span>
                      </div>
                    </div>
                  </template>
                  <ActionMenu :items="seeAlsoActions(l, i)" :label="`Actions for ${l.label || l.article?.title || 'this link'}`" />
                </div>
              </li>
            </ul>
            <AddPicker :label="form.see_also.length ? 'Article or link' : 'See also'" name="Add an article or a link" placeholder="wiki article, or https://…" :search="findArticles" :keep="typedAddress" @pick="addSeeAlso" />
          </div>
        </div>
      </div>
    </section>

    <section class="card" data-section="notes">
      <div class="card-head">
        <h2 class="cds--type-heading-02">Notes</h2>
        <div v-if="showNotes" class="cds--toggle">
          <input id="notes-preview" v-model="previewNotes" class="cds--toggle__button" type="checkbox" />
          <label class="cds--toggle__label" for="notes-preview">
            <span class="cds--toggle__label-text visually-hidden">Preview</span>
            <span class="cds--toggle__appearance">
              <span class="cds--toggle__switch"></span>
              <span class="cds--toggle__text">Preview</span>
            </span>
          </label>
        </div>
      </div>
      <template v-if="showNotes">
        <div v-if="previewNotes" class="notes-preview" v-html="notesHtml || '<em>Nothing to preview.</em>'"></div>
        <textarea v-else id="e-notes" v-model="form.notes" class="cds--text-area" rows="5" aria-label="Notes" placeholder="Usage, history, cultural background… Markdown works: *italic*, **bold**, lists."></textarea>
      </template>
      <div v-if="showReview" class="review">
        <div class="cds--checkbox-wrapper">
          <input id="e-review" v-model="form.needs_review" class="cds--checkbox" type="checkbox" />
          <label for="e-review" class="cds--checkbox-label"><span class="cds--checkbox-label-text">Needs review (only editors see this)</span></label>
        </div>
        <textarea id="e-rnote" v-model="form.review_note" class="cds--text-area" rows="2" aria-label="What to check" placeholder="What to check"></textarea>
      </div>
      <div v-if="!showNotes || !showReview" class="chips">
        <button v-if="!showNotes" type="button" class="add-chip" @click="showNotes = true; focusOn('#e-notes')">+ Note</button>
        <button v-if="!showReview" type="button" class="add-chip" title="Only editors see this" @click="showReview = form.needs_review = true; focusOn('#e-rnote')">+ Flag for review</button>
      </div>
    </section>

    <button v-if="!isNew" type="button" class="cds--btn cds--btn--danger--ghost cds--btn--md" @click="confirmDelete = true">Delete entry</button>

    <cds-modal :open="confirmDelete" size="xs" alert @cds-modal-closed="confirmDelete = false">
      <cds-modal-header>
        <cds-modal-close-button></cds-modal-close-button>
        <cds-modal-label>Delete entry</cds-modal-label>
        <cds-modal-heading>Delete “{{ form.headword }}”?</cds-modal-heading>
      </cds-modal-header>
      <cds-modal-body><p>The entry, all its meanings and examples will be removed. A snapshot is kept in the revision log.</p></cds-modal-body>
      <cds-modal-footer>
        <cds-modal-footer-button kind="secondary" data-modal-close>Cancel</cds-modal-footer-button>
        <cds-modal-footer-button kind="danger" @click="remove">Delete</cds-modal-footer-button>
      </cds-modal-footer>
    </cds-modal>
  </div>
  <div v-else class="loading"><cds-loading active></cds-loading></div>
</template>

<style scoped lang="scss">
.editor {
  /* it lives in the word list's side pane: its layout follows the pane's width, not the window's */
  container: editor / inline-size;
  max-width: 76rem;
  margin: 0 auto;
  padding: 0 1.5rem 6rem;
}
.editor-head {
  position: sticky;
  top: 0; /* the pane scrolls */
  z-index: 20;
  background: var(--cds-background);
  border-bottom: 1px solid var(--cds-border-subtle-01);
  margin-bottom: 1rem;
}
.title-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 0.25rem 1rem;
  padding-top: 0.75rem;
  h1 {
    font-family: var(--garina-serif);
    font-size: 1.5rem;
    font-weight: 600;
    line-height: 1.3;
    overflow-wrap: anywhere;
  }
}
.facts {
  flex: 1 1 12rem;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0 0.875rem;
  font-size: 0.75rem;
  color: var(--cds-text-secondary);
  .rasnas { font-size: 1rem; }
  em { font-style: italic; }
}
.when {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
}
.buttons {
  display: flex;
}
.buttons .cds--btn {
  min-width: 0;
  padding-inline: 1rem;
}
.sections {
  display: flex;
  gap: 1.25rem;
  overflow-x: auto;
  button {
    padding: 0.625rem 0 0.5rem;
    border: 0;
    border-bottom: 2px solid transparent;
    background: none;
    color: var(--cds-text-secondary);
    font: inherit;
    font-size: 0.875rem;
    white-space: nowrap;
    cursor: pointer;
    &:hover { color: var(--cds-text-primary); }
    &:focus-visible { outline: 2px solid var(--cds-focus); outline-offset: -2px; }
    &.on { color: var(--cds-text-primary); border-color: var(--cds-border-interactive); }
  }
}
.count {
  margin-left: 0.125rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
.text-button {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.25rem 0;
  border: 0;
  background: none;
  color: var(--cds-link-primary);
  font: inherit;
  cursor: pointer;
  &:hover { text-decoration: underline; }
  &:focus-visible { outline: 2px solid var(--cds-focus); }
  &:disabled { color: var(--cds-text-disabled); cursor: not-allowed; text-decoration: none; }
}
.facts .text-button {
  padding: 0;
}
.conflict-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  margin: 0.5rem 0 0 -1rem;
}
.conflict-actions .ext {
  width: 0.75rem;
  height: 0.75rem;
  margin-left: 0.25rem;
}
.form-error {
  max-width: none;
  margin-bottom: 1.5rem;
  white-space: pre-line;
}
.card {
  background: var(--cds-layer-01);
  padding: 1.25rem 1.5rem 1.5rem;
  margin-bottom: 0.75rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  --dd-bg: var(--cds-field-02, var(--cds-background));
  --dd-bg-hover: var(--cds-field-hover-02, var(--cds-field-hover));
  :deep(.cds--text-input),
  :deep(.cds--text-area) {
    background: var(--cds-field-02, var(--cds-background));
  }
  :deep(.cds--text-area) {
    padding: 0.6875rem 1rem;
  }
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 1rem;
}
.word-row {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
}
.grow {
  flex: 1 1 16rem;
  min-width: 0;
}
.headword-input {
  font-family: var(--garina-serif);
  font-size: 1.5rem;
  height: 3rem;
}
.coined {
  flex: 0 0 11rem;
}
.kind {
  flex: 0 0 11rem;
  min-width: 0;
}
.switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  span {
    display: grid;
    place-items: center;
    height: 3rem;
    border: 1px solid var(--cds-border-inverse);
    cursor: pointer;
  }
  label:last-child span { border-left: 0; }
  input:checked + span { background: var(--cds-layer-selected-inverse); color: var(--cds-text-inverse); }
  input:focus-visible + span { outline: 2px solid var(--cds-focus); outline-offset: 1px; }
}
.varieties {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 0.5rem;
}
.variety {
  display: grid;
  grid-template-columns: minmax(4rem, 8rem) minmax(0, 1fr) auto;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  label { overflow-wrap: anywhere; }
}
.id-field {
  max-width: 20rem;
}
.id-input {
  position: relative;
}
.id-input .hash {
  position: absolute;
  left: 0.75rem;
  top: 50%;
  transform: translateY(-50%);
  color: var(--cds-text-helper);
  font-family: var(--garina-mono);
  pointer-events: none;
}
.id-input .cds--text-input {
  padding-left: 1.75rem;
}
.id-help {
  margin-top: 0.25rem;
  font-size: 0.75rem;
  line-height: 1.35;
  color: var(--cds-text-helper);
}
.id-help.good {
  color: var(--cds-support-success, var(--cds-text-helper));
}
.id-help.bad {
  color: var(--cds-text-error);
}
.pos {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  & + & { padding-top: 1.25rem; border-top: 1px solid var(--cds-border-strong-01); }
}
.pos-fields {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 0.75rem 1rem;
  > * { flex: 1 1 9rem; min-width: 0; }
  > .pos-menu { flex: 0 0 auto; height: 2.5rem; margin-left: -0.5rem; }
}
.add-gloss {
  align-self: flex-start;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
}
.rows {
  display: flex;
  flex-wrap: wrap;
  gap: 0 0.375rem;
}
.row {
  flex: 0 0 100%;
  display: grid;
  grid-template-columns: 8rem minmax(0, 1fr);
  gap: 0.25rem 1rem;
  padding: 0.625rem 0;
  border-top: 1px solid var(--cds-border-subtle-01);
}
.row-label {
  padding-top: 0.25rem;
  color: var(--cds-text-secondary);
}
.row.empty {
  order: 1;
  flex: 0 1 auto;
  display: block;
  padding-bottom: 0;
  border-top: 0;
  .row-label { display: none; }
}
.lines ul {
  margin: 0 0 0.375rem;
  padding: 0;
  list-style: none;
}
.lines li {
  padding-left: calc(var(--depth, 0) * 1.5rem);
}
.line {
  display: flex;
  align-items: flex-start;
  gap: 0.25rem;
  &.open { padding: 0.25rem 0 0.5rem; }
}
.summary,
.close {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 2rem;
  padding: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  text-align: left;
  cursor: pointer;
  &:hover { background: var(--cds-layer-hover-01); }
  &:focus-visible { outline: 2px solid var(--cds-focus); outline-offset: -2px; }
}
.summary {
  flex: 1;
  min-width: 0;
}
.see {
  overflow-wrap: anywhere;
}
.close,
.line.open :deep(.dots) {
  height: 2.5rem;
}
.chevron {
  flex: 0 0 auto;
  color: var(--cds-icon-secondary);
}
.foreign {
  font-family: var(--garina-serif);
  font-style: italic;
  font-size: 1rem;
}
.quiet {
  color: var(--cds-text-secondary);
}
.line-fields {
  flex: 1;
  min-width: 0;
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 0.375rem;
  &.two { grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr); }
  .all { grid-column: 1 / -1; }
}
.article {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
}
.link {
  font-size: 0.75rem;
  color: var(--cds-text-helper);
  a { word-break: break-all; }
}
.link .ext {
  width: 0.75rem;
  height: 0.75rem;
  margin-left: 0.25rem;
  vertical-align: -0.1em;
}
.bad {
  color: var(--cds-text-error);
}
.wiki-preview {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  column-gap: 0.875rem;
  row-gap: 0.25rem;
}
.wiki-label {
  color: var(--cds-text-secondary);
}
.wiki-item {
  display: inline-flex;
  align-items: baseline;
  gap: 0.3125rem;
}
.wiki-form {
  font-family: var(--garina-serif);
  font-style: italic;
  font-size: 0.875rem;
  color: var(--cds-text-primary);
}
a.wiki-form {
  color: var(--cds-link-primary);
  text-decoration: none;
}
a.wiki-form:hover {
  text-decoration: underline;
}
.wiki-item.missing .wiki-form {
  color: var(--cds-text-secondary);
}
.wiki-lang {
  font-variant: small-caps;
  text-transform: lowercase;
  letter-spacing: 0.03em;
  color: var(--cds-text-secondary);
}
.wiki-status {
  color: var(--cds-text-helper);
  font-style: italic;
}
.wiki-preview .ext {
  width: 0.6875rem;
  height: 0.6875rem;
  margin-left: 0.125rem;
  opacity: 0.7;
}
.notes-preview {
  line-height: 1.6;
  min-height: 6rem;
  :deep(ul) { list-style: disc; padding-left: 1.5rem; }
  :deep(em) { font-style: italic; }
  :deep(strong) { font-weight: 600; }
}
.review {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.loading {
  display: grid;
  place-items: center;
  height: 60dvh;
}
@container editor (max-width: 40rem) {
  .title-row h1 { flex: 1; }
  .facts { order: 1; flex-basis: 100%; }
  .card { padding: 1rem; }
  .row { grid-template-columns: minmax(0, 1fr); }
  .line-fields,
  .line-fields.two { grid-template-columns: minmax(0, 1fr); }
}
</style>
