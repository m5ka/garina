<script setup>
import { setTitle } from '../lib/title.js'
import { askConfirm } from '../lib/confirm.js'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { renderMarkdown } from '../lib/markdown.js'
import { api } from '../lib/api.js'
import { store, toast, loadMeta } from '../lib/store.js'
import { toRasnas } from '../lib/rasnas.js'
import { superscript } from '../lib/format.js'
import { blankEntry, cognateTree, newCognate, newSeeAlso, newGloss, newPos, toForm, toPayload, validate } from '../lib/editing.js'
import { safeUrl, wiktionaryUrl } from '../lib/wiktionary.js'
import CdsIcon from '../components/CdsIcon.vue'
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
const suggesting = ref(false)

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
})
onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', beforeUnload)
  window.removeEventListener('keydown', onKey)
})

const meta = computed(() => store.meta)
const hasGender = (p) => meta.value.gendered_pos.includes(p.pos)
const hasValency = (p) => meta.value.verbal_pos.includes(p.pos)
const hasStem = (p) => meta.value.stemmed_pos.includes(p.pos)

// The word's own period follows from its earliest sense.
const span = computed(() => {
  const all = []
  const walk = (gs) => gs.forEach((g) => { all.push(g); walk(g.subsenses) })
  form.value?.parts_of_speech.forEach((p) => walk(p.glosses))
  const order = (slug) => meta.value.periods.find((p) => p.slug === slug)?.order ?? 99
  const first = all.reduce((a, g) => (!a || order(g.first_period) < order(a) ? g.first_period : a), null)
  const still = all.some((g) => !g.last_period)
  const last = still ? null : all.reduce((a, g) => (!a || order(g.last_period) > order(a) ? g.last_period : a), null)
  return { first, last }
})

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
  p.glosses.push(newGloss(last?.first_period))
}

