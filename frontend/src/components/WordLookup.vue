<script setup>
// A word selected in an Oderian text: a button beside it, which looks it up in the dictionary and
// shows what it finds there in a small popup. Only the very word counts, or a form of one.
import { nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../lib/api.js'
import { superscript } from '../lib/format.js'
import { selectedWord } from '../lib/lookup.js'
import { formLabels, grammarLines } from '../lib/rows.js'
import { oderian, respelled } from '../lib/settings.js'
import AppIcon from './AppIcon.vue'
import GlossText from './GlossText.vue'

const props = defineProps({ text: { type: Object, default: null } }) // the element with the text

const NOT_ODERIAN = '.translation, code, pre'
const MEANINGS = 3 // of each word; the rest are in its entry

const word = ref('') // selected
const open = ref(false) // looked up
const found = ref(null)
const error = ref(null)
const box = ref(null)
const style = ref({})
let range = null
let seq = 0

function selection() {
  const s = getSelection()
  if (!s?.rangeCount || s.isCollapsed) return null
  const r = s.getRangeAt(0)
  if (!props.text?.contains(r.commonAncestorContainer)) return null
  const within = (node) => (node.nodeType === Node.ELEMENT_NODE ? node : node.parentElement)?.closest(NOT_ODERIAN)
  if (within(r.startContainer) || within(r.endContainer)) return null
  const selected = selectedWord(s.toString())
  return selected && { word: selected, range: r.cloneRange() }
}

// Placed on the page, not in the window, so that it scrolls along with the word.
function place() {
  if (!box.value || !range) return
  const r = range.getBoundingClientRect()
  const page = document.documentElement
  const left = Math.max(8, Math.min(r.left, page.clientWidth - box.value.offsetWidth - 8))
  const below = window.innerHeight - r.bottom
  const up = open.value && below < 260 && r.top > below
  style.value = {
    left: `${left + window.scrollX}px`,
    ...(up ? { bottom: `${page.clientHeight - r.top - window.scrollY + 6}px` } : { top: `${r.bottom + window.scrollY + 6}px` }),
    maxHeight: open.value ? `${Math.max(160, Math.min(352, (up ? r.top - 60 : below) - 16))}px` : undefined,
  }
}

async function offer(selected) {
  seq++
  open.value = false
  word.value = selected.word
  range = selected.range
  await nextTick()
  if (!box.value) return
  if (!box.value.matches(':popover-open')) box.value.showPopover()
  place()
}
function close() {
  seq++
  word.value = ''
  open.value = false
  range = null
}

async function lookUp() {
  const mine = ++seq
  open.value = true
  found.value = null
  error.value = null
  await nextTick()
  place()
  box.value?.focus({ preventScroll: true }) // the button that had it is gone
  try {
    const rows = await api.get('/words/exact', { q: word.value, respelled: respelled.value })
    if (mine === seq) found.value = rows
  } catch (e) {
    if (mine === seq) error.value = e
  }
}

// The selection is looked at once it is made: with the mouse let go, or no longer changing.
let held = false
let timer = 0
function later() {
  clearTimeout(timer)
  timer = setTimeout(() => {
    if (held) return
    const selected = selection()
    if (selected) {
      const same = range && selected.word === word.value && ['startContainer', 'startOffset', 'endContainer', 'endOffset'].every((k) => range[k] === selected.range[k])
      if (!same) offer(selected)
    } else if (!open.value) close() // (an open popup stays: text in it can be selected too)
  }, 150)
}
function onDown(e) {
  if (box.value?.contains(e.target)) return
  held = true
  if (word.value) close()
}
function onUp() {
  held = false
  later()
}
function onKey(e) {
  if (e.key !== 'Escape' || !word.value) return
  e.preventDefault()
  close()
}

const LISTENERS = [
  [document, 'selectionchange', later], [document, 'pointerdown', onDown, true],
  [document, 'pointerup', onUp, true], [document, 'pointercancel', onUp, true],
  [document, 'keydown', onKey], [window, 'resize', close],
]
onMounted(() => LISTENERS.forEach(([on, ...listener]) => on.addEventListener(...listener)))
onBeforeUnmount(() => {
  clearTimeout(timer)
  seq++
  LISTENERS.forEach(([on, ...listener]) => on.removeEventListener(...listener))
})
</script>

<template>
  <div
    v-if="word" ref="box" popover="manual" class="word-lookup" :class="{ open }" :style="style" tabindex="-1"
    :role="open ? 'dialog' : null" :aria-label="open ? `${word} in the dictionary` : null"
  >
    <!-- (mousedown would take the selection away) -->
    <button v-if="!open" type="button" class="btn btn-primary btn-sm" :title="`Look up “${word}” in the dictionary`" @mousedown.prevent @click="lookUp">
      <AppIcon name="Search" :size="14" />&nbsp;Look up
    </button>
    <template v-else>
      <div class="head">
        <strong class="word-type">{{ word }}</strong>
        <button type="button" class="btn btn-icon btn-sm" aria-label="Close" @click="close"><AppIcon name="Close" /></button>
      </div>
      <div aria-live="polite">
        <p v-if="error" class="none">Could not look it up: {{ error.message }}</p>
        <p v-else-if="!found" class="none"><span class="spinner" role="status" aria-label="Loading"></span></p>
        <template v-else-if="!found.length">
          <p class="none">This word is not in the dictionary, nor is it a form of one that is.</p>
          <p class="none">Check whether it has a prefix or suffix, or is a compound: its parts may have entries of their own.</p>
        </template>
        <ul v-else>
          <li v-for="r in found" :key="r.id">
            <RouterLink :to="{ name: 'entry', params: { id: r.id } }" target="_blank" class="entry"><span class="word-type">{{ oderian(r.headword) }}</span>{{ superscript(r.homonym) }}</RouterLink>
            <span class="grammar">{{ grammarLines(r).join(', ') }}</span>
            <p v-for="m in r.inflected" :key="m.form" class="form" :title="m.labels.join('; ')">{{ formLabels(m) }}</p>
            <p v-for="(g, i) in r.glosses.slice(0, MEANINGS)" :key="i">{{ g.emoji }} <GlossText :text="g.text" /></p>
            <p v-if="r.glosses.length > MEANINGS" class="form">and {{ r.glosses.length - MEANINGS }} more</p>
          </li>
        </ul>
      </div>
      <RouterLink v-if="error || found?.length === 0" :to="{ name: 'lexicon', query: { q: word } }" target="_blank" class="btn btn-secondary btn-sm">Search the dictionary&nbsp;<AppIcon name="Launch" :size="14" /></RouterLink>
    </template>
  </div>
</template>

<style scoped>
.word-lookup {
  position: absolute;
  inset: auto;
  margin: 0;
  padding: 0;
  border: 0;
  overflow: visible;
  background: none;
  color: var(--color-ink);
  outline: 0;
  &:not(.open) .btn { box-shadow: var(--shadow-float); }
}
.open {
  width: min(20rem, 100vw - 1rem);
  padding: 0.75rem 1rem 1rem;
  overflow: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
  font-size: 0.9375rem;
  line-height: 1.4;
}
.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  .word-type { font-size: 1.375rem; line-height: 1.2; overflow-wrap: anywhere; }
}
.none {
  margin: 0.25rem 0 0.75rem;
  color: var(--color-ink-soft);
}
li {
  padding-block: 0.5rem;
  border-top: 1px solid var(--color-line);
}
li:last-child { padding-bottom: 0; }
.entry {
  margin-right: 0.5rem;
  color: var(--color-link);
  font-size: 1.125rem;
}
.grammar,
.form { color: var(--color-ink-soft); font-size: 0.8125rem; }
</style>
