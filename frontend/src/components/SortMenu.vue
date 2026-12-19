<script setup>
// Toolbar sort control: a button naming the current sort, opening a grouped list of every way the
// word list can be sorted (also by things the grid doesn't show), plus the direction.
import { computed, nextTick, onBeforeUnmount, reactive, ref } from 'vue'
import CdsIcon from './CdsIcon.vue'
import { DEFAULT_SORT } from '../lib/columns.js'

const props = defineProps({
  options: { type: Array, required: true }, // sortOptions()
  sort: { type: String, default: '' }, // effective sort; '' = relevance (while searching)
  searching: Boolean,
})
const emit = defineEmits(['update'])

const button = ref(null)
const menu = ref(null)
const open = ref(false)
const pos = reactive({ top: 0, left: 0 })

const field = computed(() => props.sort.replace(/^-/, ''))
const descending = computed(() => props.sort.startsWith('-'))
const current = computed(() => props.options.find((o) => o.field === field.value))
const groups = computed(() => {
  const out = []
  for (const o of props.options) {
    let g = out.find((x) => x.name === o.group)
    if (!g) out.push((g = { name: o.group, items: [] }))
    g.items.push(o)
  }
  return out
})
const summary = computed(() => {
  if (!current.value) return { label: 'Relevance', order: 'best match first' }
  return { label: current.value.label, order: descending.value ? current.value.desc : current.value.asc }
})

function choose(value) {
  emit('update', { sort: value === DEFAULT_SORT ? '' : value })
}
function pick(o) {
  // keep the direction when picking the same sort again
  choose(o.field === field.value && descending.value ? `-${o.field}` : o.field)
}
function setDirection(desc) {
  if (current.value) choose(desc ? `-${current.value.field}` : current.value.field)
}
function flip() {
  setDirection(!descending.value)
}

function place() {
  const r = button.value?.getBoundingClientRect()
  if (!r) return
  const width = Math.min(31 * 16, window.innerWidth - 16)
  pos.top = Math.round(r.bottom + 2)
  pos.left = Math.round(Math.max(8, Math.min(r.left, window.innerWidth - width - 8)))
}
async function toggle() {
  if (open.value) return close()
  open.value = true
  place()
  await nextTick()
  ;(menu.value?.querySelector('[aria-checked="true"]') || menu.value?.querySelector('[role="menuitemradio"]'))?.focus()
  document.addEventListener('pointerdown', onOutside, true)
  window.addEventListener('resize', close)
}
function close(refocus = false) {
  if (!open.value) return
  open.value = false
  document.removeEventListener('pointerdown', onOutside, true)
  window.removeEventListener('resize', close)
  if (refocus) button.value?.focus()
}
function onOutside(e) {
  if (menu.value?.contains(e.target) || button.value?.contains(e.target)) return
  close()
}
function onKeydown(e) {
  const items = [...menu.value.querySelectorAll('[role="menuitemradio"], .direction button')]
  const i = items.indexOf(document.activeElement)
  if (e.key === 'Escape') {
    e.preventDefault()
    e.stopPropagation()
    close(true)
  } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault()
    const next = (i + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length
    items[next]?.focus()
  } else if (e.key === 'Tab') {
    close()
  }
}
onBeforeUnmount(() => close())
</script>

<template>
  <span class="sort-control">
    <button
      ref="button"
      type="button"
      class="sort-button"
      aria-haspopup="menu"
      :aria-expanded="open"
      :title="`Sorted by ${summary.label.toLowerCase()}, ${summary.order.toLowerCase()}. Click to change.`"
      @click="toggle"
    >
      <CdsIcon name="ArrowsVertical" />
      <span class="what">Sort</span>
      <span class="value">{{ summary.label }}<span class="order"> · {{ summary.order }}</span></span>
      <CdsIcon name="ChevronDown" class="caret" />
    </button>
    <button
      v-if="current"
      type="button"
      class="flip"
      :title="`Reverse: ${descending ? current.asc : current.desc}`"
      :aria-label="`Reverse the order: ${descending ? current.asc : current.desc}`"
      @click="flip"
    >
      <CdsIcon :name="descending ? 'ArrowUp' : 'ArrowDown'" />
    </button>

    <Teleport to="body">
      <div v-if="open" class="sort-scrim" aria-hidden="true"></div>
      <div v-if="open" ref="menu" class="sort-menu" role="menu" aria-label="Sort by" :style="{ top: pos.top + 'px', left: pos.left + 'px' }" @keydown="onKeydown">
        <div class="sheet-title" aria-hidden="true">Sort by</div>
        <div v-if="searching" class="relevance">
          <button
            v-if="searching"
            type="button"
            role="menuitemradio"
            class="item"
            :aria-checked="!current"
            @click="choose('')"
          >
            <span class="label">Relevance</span>
            <span class="hint">best match first</span>
            <CdsIcon v-if="!current" name="Checkmark" class="check" />
          </button>
        </div>
        <div class="list">
          <div v-for="g in groups" :key="g.name" class="group" role="group" :aria-label="g.name">
            <div class="group-name" aria-hidden="true">{{ g.name }}</div>
            <button
              v-for="o in g.items"
              :key="o.field"
              type="button"
              role="menuitemradio"
              class="item"
              :aria-checked="o.field === field"
              @click="pick(o)"
            >
              <span class="label">{{ o.label }}</span>
              <CdsIcon v-if="o.field === field" name="Checkmark" class="check" />
            </button>
          </div>
        </div>
        <div v-if="current" class="direction" role="group" :aria-label="`Order of ${current.label.toLowerCase()}`">
          <button type="button" :class="{ on: !descending }" :aria-pressed="!descending" @click="setDirection(false)">
            <CdsIcon name="ArrowDown" /> {{ current.asc }}
          </button>
          <button type="button" :class="{ on: descending }" :aria-pressed="descending" @click="setDirection(true)">
            <CdsIcon name="ArrowUp" /> {{ current.desc }}
          </button>
        </div>
      </div>
    </Teleport>
  </span>
