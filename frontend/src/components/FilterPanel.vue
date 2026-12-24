<script setup>
// Every filter in one place, grouped (word, grammar, meaning, history, etymology …), including
// those on things the grid doesn't show. Slides over the left of the grid; changes apply live.
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import CdsIcon from './CdsIcon.vue'
import FilterFields from './FilterFields.vue'
import { sectionParams } from '../lib/columns.js'
import { oderian } from '../lib/settings.js'

const props = defineProps({
  groups: { type: Array, required: true },
  query: { type: Object, required: true },
  names: { type: Object, default: () => ({}) },
  count: { type: Number, default: 0 },
  noun: { type: String, default: 'words' },
  loading: Boolean,
  focus: { type: Object, default: null }, // { group, param } to reveal on opening
})
const emit = defineEmits(['update', 'close', 'clear'])

const root = ref(null)
const fieldRefs = {}
const expanded = reactive({})

const activeIn = (g) => g.sections.reduce((n, s) => n + sectionParams(s).filter((p) => props.query[p]).length, 0)
const total = computed(() => props.groups.reduce((n, g) => n + activeIn(g), 0))

function setInitial() {
  let any = false
  for (const g of props.groups) {
    expanded[g.key] = activeIn(g) > 0
    any ||= expanded[g.key]
  }
  if (!any && !props.focus && props.groups[0]) expanded[props.groups[0].key] = true
}
setInitial()

async function reveal(target) {
  if (!target?.group) return
  expanded[target.group] = true
  await nextTick()
  const box = root.value?.querySelector(`[data-group="${target.group}"]`)
  const field = target.param ? box?.querySelector(`[data-param="${target.param}"]`) : null
  ;(field || box)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  ;(field || box)?.querySelector('input, button:not(.group-head)')?.focus({ preventScroll: true })
}
watch(() => props.focus, reveal)

function flushAll() {
  for (const f of Object.values(fieldRefs)) f?.flush()
}
function close() {
  flushAll()
  emit('close')
}
function clearGroup(g) {
  const patch = {}
  for (const s of g.sections) for (const p of sectionParams(s)) patch[p] = ''
  emit('update', patch)
}
function onKeydown(e) {
  if (e.key === 'Escape' && !e.defaultPrevented) {
    e.stopPropagation()
    close()
  }
}

onMounted(async () => {
  await nextTick()
  if (props.focus) reveal(props.focus)
  else root.value?.querySelector('.panel-close')?.focus()
})
</script>

<template>
  <aside ref="root" class="filter-panel" aria-label="Filters" @keydown="onKeydown">
    <header class="panel-head">
      <h2 class="title">Filters</h2>
      <span v-if="total" class="active-count">{{ total }} active</span>
      <button type="button" class="panel-close" aria-label="Close filters" title="Close (Esc)" @click="close"><CdsIcon name="Close" /></button>
    </header>

    <div class="groups">
      <section v-for="g in groups" :key="g.key" class="group" :class="{ open: expanded[g.key] }" :data-group="g.key">
        <h3 class="group-title">
          <button
            type="button"
            class="group-head"
            :aria-expanded="!!expanded[g.key]"
            :aria-controls="`fp-${g.key}`"
            @click="expanded[g.key] = !expanded[g.key]"
          >
            <CdsIcon :name="g.icon" class="group-icon" />
            <span class="group-label">{{ g.label }}</span>
            <span v-if="g.native" class="native">{{ oderian(g.native) }}</span>
            <span v-if="activeIn(g)" class="badge" :aria-label="`${activeIn(g)} active`">{{ activeIn(g) }}</span>
            <CdsIcon name="ChevronDown" class="chev" />
          </button>
        </h3>
        <div v-show="expanded[g.key]" :id="`fp-${g.key}`" class="group-body">
          <FilterFields
            :ref="(el) => (fieldRefs[g.key] = el)"
            :sections="g.sections"
            :query="query"
            :names="names"
            :id-prefix="`fp-${g.key}`"
            @update="(patch) => emit('update', patch)"
          />
          <button v-if="activeIn(g)" type="button" class="clear-group" @click="clearGroup(g)">Clear {{ g.label.toLowerCase() }} filters</button>
        </div>
      </section>
    </div>

    <footer class="panel-foot">
      <button type="button" class="cds--btn cds--btn--ghost" :disabled="!total" @click="emit('clear')">Clear all</button>
      <button type="button" class="cds--btn cds--btn--primary" @click="close">
        <template v-if="loading">Counting…</template>
        <template v-else>Show {{ count.toLocaleString('en-GB') }} {{ noun }}</template>
      </button>
    </footer>
  </aside>
