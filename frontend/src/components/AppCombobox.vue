<script setup>
// A text field with in-app suggestions (instead of the browser's <datalist>):
//   free text with suggestions     <AppCombobox v-model="b.language" :options="languages" />
//   comma-separated values         <AppCombobox v-model="g.labelsText" :options="labels" separator="," />
//   searching, then picking        <AppCombobox :search="findEntries" clear-on-pick @pick="add" />
// Suggestions match anywhere, ignoring case and accents (“koine” finds Koiné Greek); those that
// are just the typed text come first, then those that start with it. ↓ ↑ move, Enter takes the highlighted one, Esc closes.
import { computed, ref, useId, watch } from 'vue'
import OptionList from './OptionList.vue'
import { fold, useFloatingMenu } from '../lib/floating.js'

const props = defineProps({
  modelValue: { type: String, default: '' },
  options: { type: Array, default: () => [] }, // [{ value, label, hint?, also? }] or plain strings; `also`: other names it is found by
  search: { type: Function, default: null }, // async (text) => options, instead of `options`
  separator: { type: String, default: '' }, // e.g. ',': several values, suggest for the last one
  clearOnPick: Boolean, // a picker: emits `pick` and empties the field
  newHint: { type: Function, default: null }, // (text) => note shown when the text matches no option
  createLabel: { type: Function, default: null }, // (text) => label of an extra option { create: text }, when nothing has that name
  placeholder: { type: String, default: '' },
  ariaLabel: { type: String, default: '' },
  id: { type: String, default: '' },
  inputClass: { type: [String, Array, Object], default: '' },
  size: { type: String, default: 'md' },
  title: { type: String, default: '' },
  limit: { type: Number, default: 60 },
})
// leave: a picker lost the focus, with this text in it, to this element (if any)
const emit = defineEmits(['update:modelValue', 'pick', 'leave'])

const uid = useId()
const inputId = computed(() => props.id || `cb-${uid}`)
const listId = computed(() => `${inputId.value}-list`)
const wrap = ref(null)
const input = ref(null)
const list = ref(null)
const text = ref(props.modelValue)
const active = ref(-1)
const found = ref([]) // results of `search`
const menuEl = computed(() => list.value?.el)
const { open, style, show, hide } = useFloatingMenu(wrap, menuEl)

watch(() => props.modelValue, (v) => {
  if (v !== text.value) text.value = v ?? ''
})

const normalised = computed(() => props.options.map((o) => (typeof o === 'string' ? { value: o, label: o } : o)))
// with a separator, the value being typed is the last one
const parts = computed(() => (props.separator ? text.value.split(props.separator) : [text.value]))
const current = computed(() => parts.value.at(-1).trim())
const others = computed(() => new Set(parts.value.slice(0, -1).map((p) => fold(p.trim())).filter(Boolean)))

const shown = computed(() => {
  if (props.search) return found.value
  const q = fold(current.value)
  const pool = normalised.value.filter((o) => !others.value.has(fold(o.label)))
  if (!q) return pool.slice(0, props.limit)
  const same = []
  const starts = []
  const inside = []
  for (const o of pool) {
    const names = [o.label, ...(o.also || [])].map(fold)
    if (names.includes(q)) same.push(o)
    else if (names.some((n) => n.startsWith(q))) starts.push(o)
    else if (names.some((n) => n.includes(q))) inside.push(o)
  }
  const matches = [...same, ...starts, ...inside].slice(0, props.limit)
  if (props.createLabel && !same.length) {
    matches.push({ value: `new:${current.value}`, label: props.createLabel(current.value), create: current.value })
  }
  return matches
})
const exact = computed(() => shown.value.some((o) => [o.label, ...(o.also || [])].some((n) => fold(n) === fold(current.value))))
const note = computed(() => (props.newHint && current.value && !exact.value ? props.newHint(current.value) : ''))
const isSelected = (o) => !props.clearOnPick && fold(o.label) === fold(current.value)

