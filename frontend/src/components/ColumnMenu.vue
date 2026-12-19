<script setup>
// Spreadsheet-style column menu: the column's sorts plus its filters.
// Changes apply immediately (text fields after a short pause).
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import CdsIcon from './CdsIcon.vue'
import FilterFields from './FilterFields.vue'
import { sectionParams } from '../lib/columns.js'

const props = defineProps({
  column: { type: Object, required: true },
  query: { type: Object, required: true },
  anchor: { type: Object, default: null }, // the header button
  searching: Boolean,
  sort: { type: String, default: '' }, // effective sort, including the default
  names: { type: Object, default: () => ({}) },
})
const emit = defineEmits(['update', 'close', 'all-filters'])

const menu = ref(null)
const fields = ref(null)
const pos = reactive({ top: 0, left: 0 })

const sort = computed(() => props.sort)
const sortedAsc = (s) => sort.value === s.field
const sortedDesc = (s) => sort.value === `-${s.field}`
const hasFilter = computed(() => props.column.sections.some((s) => sectionParams(s).some((p) => props.query[p])))

function place() {
  if (!props.anchor) return
  const r = props.anchor.getBoundingClientRect()
  const width = menu.value?.offsetWidth || 288
  pos.top = Math.round(r.bottom + 2)
  pos.left = Math.round(Math.max(8, Math.min(r.left, window.innerWidth - width - 8)))
}

function setSort(s, dir) {
  const value = dir === 'asc' ? s.field : `-${s.field}`
  // picking the active sort again returns to the default
  emit('update', { sort: sort.value === value ? '' : value })
}
function clearColumn() {
  const patch = {}
  for (const s of props.column.sections) for (const p of sectionParams(s)) patch[p] = ''
  emit('update', patch)
}
function done() {
  fields.value?.flush()
  emit('close', true)
}

function onPointerDown(e) {
  if (menu.value?.contains(e.target) || props.anchor?.contains(e.target)) return
  if (e.target.closest?.('[data-floating-layer]')) return // a dropdown list opened from this menu
  emit('close', false)
}
function onKeydown(e) {
  if (e.key === 'Escape') {
    e.stopPropagation()
    emit('close', true)
  }
}

onMounted(async () => {
  place()
  await nextTick()
  place()
  menu.value?.querySelector('input, button')?.focus()
  document.addEventListener('pointerdown', onPointerDown, true)
  window.addEventListener('resize', place)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onPointerDown, true)
  window.removeEventListener('resize', place)
})
</script>

<template>
  <Teleport to="body">
    <div
      ref="menu"
      class="column-menu"
      role="dialog"
      :aria-label="`${column.fullLabel || column.label} (${column.en}): sort and filter`"
      :style="{ top: pos.top + 'px', left: pos.left + 'px' }"
      @keydown="onKeydown"
    >
      <header class="menu-head">
        <span class="name">{{ column.fullLabel || column.label }}</span>
        <span class="en">{{ column.en }}</span>
      </header>

      <div v-if="column.sorts.length" class="menu-section sort">
        <div v-for="s in column.sorts" :key="s.field" class="sort-by" :class="{ compact: column.sorts.length > 1 }" role="group" :aria-label="`Sort by ${s.label.toLowerCase()}`">
          <div v-if="column.sorts.length > 1" class="sort-name">{{ s.label }}</div>
          <button type="button" class="menu-item" :class="{ on: sortedAsc(s) }" :aria-pressed="sortedAsc(s)" @click="setSort(s, 'asc')">
            <CdsIcon name="ArrowDown" /> <span>{{ s.asc }}</span>
            <CdsIcon v-if="sortedAsc(s)" name="Checkmark" class="check" />
          </button>
          <button type="button" class="menu-item" :class="{ on: sortedDesc(s) }" :aria-pressed="sortedDesc(s)" @click="setSort(s, 'desc')">
            <CdsIcon name="ArrowUp" /> <span>{{ s.desc }}</span>
            <CdsIcon v-if="sortedDesc(s)" name="Checkmark" class="check" />
          </button>
        </div>
        <p v-if="searching && !query.sort" class="hint">Search results are sorted by relevance until you pick a sort.</p>
      </div>

      <FilterFields
        v-if="column.sections.length"
        ref="fields"
        :sections="column.sections"
        :query="query"
        :names="names"
        :id-prefix="`cm-${column.key}`"
        compact
        @update="(patch) => emit('update', patch)"
        @submit="done"
      />

      <footer class="menu-foot">
        <button type="button" class="all-filters" @click="fields?.flush(); emit('all-filters')">
          <CdsIcon name="SettingsAdjust" /> All filters &amp; sorts…
        </button>
        <span class="foot-buttons">
          <button v-if="column.sections.length" type="button" class="cds--btn cds--btn--ghost cds--btn--sm" :disabled="!hasFilter" @click="clearColumn">Clear</button>
          <button type="button" class="cds--btn cds--btn--primary cds--btn--sm" @click="done">Done</button>
        </span>
      </footer>
    </div>
  </Teleport>
</template>

<style scoped>
.column-menu {
  position: fixed;
  z-index: 7000;
  width: 18rem;
  max-height: min(34rem, calc(100dvh - 5rem));
  overflow-y: auto;
  background: var(--cds-layer-01);
  color: var(--cds-text-primary);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
  border-top: 2px solid var(--cds-focus);
  font-size: 0.875rem;
}
.menu-head {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  padding: 0.625rem 1rem 0.375rem;
}
.name {
  font-weight: 600;
}
.en {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.menu-section {
  padding: 0.5rem 1rem;
  border-top: 1px solid var(--cds-border-subtle-01);
}
.menu-section.sort {
  padding: 0.25rem 0;
}
.menu-item {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  width: 100%;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  padding: 0.5rem 1rem;
  cursor: pointer;
  text-align: left;
}
.menu-item:hover {
  background: var(--cds-layer-hover-01);
}
.menu-item:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.menu-item.on {
  font-weight: 600;
}
.menu-item .check {
  margin-left: auto;
  color: var(--cds-icon-interactive, var(--cds-focus));
}
.hint {
  margin-top: 0.25rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
/* several sorts in one column (grammar): one row each, “Stem  [↓ A → Z] [↑ Z → A]” */
.sort-by.compact {
  display: grid;
  grid-template-columns: 1fr auto auto;
  align-items: center;
  padding-left: 1rem;
}
.sort-name {
  font-size: 0.8125rem;
  color: var(--cds-text-secondary);
}
.sort-by.compact .menu-item {
  width: auto;
  padding: 0.375rem 0.625rem;
  gap: 0.25rem;
}
.sort-by.compact .menu-item .check {
  display: none; /* the pressed look says it */
}
.sort .hint {
  padding: 0 1rem 0.25rem;
}
.menu-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  padding: 0.5rem 0.5rem 0.5rem 1rem;
  border-top: 1px solid var(--cds-border-subtle-01);
  position: sticky;
  bottom: 0;
  background: var(--cds-layer-01);
}
.foot-buttons {
  display: flex;
}
.all-filters {
  display: inline-flex;
  align-items: center;
  gap: 0.375rem;
  border: 0;
  padding: 0.25rem 0;
  background: none;
  color: var(--cds-link-primary);
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
  white-space: nowrap;
}
.all-filters:hover {
  text-decoration: underline;
}
.all-filters:focus-visible {
  outline: 2px solid var(--cds-focus);
}
</style>