// Each link is either a word this one is formed from (derived) or one only compared (“cf. crgān”).
function addLink(link) {
  if (!form.value.etymology_links.some((l) => l.id === link.id)) {
    form.value.etymology_links.push({ ...link, derived: link.derived !== false })
  }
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
  const found = await api.get('/lookup', { q, limit: 12 })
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
function focusCognate(k) {
  nextTick(() => document.querySelector(`[data-cognate="${k}"] input`)?.focus())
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
  focusCognate(row._key)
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
// --- see also: links to articles of the wiki and to other sites, with optional labels
function addSeeAlso() {
  const row = newSeeAlso()
  form.value.see_also.push(row)
  nextTick(() => document.querySelector(`[data-see="${row._key}"] input`)?.focus())
}
async function findArticles(q) {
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

async function detectLanguages() {
  try {
    const found = await api.post('/etymology/languages', { text: form.value.etymology })
    const have = new Set(form.value.borrowings.map((b) => `${b.language.toLowerCase()}|${b.kind}`))
    let added = 0
    for (const f of found) {
      if (have.has(`${f.language.toLowerCase()}|${f.kind}`)) continue
      form.value.borrowings.push({ _key: Math.random(), language: f.language, kind: f.kind })
      added++
    }
    toast(added ? `Added ${found.map((f) => f.language).join(', ')}` : 'No (new) language found at the start of the etymology', { kind: added ? 'success' : 'info' })
  } catch (e) {
    toast('Detection failed', { kind: 'error', subtitle: e.message })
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

async function suggestLinks() {
  suggesting.value = true
  try {
    const found = await api.post('/etymology/suggest', {
      text: form.value.etymology, exclude_id: isNew.value ? null : Number(route.params.id),
    })
    const before = form.value.etymology_links.length
    found.forEach(addLink)
    const added = form.value.etymology_links.length - before
    toast(added ? `Linked ${added} ${added === 1 ? 'entry' : 'entries'}` : 'No new words found in the etymology', { kind: added ? 'success' : 'info' })
  } catch (e) {
    toast('Could not look for links', { kind: 'error', subtitle: e.message })
  } finally {
    suggesting.value = false
  }
}

const notesHtml = computed(() => renderMarkdown(form.value?.notes))

// Someone else saved this entry after it was opened here: the save was refused.
const conflict = ref(false)

async function save({ overwrite = false } = {}) {
  if (saving.value || !form.value) return
  error.value = validate(form.value) || (isNew.value ? idProblem.value : '')
  conflict.value = false
  if (error.value) return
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
    toast(isNew.value ? `Added ${saved.headword}` : `Saved ${saved.headword}`)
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
    toast(`Deleted ${form.value.headword}`)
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
  <div v-if="form" class="editor">
    <header class="editor-head">
      <div>
        <p class="crumb">
          <RouterLink :to="{ name: 'lexicon' }">Lexicon</RouterLink>
          <template v-if="!isNew"> / <RouterLink :to="{ name: 'entry', params: { id: route.params.id } }">{{ form.headword || '…' }}</RouterLink></template>
        </p>
        <h1 class="cds--type-heading-04">{{ isNew ? 'New entry' : 'Edit entry' }}</h1>
      </div>
      <div class="button-row">
        <span v-if="dirty" class="unsaved">Unsaved changes</span>
        <button class="cds--btn cds--btn--secondary cds--btn--md" type="button" @click="cancel">Cancel</button>
        <button class="cds--btn cds--btn--primary cds--btn--md" type="button" :disabled="saving" title="Save (Ctrl+S)" @click="save">
          {{ saving ? 'Saving…' : 'Save' }}
        </button>
      </div>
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

    <!-- The word -->
    <section class="card">
      <div class="word-grid">
        <div class="span-2">
          <label class="cds--label" for="e-headword">{{ form.kind === 'affix' ? 'Affix (with its hyphen: eti-, -tis)' : 'Word (sraumnas)' }}</label>
          <input id="e-headword" v-model="form.headword" class="cds--text-input headword-input" required autocomplete="off" spellcheck="false" />
          <div class="cds--form__helper-text">
            <span class="rasnas preview">{{ toRasnas(form.headword) || '—' }}</span> in the Etruscan alphabet (generated)
          </div>
        </div>
        <AppDropdown id="e-kind" v-model="form.kind" label="Kind" size="lg" :options="[{ value: 'word', label: 'Word' }, { value: 'affix', label: 'Affix' }]" />
        <div v-if="!isNew" class="id-field">
          <label class="cds--label" for="e-id-fixed">Number</label>
          <input id="e-id-fixed" class="cds--text-input mono id-fixed" :value="`#${route.params.id}`" readonly aria-describedby="e-id-fixed-help" />
          <div id="e-id-fixed-help" class="id-help">An entry keeps its number.</div>
        </div>
        <div v-if="isNew" class="id-field">
          <label class="cds--label" for="e-id">Number (optional)</label>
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
        <div class="span-2">
          <label class="cds--label" for="e-forms">Other forms</label>
          <input id="e-forms" v-model="form.forms" class="cds--text-input" autocomplete="off" spellcheck="false" :placeholder="form.kind === 'affix' ? 'e.g. -i, -us, -u' : 'other spellings, separated by commas'" />
          <div class="cds--form__helper-text">Separate with commas. Affix notation such as -(i)kas or -{t,d}am is understood when linking etymologies.</div>
        </div>
        <div>
          <label class="cds--label" for="e-date">Coined on (deinas)</label>
          <input id="e-date" v-model="form.date_added" type="date" class="cds--text-input" />
        </div>
        <div>
          <span class="cds--label">Period (from its meanings)</span>
          <div class="span-preview"><PeriodTimeline :first="span.first" :last="span.last" size="lg" /></div>
        </div>
      </div>
    </section>

    <!-- Parts of speech with their meanings -->
    <section v-for="(p, pi) in form.parts_of_speech" :key="p._key" class="card pos-card">
      <div class="pos-top">
        <h2 class="cds--type-heading-02">Part of speech {{ form.parts_of_speech.length > 1 ? pi + 1 : '' }}</h2>
        <div class="button-row">
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move up" :disabled="pi === 0" @click="movePos(pi, -1)"><CdsIcon name="ArrowUp" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move down" :disabled="pi === form.parts_of_speech.length - 1" @click="movePos(pi, 1)"><CdsIcon name="ArrowDown" /></button>
          <button v-if="form.parts_of_speech.length > 1" type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="removePos(pi)"><CdsIcon name="TrashCan" />&nbsp;Remove</button>
        </div>
      </div>
      <div class="field-row">
        <AppDropdown :id="`p-pos-${p._key}`" v-model="p.pos" label="aktis · part of speech" :options="[{ value: '', label: '— unknown' }, ...meta.pos]" />
        <AppDropdown v-if="hasGender(p)" :id="`p-g-${p._key}`" v-model="p.gender" label="bugatis · gender" :options="[{ value: '', label: '—' }, ...meta.genders]" />
        <AppDropdown v-if="hasValency(p)" :id="`p-t-${p._key}`" v-model="p.transitivity" label="bugatis · transitivity" :options="[{ value: '', label: '—' }, ...meta.transitivities]" />
        <AppDropdown v-if="hasStem(p)" :id="`p-s-${p._key}`" v-model="p.stem" label="qrtus · stem" :options="[{ value: '', label: '—' }, ...meta.stems]" />
        <div class="wide">
          <label class="cds--label" :for="`p-i-${p._key}`">nsaditis · irregular stem / forms</label>
          <input :id="`p-i-${p._key}`" v-model="p.inflection_notes" class="cds--text-input mono" placeholder="e.g. fatar·" />
        </div>
      </div>

      <div class="glosses-head">
        <span class="cds--label">meinam · meanings</span>
        <span class="cols" aria-hidden="true"><span>emoji</span><span>labels</span><span>meaning</span><span>from</span><span>until</span></span>
      </div>
      <GlossEditor :glosses="p.glosses" />
      <button type="button" class="cds--btn cds--btn--tertiary cds--btn--sm add-gloss" @click="addGloss(p)"><CdsIcon name="Add" />&nbsp;Add meaning</button>
    </section>
    <button type="button" class="cds--btn cds--btn--ghost cds--btn--md add-pos" @click="form.parts_of_speech.push(newPos(''))">
      <CdsIcon name="Add" />&nbsp;Add another part of speech (same etymology)
    </button>

    <!-- Synonyms -->
    <section class="card">
      <h2 class="cds--type-heading-02">Synonyms</h2>
      <div class="links">
        <div class="link-chips">
          <button v-for="(l, i) in form.synonyms" :key="l.id" type="button" class="cds--tag cds--tag--filter cds--tag--md link-chip" :title="`Remove ${l.headword} as a synonym`" @click="form.synonyms.splice(i, 1)">
            <span class="cds--tag__label"><strong>{{ l.headword }}{{ superscript(l.homonym) }}</strong> {{ l.gloss }}</span>
            <CdsIcon name="Close" />
          </button>
          <span v-if="!form.synonyms.length" class="none">None yet: words with the same meaning, listed on each other’s pages.</span>
        </div>
        <div class="field-row">
          <AppCombobox class="wide" :search="findSynonyms" clear-on-pick aria-label="Find a synonym" placeholder="Add a synonym… type its spelling" @pick="(o) => addSynonym(o.entry)" />
          <div style="flex: 0 0 auto">
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--md" :disabled="!meaningTexts.length || findingSynonyms" @click="suggestSynonyms">Find words with the same meaning</button>
          </div>
        </div>
        <div class="cds--form__helper-text">Linked both ways: this word also shows on its synonyms’ pages.</div>
      </div>
    </section>

    <!-- Etymology -->
    <section class="card">
      <h2 class="cds--type-heading-02">Etymology</h2>
      <div class="cds--form-item">
        <label class="cds--label" for="e-ety">Etymology</label>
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
          <template v-else>A word after a language name (latin professor) links to its Wiktionary page, if there is one.</template>
        </div>
      </div>
      <div class="links">
        <span class="cds--label">Linked entries</span>
        <div class="link-chips">
          <span v-for="(l, i) in form.etymology_links" :key="l.id" class="cds--tag cds--tag--md ety-chip" :class="{ compared: !l.derived }">
            <button
              type="button"
              class="ety-kind"
              :aria-label="`${l.headword}: ${l.derived ? 'formed from it' : 'only compared'}. Switch`"
              :title="l.derived ? 'Formed from this word: listed under its derived terms. Click if it is only compared (cf.)' : 'Only compared (cf.): not a derivation. Click if this word is formed from it'"
              @click="l.derived = !l.derived"
            >{{ l.derived ? 'from' : 'cf.' }}</button>
            <span class="cds--tag__label"><strong>{{ l.headword }}{{ superscript(l.homonym) }}</strong> {{ l.gloss }}</span>
            <button type="button" class="ety-remove" :title="`Remove link to ${l.headword}`" :aria-label="`Remove link to ${l.headword}`" @click="form.etymology_links.splice(i, 1)"><CdsIcon name="Close" /></button>
          </span>
          <span v-if="!form.etymology_links.length" class="none">None yet: linked words become links in the etymology. Those marked <em>from</em> list this word under their “derived terms”; those marked <em>cf.</em> are only compared.</span>
        </div>
        <div class="field-row">
          <AppCombobox class="wide" :search="findEntries" clear-on-pick aria-label="Find an entry to link" placeholder="Link another entry… type its spelling" @pick="(o) => addLink(o.entry)" />
          <div style="flex: 0 0 auto">
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--md" :disabled="!form.etymology || suggesting" @click="suggestLinks">Find words in etymology</button>
          </div>
        </div>
      </div>
      <div class="links">
        <span class="cds--label">Inherited, borrowed or calqued from</span>
        <div v-for="(b, i) in form.borrowings" :key="b._key" class="borrow-row">
          <AppDropdown v-model="b.kind" class="borrow-kind" :aria-label="`Kind of borrowing ${i + 1}`" :options="[{ value: 'inherited', label: 'Inherited from' }, { value: 'borrowing', label: 'Borrowed from' }, { value: 'calque', label: 'Calque of' }]" />
          <AppCombobox v-model="b.language" class="borrow-lang" :options="sourceLanguages" :new-hint="newLanguage" :aria-label="`Language ${i + 1}`" placeholder="language, e.g. latin" />
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--icon-only cds--btn--md" :aria-label="`Remove ${b.language || 'language'}`" @click="form.borrowings.splice(i, 1)"><CdsIcon name="Close" /></button>
        </div>
        <span v-if="!form.borrowings.length" class="none">None: a native word or one derived from Oderian words.</span>
        <div class="borrow-actions">
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="form.borrowings.push({ _key: Math.random(), language: '', kind: 'borrowing' })"><CdsIcon name="Add" />&nbsp;Add a language</button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" :disabled="!form.etymology" @click="detectLanguages">Detect in etymology</button>
        </div>
        <div class="cds--form__helper-text">A new name creates the language; it can be renamed or merged on the Languages page.</div>
      </div>
      <div class="links">
        <span class="cds--label">Roots</span>
        <div class="link-chips">
          <span v-for="(r, i) in form.roots" :key="r.id" class="cds--tag cds--tag--md ety-chip">
            <span class="cds--tag__label"><em class="root-form">{{ r.form }}</em> {{ r.meaning }}</span>
            <button type="button" class="ety-remove" :title="`Remove ${r.form}`" :aria-label="`Remove root ${r.form}`" @click="form.roots.splice(i, 1)"><CdsIcon name="Close" /></button>
          </span>
          <span v-if="!form.roots.length" class="none">None: an inherited word can be filed under the PIE root it comes from (*h₂wes-), to find all words from that root.</span>
        </div>
        <AppCombobox class="wide" :search="findRoots" clear-on-pick aria-label="Find a root" placeholder="Add a root… e.g. h₂wes-, or h₃ed- to smell" @pick="addRoot" />
      </div>
    </section>

    <!-- Cognates -->
    <section class="card">
      <div class="pos-top">
        <h2 class="cds--type-heading-02">Cognates</h2>
      </div>
      <ul v-if="cognateRows.length" class="cognate-rows">
        <li v-for="{ row: c, depth } in cognateRows" :key="c._key" class="cognate-row" :data-cognate="c._key" :style="{ '--depth': depth }">
          <div class="cognate-fields">
            <span v-if="depth" class="under" aria-hidden="true">↳</span>
            <AppCombobox v-model="c.language" class="c-lang" :options="allLanguages" :new-hint="newLanguage" :aria-label="`Language of cognate ${c.form || ''}`" placeholder="language" />
            <input v-model="c.form" class="cds--text-input c-form" :aria-label="`Cognate form in ${c.language || 'this language'}`" placeholder="form, e.g. *abūl or afal" autocomplete="off" spellcheck="false" />
            <input v-model="c.gloss" class="cds--text-input c-gloss" :aria-label="`Meaning of ${c.form || 'the cognate'}`" placeholder="meaning (optional)" autocomplete="off" />
            <span class="c-actions">
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :class="{ on: c._custom }" :aria-pressed="c._custom" :title="c._custom ? 'Use the Wiktionary link' : 'Use a custom link instead of Wiktionary'" @click="c._custom = !c._custom"><CdsIcon name="Link" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="`Add a cognate under ${c.form || 'this one'}`" @click="addCognate(c)"><CdsIcon name="Add" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move up" :disabled="siblings(c)[0] === c" @click="moveCognate(c, -1)"><CdsIcon name="ArrowUp" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move down" :disabled="siblings(c).at(-1) === c" @click="moveCognate(c, 1)"><CdsIcon name="ArrowDown" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only danger" :title="`Remove ${c.form || 'this cognate'}`" @click="removeCognate(c)"><CdsIcon name="TrashCan" /></button>
            </span>
          </div>
          <input v-if="c._custom" v-model="c.url" class="cds--text-input c-url" type="url" :aria-label="`Custom link for ${c.form || 'the cognate'}`" placeholder="https://…" autocomplete="off" spellcheck="false" />
          <div class="c-link">
            <a v-if="cognateLink(c)" :href="cognateLink(c)" target="_blank" rel="noopener noreferrer" title="Check the link (opens in a new tab)">
              {{ shortLink(cognateLink(c)) }}<CdsIcon name="Launch" class="ext" />
            </a>
            <span v-else-if="c._custom && c.url.trim()" class="bad-link">A link must start with https://</span>
            <span v-else class="no-link">{{ c._custom ? 'Paste a link' : 'Links to Wiktionary once the language and form are filled in' }}</span>
          </div>
        </li>
      </ul>
      <span v-else class="none">None yet: related words in other languages, e.g. Proto-Celtic *abūl, and under it Welsh afal.</span>
      <div class="borrow-actions">
        <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="addCognate()"><CdsIcon name="Add" />&nbsp;Add a cognate</button>
      </div>
      <div class="cds--form__helper-text">
        A form starting with * (or in a Proto- language) links to Wiktionary’s reconstruction page.
        Use <CdsIcon name="Add" class="inline-icon" /> to put a cognate under another, e.g. Welsh afal under Proto-Celtic *abūl.
        Wiktionary names and length marks of languages are set on the Languages page.
      </div>
    </section>

    <!-- See also -->
    <section class="card">
      <div class="pos-top">
        <h2 class="cds--type-heading-02">See also</h2>
      </div>
      <ul v-if="form.see_also.length" class="cognate-rows">
        <li v-for="(l, i) in form.see_also" :key="l._key" :data-see="l._key">
          <div class="cognate-fields">
            <input v-model="l.label" class="cds--text-input s-label" :aria-label="`Label of link ${i + 1}`" :placeholder="l.article ? l.article.title : 'label, e.g. Edrinios (Wikipedia)'" autocomplete="off" />
            <span v-if="l.article" class="s-url s-article"><CdsIcon name="Document" /><RouterLink :to="{ name: 'wiki-article', params: { slug: l.article.slug } }" target="_blank">{{ l.article.title }}</RouterLink></span>
            <input v-else v-model="l.url" class="cds--text-input s-url" type="url" :aria-label="`Address of link ${i + 1}`" placeholder="https://…" autocomplete="off" spellcheck="false" />
            <span class="c-actions">
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move up" :disabled="i === 0" @click="moveSeeAlso(l, -1)"><CdsIcon name="ArrowUp" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move down" :disabled="i === form.see_also.length - 1" @click="moveSeeAlso(l, 1)"><CdsIcon name="ArrowDown" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only danger" :title="`Remove ${l.label || l.article?.title || 'this link'}`" @click="removeSeeAlso(l)"><CdsIcon name="TrashCan" /></button>
            </span>
          </div>
          <div v-if="!l.article" class="c-link">
            <a v-if="safeUrl(l.url)" :href="safeUrl(l.url)" target="_blank" rel="noopener noreferrer" title="Check the link (opens in a new tab)">
              {{ shortLink(safeUrl(l.url)) }}<CdsIcon name="Launch" class="ext" />
            </a>
            <span v-else-if="l.url.trim()" class="bad-link">A link must start with https://</span>
            <span v-else class="no-link">Paste a link</span>
          </div>
        </li>
      </ul>
      <span v-else class="none">None yet: articles about this word or its concept, in the wiki or elsewhere (e.g. Wikipedia).</span>
      <AppCombobox :search="findArticles" clear-on-pick aria-label="Find a wiki article" placeholder="Add a wiki article… type its title" @pick="(o) => form.see_also.push(newSeeAlso(o.article))" />
      <div class="borrow-actions">
        <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="addSeeAlso"><CdsIcon name="Add" />&nbsp;Add a link to another site</button>
      </div>
      <div class="cds--form__helper-text">Shown on the word’s page under “See also”. Without a label, the article’s title or the site’s address is shown.</div>
    </section>

    <!-- Notes -->
    <section class="card">
      <div class="pos-top">
        <h2 class="cds--type-heading-02">Notes</h2>
        <div class="cds--toggle">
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
      <div v-if="previewNotes" class="notes-preview" v-html="notesHtml || '<em>Nothing to preview.</em>'"></div>
      <div v-else class="cds--form-item">
        <label class="cds--label visually-hidden" for="e-notes">Notes</label>
        <textarea id="e-notes" v-model="form.notes" class="cds--text-area" rows="5" placeholder="Usage, history, cultural background… Markdown works: *italic*, **bold**, lists."></textarea>
      </div>
    </section>

    <!-- Review -->
    <section class="card">
      <h2 class="cds--type-heading-02">Review</h2>
      <div class="cds--checkbox-wrapper">
        <input id="e-review" v-model="form.needs_review" class="cds--checkbox" type="checkbox" />
        <label for="e-review" class="cds--checkbox-label"><span class="cds--checkbox-label-text">Needs review (only editors see this)</span></label>
      </div>
      <div v-if="form.needs_review || form.review_note" class="cds--form-item" style="margin-top: 0.5rem">
        <label class="cds--label" for="e-rnote">What to check</label>
        <textarea id="e-rnote" v-model="form.review_note" class="cds--text-area" rows="3"></textarea>
      </div>
    </section>

    <footer class="editor-foot">
      <button v-if="!isNew" type="button" class="cds--btn cds--btn--danger--tertiary cds--btn--md" @click="confirmDelete = true">
        Delete entry
      </button>
      <span class="spacer"></span>
      <button class="cds--btn cds--btn--secondary cds--btn--md" type="button" @click="cancel">Cancel</button>
      <button class="cds--btn cds--btn--primary cds--btn--md" type="button" :disabled="saving" @click="save">{{ saving ? 'Saving…' : 'Save' }}</button>
    </footer>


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
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: 1rem;
  flex-wrap: wrap;
  padding: 1rem 0;
  background: var(--cds-background);
  border-bottom: 1px solid var(--cds-border-subtle-01);
  margin-bottom: 1.5rem;
}
.crumb {
  font-size: 0.875rem;
  margin-bottom: 0.25rem;
}
.unsaved {
  font-size: 0.875rem;
  color: var(--cds-text-secondary);
  font-style: italic;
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
  margin-bottom: 1rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  --dd-bg: var(--cds-field-02, var(--cds-background));
  --dd-bg-hover: var(--cds-field-hover-02, var(--cds-field-hover));
  :deep(.cds--text-input),
  :deep(.cds--text-area) {
    background: var(--cds-field-02, var(--cds-background));
  }
}
.headword-input {
  font-family: var(--garina-serif);
  font-size: 1.5rem;
  height: 3rem;
}
/* The word card: two rows on one grid, so labels and fields line up (row 1 is 3rem tall). */
.word-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 1.25rem 1rem;
  align-items: start;
}
.word-grid > .span-2 {
  grid-column: span 2;
}
.word-grid .id-input .cds--text-input,
.word-grid .id-fixed {
  height: 3rem;
}
.id-fixed {
  color: var(--cds-text-secondary);
  cursor: default;
}
@container editor (max-width: 640px) {
  .word-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
/* “Linked entries”, “Borrowed or calqued from”: label above, “None …” on its own line */
.links > .cds--label {
  display: block;
}
.links > .none {
  display: block;
  margin-bottom: 0.5rem;
}
.preview {
  font-size: 1rem;
  margin-right: 0.25rem;
}
.span-preview {
  /* centred on the 2.5rem fields beside it */
  padding-top: 1.0625rem;
}
.pos-card {
  border-top: 3px solid var(--cds-border-strong-01);
}
.pos-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.glosses-head {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  margin-bottom: -0.75rem;
}
.cols {
  display: none;
}
.add-gloss {
  align-self: flex-start;
}
.add-pos {
  margin-bottom: 1rem;
}
.link-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  margin-bottom: 0.5rem;
}
.link-chip {
  cursor: pointer;
  gap: 0.25rem;
  max-width: 100%;
}
.link-chip strong,
.ety-chip strong {
  font-family: var(--garina-serif);
}
.ety-chip {
  gap: 0.25rem;
  max-width: 100%;
  padding-left: 0.125rem;
  padding-right: 0.125rem;
  background: var(--cds-tag-background-gray, var(--cds-layer-accent-01));
  color: var(--cds-text-primary);
}
.ety-chip.compared .cds--tag__label {
  color: var(--cds-text-secondary);
}
.ety-chip button {
  display: inline-flex;
  align-items: center;
  border: 0;
  border-radius: 0.75rem;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
  &:hover {
    background: var(--cds-layer-hover-01, rgba(0, 0, 0, 0.08));
  }
  &:focus-visible {
    outline: 2px solid var(--cds-focus);
    outline-offset: -2px;
  }
}
.ety-kind {
  min-width: 2.25rem;
  justify-content: center;
  padding: 0 0.4rem;
  font-size: 0.75rem !important;
  font-weight: 600 !important;
  background: var(--cds-layer-01) !important;
  border: 1px solid var(--cds-border-subtle-01) !important;
}
.compared .ety-kind {
  font-style: italic;
}
.ety-remove {
  padding: 0.125rem;
}
.root-form {
  font-family: var(--garina-serif);
  font-weight: 600;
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
.none {
  font-size: 0.875rem;
  color: var(--cds-text-helper);
}
.notes-preview {
  line-height: 1.6;
  min-height: 6rem;
  :deep(ul) { list-style: disc; padding-left: 1.5rem; }
  :deep(em) { font-style: italic; }
  :deep(strong) { font-weight: 600; }
}
.editor-foot {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  margin-top: 1.5rem;
}
.spacer {
  flex: 1;
}
.loading {
  display: grid;
  place-items: center;
  height: 60dvh;
}
.borrow-row {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  margin-bottom: 0.5rem;
  max-width: 32rem;
}
.borrow-row .borrow-kind {
  flex: 0 0 12rem;
}
.borrow-row .borrow-lang {
  flex: 1 1 auto;
}
.borrow-actions {
  display: flex;
  gap: 0.5rem;
}
.id-field {
  flex: 0 1 12rem;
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
.cognate-rows {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 0.625rem;
}
.cognate-row {
  padding-left: calc(var(--depth) * 1.75rem);
}
.cognate-fields {
  display: flex;
  align-items: center;
  gap: 0.375rem;
}
.under {
  color: var(--cds-text-helper);
  margin-left: -1.25rem;
  width: 1rem;
}
.c-lang {
  flex: 0 0 11rem;
}
.c-form {
  flex: 1 1 12rem;
  font-family: var(--garina-serif);
  font-style: italic;
  font-size: 1rem;
}
.c-gloss {
  flex: 1 1 10rem;
}
.c-actions {
  display: flex;
  flex: 0 0 auto;
}
.c-actions .on {
  color: var(--cds-link-primary);
  background: var(--cds-layer-selected-01);
}
.c-actions .danger:hover {
  color: var(--cds-text-error);
}
.s-label {
  flex: 1 1 12rem;
}
.s-url {
  flex: 2 1 16rem;
}
.s-article {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-width: 0;
  font-size: 0.875rem;
}
.c-url {
  margin-top: 0.375rem;
  max-width: 40rem;
}
.c-link {
  margin-top: 0.25rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
.c-link a {
  color: var(--cds-link-primary);
  text-decoration: none;
  word-break: break-all;
}
.c-link a:hover {
  text-decoration: underline;
}
.c-link .ext,
.inline-icon {
  width: 0.75rem;
  height: 0.75rem;
  margin-left: 0.25rem;
  vertical-align: -0.1em;
}
.bad-link {
  color: var(--cds-text-error);
}
@container editor (max-width: 640px) {
  .cognate-fields {
    flex-wrap: wrap;
  }
  .c-lang {
    flex-basis: 100%;
  }
}
</style>
