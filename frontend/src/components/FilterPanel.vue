<script setup>
// Everything the word list can be filtered by: words or affixes, then the filters in groups (word, grammar, meaning, history, etymology …). A panel at the right of the
// window, beside the list where there is room; changes apply live.
import { computed, nextTick, onMounted, reactive, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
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
const total = computed(() => props.groups.reduce((n, g) => n + activeIn(g), 0) + !!props.query.kind)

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
  ;(field || box)?.querySelector('input, [aria-pressed="true"], button:not(.group-head)')?.focus({ preventScroll: true })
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
  <aside ref="root" class="filter-panel" aria-label="Filter" @keydown="onKeydown">
    <header class="panel-head">
      <h2 class="title">Filter</h2>
      <span v-if="total" class="active-count">{{ total }} active</span>
      <button type="button" class="panel-close" aria-label="Close" title="Close (Esc)" @click="close"><AppIcon name="Close" /></button>
    </header>

    <div class="groups">
      <div class="basics">
        <div data-group="kind">
          <span id="fp-kind" class="label">Show</span>
          <div class="segments" role="group" aria-labelledby="fp-kind">
            <button type="button" :aria-pressed="!query.kind" @click="emit('update', { kind: '' })">Words</button>
            <button type="button" :aria-pressed="!!query.kind" title="Prefixes and suffixes, which make words" @click="emit('update', { kind: 'affix' })">Affixes</button>
          </div>
        </div>
      </div>

      <section v-for="g in groups" :key="g.key" class="group" :class="{ open: expanded[g.key] }" :data-group="g.key">
        <h3 class="group-title">
          <button
            type="button"
            class="group-head"
            :aria-expanded="!!expanded[g.key]"
            :aria-controls="`fp-${g.key}`"
            @click="expanded[g.key] = !expanded[g.key]"
          >
            <AppIcon :name="g.icon" class="group-icon" />
            <span class="group-names">
              <span>{{ g.label }}</span>
              <span v-if="g.native" class="native">{{ oderian(g.native) }}</span>
            </span>
            <span v-if="activeIn(g)" class="badge" :aria-label="`${activeIn(g)} active`">{{ activeIn(g) }}</span>
            <AppIcon name="ChevronDown" class="chev" />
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
      <button type="button" class="btn" :disabled="!total" @click="emit('clear')">Clear all</button>
      <button type="button" class="btn btn-primary" @click="close">
        <template v-if="loading">Counting…</template>
        <template v-else>Show {{ count.toLocaleString('en-GB') }} {{ noun }}</template>
      </button>
    </footer>
  </aside>
</template>

<style scoped>
.filter-panel {
  position: fixed;
  inset: calc(var(--spacing-header) + 0.5rem) 1rem 1rem auto;
  z-index: 6000;
  width: min(23rem, 100vw - 2rem);
  overflow: hidden;
  display: flex;
  flex-direction: column;
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
  animation: slide-in 140ms cubic-bezier(0.2, 0, 0.38, 0.9);
}
@keyframes slide-in {
  from {
    transform: translateX(1.5rem);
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
  padding: 0.75rem 0.75rem 0.5rem 1.5rem;
}
.title {
  font-size: 1.25rem;
  font-weight: 700;
}
.active-count {
  font-size: 0.75rem;
  color: var(--color-link);
}
.panel-close {
  margin-left: auto;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: none;
  color: var(--color-ink);
  cursor: pointer;
}
.panel-close:hover {
  background: var(--color-hover);
}
.panel-close:focus-visible {
  outline-offset: -2px;
}
.groups {
  flex: 1;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.basics {
  display: grid;
  gap: 1rem;
  padding: 0.25rem 1.5rem 1rem;
}
.segments {
  position: relative;
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.25rem;
  padding: 0.25rem;
  border-radius: 1.25rem;
  background: var(--color-fill);

  /* what is behind the chosen one, which slides from one to the other */
  &::before {
    content: '';
    position: absolute;
    inset: 0.25rem calc(50% + 0.125rem) 0.25rem 0.25rem;
    border-radius: 1rem;
    background: var(--color-accent);
    transition: translate 0.2s var(--ease-out);
  }
  &:has(button:last-child[aria-pressed='true'])::before { translate: calc(100% + 0.25rem); }

  button {
    position: relative;
    transition: color 0.2s var(--ease-out);
    min-height: 2rem;
    padding: 0.25rem 0.75rem;
    border-radius: 1rem;
    color: var(--color-ink-soft);
    font-size: 0.875rem;
    line-height: 1.2;
    &:hover:not([aria-pressed='true']) { background: var(--color-fill-strong); }
    &:focus-visible { outline-offset: -2px; }
  }
  button[aria-pressed='true'] {
    color: var(--color-on-accent);
    font-weight: 600;
  }
}
.group-head {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: calc(100% - 1.5rem);
  margin-inline: 0.75rem;
  padding: 0.625rem 0.75rem;
  border-radius: 1.25rem;
  background: none;
  color: var(--color-ink);
  font-size: 1rem;
  font-weight: 600;
  text-align: left;
  cursor: pointer;
}
.group-head:hover {
  background: var(--color-hover);
}
.group-head:focus-visible {
  outline-offset: -2px;
}
.group-icon {
  color: var(--color-ink-soft);
  flex: 0 0 auto;
}
/* on one baseline, though their typefaces differ */
.group-names {
  display: flex;
  align-items: baseline;
  gap: 0.625rem;
  min-width: 0;
}
.native {
  font-family: var(--font-word);
  font-weight: 400;
  font-size: 1rem;
  color: var(--color-ink-faint);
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
  background: var(--color-accent);
  color: var(--color-on-accent);
  font-size: 0.6875rem;
  font-weight: 600;
  display: inline-grid;
  place-items: center;
}
.chev {
  margin-left: auto;
  flex: 0 0 auto;
  color: var(--color-ink-soft);
  transition: transform 110ms;
}
.group.open .chev {
  transform: rotate(180deg);
}
.group-body {
  padding: 0.25rem 1.5rem 1.25rem;
}
.clear-group {
  margin-top: 1rem;
  background: none;
  color: var(--color-link);
  font-size: 0.875rem;
  cursor: pointer;
}
.clear-group:hover {
  text-decoration: underline;
}
.panel-foot {
  display: grid;
  grid-template-columns: 1fr 1.6fr;
  gap: 0.5rem;
  padding: 0.75rem;
}
.panel-foot .btn {
  max-width: none;
  width: 100%;
}
/* Phones: a full-screen sheet over everything (the header too), rising from the bottom, with
   the result count button always at hand. Dropdowns inside it float above it (z-index 9000). */
@media (max-width: 640px) {
  .filter-panel {
    inset: 0;
    z-index: 8500;
    width: 100%;
    border-radius: 0;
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
    padding: 0.5rem 0.5rem 0.5rem 1.5rem;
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
    min-height: 3rem;
  }
  .group-body {
    padding: 0.25rem 1.5rem 1.25rem;
  }
  .panel-foot {
    padding-bottom: max(0.75rem, env(safe-area-inset-bottom));
  }
  .panel-foot .btn {
    min-height: 3rem;
  }
}
</style>