let timer
let seq = 0
function runSearch() {
  clearTimeout(timer)
  const q = current.value
  if (!q) {
    found.value = []
    return
  }
  timer = setTimeout(async () => {
    const mine = ++seq
    const result = await props.search(q).catch(() => [])
    if (mine !== seq) return
    found.value = result
    active.value = result.length ? 0 : -1
    if (document.activeElement === input.value) show()
  }, 160)
}

function refresh() {
  // pickers highlight the first result, so Enter takes it; free text needs ↓ first
  if (props.search) runSearch()
  else active.value = props.clearOnPick && shown.value.length ? 0 : -1
  if (props.search ? found.value.length : shown.value.length || note.value) show()
  else hide()
}
function onInput(e) {
  text.value = e.target.value
  if (!props.clearOnPick) emit('update:modelValue', text.value)
  refresh()
}
function onFocus() {
  if (!props.search) refresh()
  else if (found.value.length && current.value) show()
}

function choose(o) {
  if (!o) return
  if (props.clearOnPick) {
    emit('pick', o)
    text.value = ''
    found.value = []
    hide()
    return
  }
  let next = o.label
  if (props.separator) {
    const kept = parts.value.slice(0, -1).map((p) => p.trim()).filter(Boolean)
    next = [...kept, o.label].join(`${props.separator} `) + `${props.separator} `
  }
  text.value = next
  emit('update:modelValue', next)
  emit('pick', o)
  hide()
  input.value?.focus()
}

function onKeydown(e) {
  const n = shown.value.length
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    if (!open.value) return refresh()
    if (!n) return
    active.value = e.key === 'ArrowDown' ? (active.value + 1) % n : (active.value - 1 + n) % n
    list.value?.scrollToActive()
  } else if (e.key === 'Enter' && open.value && active.value >= 0 && shown.value[active.value]) {
    e.preventDefault()
    choose(shown.value[active.value])
  } else if (e.key === 'Escape' && open.value) {
    e.preventDefault()
    e.stopPropagation() // only close the list, not a surrounding panel
    hide()
  } else if (e.key === 'Tab') {
    hide()
  }
}
function onBlur(e) {
  // a click in the list keeps the focus (pointerdown is prevented there)
  hide()
  // (still the active element: the whole window lost the focus)
  if (props.clearOnPick && document.activeElement !== input.value) emit('leave', current.value, e.relatedTarget)
  if (props.separator) {
    const tidy = parts.value.map((p) => p.trim()).filter(Boolean).join(`${props.separator} `)
    if (tidy !== text.value) {
      text.value = tidy
      emit('update:modelValue', tidy)
    }
  }
}
// searchAgain: when `search` now looks elsewhere for the same text
defineExpose({ focus: () => input.value?.focus(), searchAgain: () => props.search && runSearch() })
</script>

<template>
  <div ref="wrap" class="app-combobox">
    <input
      :id="inputId"
      ref="input"
      :value="text"
      class="input"
      :class="[inputClass, { 'input-sm': size === 'sm' }]"
      :placeholder="placeholder"
      :title="title || undefined"
      role="combobox"
      aria-autocomplete="list"
      :aria-expanded="open"
      :aria-controls="listId"
      :aria-activedescendant="open && active >= 0 ? `${listId}-opt-${active}` : undefined"
      :aria-label="ariaLabel || undefined"
      autocomplete="off"
      spellcheck="false"
      @input="onInput"
      @focus="onFocus"
      @blur="onBlur"
      @keydown="onKeydown"
    />
    <OptionList
      v-if="open"
      :id="listId"
      ref="list"
      :options="shown"
      :active="active"
      :is-selected="isSelected"
      :menu-style="style"
      :size="size"
      :label="ariaLabel"
      empty-text=""
      @choose="choose"
      @hover="(i) => (active = i)"
    >
      <template v-if="note" #footer>
        <div class="dd-note">{{ note }}</div>
      </template>
    </OptionList>
  </div>
</template>

<style scoped>
.app-combobox {
  min-width: 0;
}
.app-combobox .input {
  width: 100%;
}
</style>
