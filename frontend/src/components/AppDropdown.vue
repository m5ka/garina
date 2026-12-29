<script setup>
// In-app dropdown instead of the browser's native <select> list.
//   <AppDropdown v-model="p.pos" :options="[{ value: 'noun', label: 'noun' }]" label="Part of speech" />
// Keyboard: ↓/↑/Enter/Space open; ↓ ↑ Home End move; Enter/Space choose; Esc closes; typing jumps
// to the first matching option (or filters, with `searchable`).
// For typing a value with suggestions instead, see AppCombobox.
import { computed, nextTick, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import OptionList from './OptionList.vue'
import { fold, useFloatingMenu } from '../lib/floating.js'

const props = defineProps({
  modelValue: { type: [String, Number, Boolean, null], default: null },
  options: { type: Array, required: true }, // [{ value, label, hint?, disabled? }]
  label: { type: String, default: '' }, // visible label above the field
  ariaLabel: { type: String, default: '' }, // when there is no visible label
  placeholder: { type: String, default: '—' },
  id: { type: String, default: '' },
  size: { type: String, default: 'md' }, // sm | md | lg
  searchable: Boolean,
  menuWidth: { type: Number, default: 160 }, // of the list, at least; else as wide as the field
  title: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue', 'change'])

const uid = useId()
const fieldId = computed(() => props.id || `dd-${uid}`)
const listId = computed(() => `${fieldId.value}-list`)
const field = ref(null)
const list = ref(null)
const searchInput = ref(null)
const active = ref(-1)
const query = ref('')
const menuEl = computed(() => list.value?.el)
const { open, style, show, hide } = useFloatingMenu(field, menuEl, { minWidth: props.menuWidth })

const selected = computed(() => props.options.find((o) => o.value === props.modelValue))
const shown = computed(() => {
  const q = fold(query.value.trim())
  return props.searchable && q ? props.options.filter((o) => fold(o.label).includes(q)) : props.options
})
const isSelected = (o) => o.value === props.modelValue
const scrollActive = () => list.value?.scrollToActive()

function firstEnabled(from, step) {
  const items = shown.value
  for (let i = from; i >= 0 && i < items.length; i += step) if (!items[i].disabled) return i
  return -1
}
async function openMenu() {
  if (open.value) return
  query.value = ''
  show()
  const current = shown.value.findIndex(isSelected)
  active.value = current >= 0 ? current : firstEnabled(0, 1)
  await nextTick()
  if (props.searchable) searchInput.value?.focus()
  scrollActive()
}
function close(refocus = false) {
  hide()
  if (refocus) field.value?.focus()
}
function choose(option) {
  if (!option || option.disabled) return
  close(true)
  if (option.value !== props.modelValue) {
    emit('update:modelValue', option.value)
    emit('change', option.value)
  }
}
function move(step) {
  const next = firstEnabled(active.value + step, step)
  if (next >= 0) active.value = next
  scrollActive()
}

let typed = ''
let typedTimer
function typeahead(char) {
  clearTimeout(typedTimer)
  typed += char.toLowerCase()
  typedTimer = setTimeout(() => (typed = ''), 600)
  const strip = (s) => fold(s).replace(/^[^\p{L}\p{N}]+/u, '') // skip emoji and arrows
  const i = shown.value.findIndex((o) => !o.disabled && strip(o.label).startsWith(typed))
  if (i >= 0) {
    active.value = i
    if (!open.value) choose(shown.value[i])
    else scrollActive()
  }
}

function onKeydown(e) {
  const k = e.key
  const printable = k.length === 1 && !e.ctrlKey && !e.metaKey && !e.altKey
  if (!open.value) {
    if (['ArrowDown', 'ArrowUp', 'Enter', ' '].includes(k)) {
      e.preventDefault()
      openMenu()
    } else if (printable) {
      typeahead(k)
    }
    return
  }
  if (k === 'Escape') {
    e.preventDefault()
    e.stopPropagation() // don't also close a surrounding popover
    close(true)
  } else if (k === 'Tab') {
    close()
  } else if (k === 'ArrowDown' || k === 'ArrowUp') {
    e.preventDefault()
    move(k === 'ArrowDown' ? 1 : -1)
  } else if (k === 'Home' || k === 'End') {
    e.preventDefault()
    active.value = k === 'Home' ? firstEnabled(0, 1) : firstEnabled(shown.value.length - 1, -1)
    scrollActive()
  } else if (k === 'Enter' || (k === ' ' && !props.searchable)) {
    e.preventDefault()
    choose(shown.value[active.value])
  } else if (!props.searchable && printable) {
    typeahead(k)
  }
}

watch(query, () => {
  active.value = firstEnabled(0, 1)
})
</script>

<template>
  <div class="app-dropdown" :class="`size-${size}`">
    <label v-if="label" class="label" :for="fieldId">{{ label }}</label>
    <button
      :id="fieldId"
      ref="field"
      type="button"
      class="dd-field"
      :class="{ open, placeholder: !selected }"
      role="combobox"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :aria-controls="listId"
      :aria-label="label ? undefined : ariaLabel || undefined"
      :aria-activedescendant="open && !searchable && active >= 0 ? `${listId}-opt-${active}` : undefined"
      :title="title || undefined"
      @click="open ? close() : openMenu()"
      @keydown="onKeydown"
    >
      <span class="dd-value">{{ selected ? selected.label : placeholder }}</span>
      <AppIcon name="ChevronDown" class="dd-chevron" />
    </button>
    <OptionList
      v-if="open"
      :id="listId"
      ref="list"
      :options="shown"
      :active="active"
      :is-selected="isSelected"
      :menu-style="style"
      :size="size"
      :label="label || ariaLabel"
      :empty-text="searchable ? 'Nothing matches.' : ''"
      @choose="choose"
      @hover="(i) => (active = i)"
    >
      <template v-if="searchable" #header>
        <input
          ref="searchInput"
          v-model="query"
          class="dd-search"
          placeholder="Find…"
          role="combobox"
          aria-autocomplete="list"
          :aria-controls="listId"
          :aria-activedescendant="active >= 0 ? `${listId}-opt-${active}` : undefined"
          :aria-label="`Find ${label || ariaLabel || 'an option'}`"
          @keydown="onKeydown"
        />
      </template>
    </OptionList>
  </div>
</template>

<style scoped>
.app-dropdown {
  /* block, like the other fields: the label then sits exactly where theirs does */
  display: block;
  min-width: 0;
}
.dd-field {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  height: 2.5rem;
  padding: 0 0.75rem 0 1rem;
  border: 1px solid var(--dd-border, var(--color-line-strong));
  border-radius: var(--radius-control);
  background: var(--dd-bg, var(--color-field));
  color: var(--color-ink);
  font-size: 0.875rem;
  text-align: left;
  cursor: pointer;
  outline: 2px solid transparent;
  outline-offset: -2px;
}
.size-sm .dd-field {
  height: 2rem;
  padding-left: 0.75rem;
}
.size-lg .dd-field {
  height: 3rem;
}
.dd-field:hover {
  background: var(--dd-bg-hover, var(--color-fill));
}
.dd-field:focus-visible,
.dd-field.open {
  outline-color: var(--color-focus);
}
.dd-field.placeholder .dd-value {
  color: var(--color-ink-faint);
}
.dd-value {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dd-chevron {
  flex: 0 0 auto;
  color: var(--color-ink);
  transition: transform 110ms;
}
.dd-field.open .dd-chevron {
  transform: rotate(180deg);
}
</style>
