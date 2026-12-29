<script setup>
// The fields of a list of filter sections (see lib/columns.js), shared by the column menus and
// the Filters panel. Every change is emitted at once as a query patch; text after a short pause.
import { computed, onBeforeUnmount, reactive, watch } from 'vue'
import { api } from '../lib/api.js'
import { superscript } from '../lib/format.js'
import { oderian, respelled } from '../lib/settings.js'
import { splitList } from '../lib/columns.js'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  sections: { type: Array, required: true },
  query: { type: Object, required: true },
  names: { type: Object, default: () => ({}) }, // headwords of entries, for “formed with”
  idPrefix: { type: String, default: 'ff' },
})
const emit = defineEmits(['update'])

// a section that `needs` another filter shows once that is set
const shownSections = computed(() => props.sections.filter((s) => !s.needs || props.query[s.needs]))

const drafts = reactive({})
const searches = reactive({})
const timers = {}
for (const s of props.sections) if (s.type === 'text') drafts[s.param] = props.query[s.param] || ''
// keep fields in step when a filter is changed elsewhere (a chip removed, “Clear all” …)
watch(() => props.sections.filter((s) => s.type === 'text').map((s) => props.query[s.param] || ''), () => {
  for (const s of props.sections) {
    if (s.type === 'text' && !timers[s.param]) drafts[s.param] = props.query[s.param] || ''
  }
})

function setText(param) {
  clearTimeout(timers[param])
  timers[param] = setTimeout(() => {
    delete timers[param]
    emit('update', { [param]: drafts[param].trim() })
  }, 350)
}
function flush() {
  for (const [param, t] of Object.entries(timers)) {
    clearTimeout(t)
    delete timers[param]
    if ((drafts[param] ?? '').trim() !== (props.query[param] || '')) emit('update', { [param]: drafts[param].trim() })
  }
}
defineExpose({ flush })
onBeforeUnmount(flush)

const selected = (s) => splitList(props.query[s.param])
function toggle(s, value) {
  const list = selected(s)
  const next = list.includes(value) ? list.filter((v) => v !== value) : [...list, value]
  emit('update', { [s.param]: next.join(',') })
}
function visibleOptions(s) {
  const needle = (searches[s.param] || '').toLowerCase()
  const list = needle ? s.options.filter((o) => o.label.toLowerCase().includes(needle)) : s.options
  // ticked options stay on top of long lists, so they are easy to find again
  if (!s.searchable) return list
  const on = new Set(selected(s))
  return [...list.filter((o) => on.has(o.value)), ...list.filter((o) => !on.has(o.value))]
}

// “Formed with”: pick an entry by typing its spelling
async function findEntries(q) {
  const found = await api.get('/lookup', { q, limit: 8, respelled: respelled.value })
  return found.map((e) => ({ value: e.id, label: oderian(e.headword) + superscript(e.homonym), headword: e.headword, hint: e.gloss, serif: true }))
}
function pickEntry(s, o) {
  props.names[o.value] = o.headword
  emit('update', { [s.param]: String(o.value) })
}
</script>