</template>

<style scoped>
.filter-panel {
  position: absolute;
  inset: 0 auto 0 0;
  z-index: 30;
  width: 23rem;
  max-width: 100%;
  display: flex;
  flex-direction: column;
  background: var(--cds-layer-01);
  border-right: 1px solid var(--cds-border-subtle-01);
  box-shadow: 4px 0 12px rgba(0, 0, 0, 0.14);
  animation: slide-in 140ms cubic-bezier(0.2, 0, 0.38, 0.9);
}
@keyframes slide-in {
  from {
    transform: translateX(-1.5rem);
    opacity: 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .filter-panel {
    animation: none;
  }
}
.panel-head {
  display: flex;
  align-items: center;
  gap: 0.75rem;
  padding: 0.75rem 0.5rem 0.75rem 1.25rem;
  border-bottom: 1px solid var(--cds-border-subtle-01);
}
.title {
  font-size: 1.125rem;
  font-weight: 400;
  margin: 0;
}
.active-count {
  font-size: 0.75rem;
  color: var(--cds-link-primary);
}
.panel-close {
  margin-left: auto;
  width: 2.5rem;
  height: 2.5rem;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: var(--cds-icon-primary);
  cursor: pointer;
}
.panel-close:hover {
  background: var(--cds-layer-hover-01);
}
.panel-close:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.groups {
  flex: 1;
  overflow-y: auto;
  overscroll-behavior: contain;
}
.group {
  border-bottom: 1px solid var(--cds-border-subtle-01);
}
.group-title {
  margin: 0;
  font: inherit;
}
.group-head {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  padding: 0.875rem 1rem 0.875rem 1.25rem;
  border: 0;
  background: none;
  color: var(--cds-text-primary);
  font: inherit;
  font-size: 0.875rem;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}
.group-head:hover {
  background: var(--cds-layer-hover-01);
}
.group-head:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.group-icon {
  color: var(--cds-icon-secondary);
  flex: 0 0 auto;
}
.native {
  font-family: var(--garina-serif);
  font-style: italic;
  font-weight: 400;
  font-size: 0.8125rem;
  color: var(--cds-text-helper);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  min-width: 0;
}
.badge {
  min-width: 1.25rem;
  height: 1.25rem;
  padding: 0 0.375rem;
  border-radius: 0.625rem;
  background: var(--cds-interactive, var(--cds-focus));
  color: var(--cds-text-on-color, #fff);
  font-size: 0.6875rem;
  font-weight: 600;
  display: inline-grid;
  place-items: center;
}
.chev {
  margin-left: auto;
  flex: 0 0 auto;
  color: var(--cds-icon-secondary);
  transition: transform 110ms;
}
.group.open .chev {
  transform: rotate(180deg);
}
.group-body {
  padding: 0.25rem 1.25rem 1.25rem;
}
.clear-group {
  margin-top: 1rem;
  border: 0;
  padding: 0;
  background: none;
  color: var(--cds-link-primary);
  font: inherit;
  font-size: 0.75rem;
  cursor: pointer;
}
.clear-group:hover {
  text-decoration: underline;
}
.panel-foot {
  display: grid;
  grid-template-columns: 1fr 1.6fr;
  border-top: 1px solid var(--cds-border-subtle-01);
}
.panel-foot .cds--btn {
  max-width: none;
  width: 100%;
}
/* Phones: a full-screen sheet over everything (the header too), rising from the bottom, with
   the result count button always at hand. Dropdowns inside it float above it (z-index 9000). */
@media (max-width: 640px) {
  .filter-panel {
    position: fixed;
    inset: 0;
    z-index: 8500;
    width: 100%;
    border-right: 0;
    box-shadow: none;
    animation-name: rise;
    animation-duration: 180ms;
  }
  @keyframes rise {
    from {
      transform: translateY(2rem);
      opacity: 0;
    }
  }
  .panel-head {
    padding: 0.5rem 0.25rem 0.5rem 1rem;
    min-height: 3.5rem;
  }
  .title {
    font-size: 1.25rem;
  }
  .panel-close {
    width: 3rem;
    height: 3rem;
  }
  .group-head {
    padding: 1rem 0.75rem 1rem 1rem;
    min-height: 3.25rem;
  }
  .group-body {
    padding: 0.25rem 1rem 1.25rem;
  }
  .panel-foot {
    padding-bottom: env(safe-area-inset-bottom);
    background: var(--cds-layer-01);
  }
  .panel-foot .cds--btn {
    min-height: 3.5rem;
  }
}
</style>