</template>

<style scoped>
.sort-control {
  display: inline-flex;
  align-items: stretch;
  height: 2rem;
  flex: 0 0 auto;
}
.sort-button,
.flip {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  border: 0;
  background: transparent;
  color: var(--cds-text-primary);
  font: inherit;
  font-size: 0.8125rem;
  cursor: pointer;
  padding: 0 0.625rem;
}
.sort-button:hover,
.flip:hover,
.sort-button[aria-expanded='true'] {
  background: var(--cds-layer-hover-01);
}
.sort-button:focus-visible,
.flip:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.what {
  color: var(--cds-text-helper);
}
.value {
  font-weight: 600;
  white-space: nowrap;
}
.order {
  font-weight: 400;
  color: var(--cds-text-secondary);
}
.caret {
  color: var(--cds-icon-secondary);
}
.flip {
  padding: 0 0.5rem;
  border-left: 1px solid var(--cds-border-subtle-01);
}
@media (max-width: 880px) {
  .order,
  .what {
    display: none;
  }
}

.sort-menu {
  position: fixed;
  z-index: 7000;
  width: min(31rem, calc(100vw - 1rem));
  max-height: min(36rem, calc(100dvh - 6rem));
  display: flex;
  flex-direction: column;
  background: var(--cds-layer-01);
  color: var(--cds-text-primary);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
  border-top: 2px solid var(--cds-focus);
  font-size: 0.875rem;
}
.list {
  overflow-y: auto;
  padding-bottom: 0.25rem;
  columns: 2;
  column-gap: 0;
}
.group {
  break-inside: avoid;
}
.relevance {
  border-bottom: 1px solid var(--cds-border-subtle-01);
  padding: 0.25rem 0;
}
@media (max-width: 560px) {
  .list {
    columns: 1;
  }
}
.sort-scrim,
.sheet-title {
  display: none;
}
/* Phones: a sheet from the bottom of the screen over a dimmed page (tap it to close), with the
   order switch pinned at its foot, within thumb's reach. */
@media (max-width: 640px) {
  .sort-scrim {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 6999;
    background: var(--cds-overlay, rgba(22, 22, 22, 0.5));
  }
  .sort-menu {
    top: auto !important;
    left: 0 !important;
    right: 0;
    bottom: 0;
    width: 100%;
    max-height: 80dvh;
    border-top: 0;
    box-shadow: 0 -2px 12px rgba(0, 0, 0, 0.25);
    padding-bottom: env(safe-area-inset-bottom);
    animation: sheet-rise 180ms cubic-bezier(0.2, 0, 0.38, 0.9);
  }
  @keyframes sheet-rise {
    from {
      transform: translateY(2rem);
      opacity: 0;
    }
  }
  .sheet-title {
    display: block;
    padding: 1rem 1rem 0.5rem;
    font-size: 1rem;
    font-weight: 600;
    border-bottom: 1px solid var(--cds-border-subtle-01);
  }
  .item {
    min-height: 2.75rem;
  }
  .direction button {
    min-height: 2.75rem;
    justify-content: center;
  }
}
@media (max-width: 640px) and (prefers-reduced-motion: reduce) {
  .sort-menu {
    animation: none;
  }
}
.group-name {
  padding: 0.75rem 1rem 0.25rem;
  font-size: 0.6875rem;
  font-weight: 600;
  letter-spacing: 0.06em;
  text-transform: uppercase;
  color: var(--cds-text-helper);
}
.item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  border: 0;
  background: none;
  color: var(--cds-text-secondary);
  font: inherit;
  padding: 0.4375rem 1rem;
  cursor: pointer;
  text-align: left;
}
.item:hover {
  background: var(--cds-layer-hover-01);
  color: var(--cds-text-primary);
}
.item:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.item[aria-checked='true'] {
  background: var(--cds-layer-selected-01);
  color: var(--cds-text-primary);
  font-weight: 600;
}
.item .hint {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  font-weight: 400;
}
.check {
  margin-left: auto;
  color: var(--cds-icon-interactive, var(--cds-focus));
}
.direction {
  display: grid;
  grid-template-columns: 1fr 1fr;
  border-top: 1px solid var(--cds-border-subtle-01);
  padding: 0.5rem;
  gap: 0.25rem;
}
.direction button {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-height: 2rem;
  padding: 0.25rem 0.625rem;
  border: 1px solid var(--cds-border-subtle-01);
  background: none;
  color: var(--cds-text-secondary);
  font: inherit;
  font-size: 0.75rem;
  line-height: 1.2;
  text-align: left;
  cursor: pointer;
}
.direction button:hover {
  background: var(--cds-layer-hover-01);
}
.direction button.on {
  border-color: var(--cds-border-interactive, var(--cds-focus));
  background: var(--cds-layer-selected-01);
  color: var(--cds-text-primary);
  font-weight: 600;
}
.direction button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
</style>