<template>
  <div class="filter-fields">
    <div v-for="s in shownSections" :key="s.param" class="field" :data-param="s.param">
      <!-- free text -->
      <template v-if="s.type === 'text'">
        <label class="label" :for="`${idPrefix}-${s.param}`">{{ s.label }}</label>
        <div class="clearable">
          <input
            :id="`${idPrefix}-${s.param}`"
            v-model="drafts[s.param]"
            class="input"
            :placeholder="s.placeholder"
            autocomplete="off"
            spellcheck="false"
            @input="setText(s.param)"
            @keydown.enter="flush()"
          />
          <button v-if="drafts[s.param]" type="button" class="clear-text" :aria-label="`Clear ${s.label.toLowerCase()}`" @click="drafts[s.param] = ''; setText(s.param); flush()">
            <AppIcon name="Close" />
          </button>
        </div>
        <p v-if="s.help" class="help">{{ s.help }}</p>
      </template>

      <!-- tick any number of options -->
      <fieldset v-else-if="s.type === 'multi'">
        <legend class="label">
          {{ s.label }}
          <span v-if="selected(s).length" class="picked">{{ selected(s).length }} picked</span>
        </legend>
        <input
          v-if="s.searchable"
          v-model="searches[s.param]"
          class="input input-sm option-search"
          :placeholder="`Find ${s.label.toLowerCase()}…`"
          :aria-label="`Find ${s.label.toLowerCase()}`"
        />
        <ul class="options" :class="{ scroll: s.searchable && s.options.length > 8, 'two-columns': s.columns === 2 }">
          <li v-for="o in visibleOptions(s)" :key="o.value">
            <label class="option" :class="{ on: selected(s).includes(o.value) }">
              <input type="checkbox" :checked="selected(s).includes(o.value)" @change="toggle(s, o.value)" />
              <span class="option-label">
                {{ o.label }}
                <span v-if="o.help" class="option-help">{{ o.help }}</span>
              </span>
              <span v-if="o.count != null" class="count">{{ o.count }}</span>
            </label>
          </li>
          <li v-if="!visibleOptions(s).length" class="help">Nothing matches.</li>
        </ul>
        <p v-if="s.help" class="help">{{ s.help }}</p>
      </fieldset>

      <!-- one of a list -->
      <template v-else-if="s.type === 'select'">
        <AppDropdown
          :id="`${idPrefix}-${s.param}`"
          :label="s.label"
          :model-value="query[s.param] || ''"
          :options="[{ value: '', label: s.empty }, ...s.options]"
          @change="(v) => emit('update', { [s.param]: v })"
        />
      </template>

      <!-- on / off -->
      <label v-else-if="s.type === 'check'" class="option check" :class="{ on: query[s.param] === '1' }">
        <input type="checkbox" :checked="query[s.param] === '1'" @change="emit('update', { [s.param]: $event.target.checked ? '1' : '' })" />
        <span class="option-label">
          {{ s.label }}
          <span v-if="s.help" class="option-help">{{ s.help }}</span>
        </span>
      </label>

      <!-- from … to … -->
      <fieldset v-else-if="s.type === 'daterange'">
        <legend class="label">{{ s.label }}</legend>
        <div class="date-range">
          <input type="date" class="input" :aria-label="`${s.label}: from`" :value="query[s.param] || ''" @change="emit('update', { [s.param]: $event.target.value })" />
          <span class="and">and</span>
          <input type="date" class="input" :aria-label="`${s.label}: until`" :value="query[s.to] || ''" @change="emit('update', { [s.to]: $event.target.value })" />
        </div>
      </fieldset>

      <!-- an entry, found by its spelling -->
      <template v-else-if="s.type === 'entry'">
        <label class="label" :for="`${idPrefix}-${s.param}`">{{ s.label }}</label>
        <div v-if="query[s.param]" class="picked-entry">
          <RouterLink :to="{ name: 'entry', params: { id: query[s.param] } }" class="picked-name">{{ oderian(names[query[s.param]]) || `#${query[s.param]}` }}</RouterLink>
          <button type="button" class="clear-text" :aria-label="`Clear ${s.label.toLowerCase()}`" @click="emit('update', { [s.param]: '' })"><AppIcon name="Close" /></button>
        </div>
        <AppCombobox
          v-else
          :id="`${idPrefix}-${s.param}`"
          :search="findEntries"
          clear-on-pick
          :placeholder="s.placeholder"
          :aria-label="s.label"
          @pick="(o) => pickEntry(s, o)"
        />
        <p v-if="s.help" class="help">{{ s.help }}</p>
      </template>
    </div>
  </div>
</template>

<style scoped>
.filter-fields {
  display: flex;
  flex-direction: column;
  gap: 1.25rem;
  --ff-field: var(--color-field);
  --dd-bg: var(--ff-field);
}
fieldset {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}
legend.label {
  display: flex;
  width: 100%;
  align-items: baseline;
}
.picked {
  margin-left: auto;
  color: var(--color-link);
}
.input,
:deep(.app-combobox .input) {
  background: var(--ff-field);
  width: 100%;
}
.clearable {
  position: relative;
}
.clearable .input {
  padding-right: 2.5rem;
}
.clear-text {
  position: absolute;
  right: 0;
  top: 0;
  bottom: 0;
  width: 2.5rem;
  display: grid;
  place-items: center;
  background: none;
  color: var(--color-ink-soft);
  cursor: pointer;
}
.clear-text:hover {
  color: var(--color-ink);
}
.clear-text:focus-visible {
  outline-offset: -2px;
}
.option-search {
  margin-bottom: 0.25rem;
}

.options.two-columns {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 0.5rem;
}
.options.scroll {
  max-height: 13.5rem;
  overflow-y: auto;
  scrollbar-width: thin;
}
.option {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  padding: 0.3125rem 0.5rem;
  margin-inline: -0.5rem;
  border-radius: 0.75rem;
  font-size: 0.9375rem;
  line-height: 1.25;
  cursor: pointer;
  color: var(--color-ink-soft);
}
.option:hover {
  background: var(--color-hover);
  color: var(--color-ink);
}
.option.on {
  color: var(--color-ink);
  font-weight: 600;
}
.option input {
  margin: 0.125rem 0 0;
  accent-color: var(--color-accent);
  width: 1rem;
  height: 1rem;
  flex: 0 0 auto;
}
.option-label {
  flex: 1;
  min-width: 0;
}
.option-help {
  display: block;
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
.count {
  color: var(--color-ink-faint);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}
.date-range {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.date-range .and {
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
@media (max-width: 640px) {
  /* two date fields don't fit side by side on a phone */
  .date-range {
    flex-direction: column;
    align-items: stretch;
    gap: 0.25rem;
  }
}
.picked-entry {
  display: flex;
  align-items: center;
  position: relative;
  height: 2.5rem;
  padding: 0 2.5rem 0 1rem;
  border: 1px solid var(--color-line-strong);
  border-radius: var(--radius-control);
  background: var(--ff-field);
}
.picked-name {
  font-family: var(--font-word);
  font-weight: 500;
  font-size: 1rem;
  color: var(--color-link);
  text-decoration: none;
}
</style>
