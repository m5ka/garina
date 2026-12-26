<script setup>
// The fields of a list of filter sections (see lib/columns.js), shared by the column menus and
// the Filters panel. Every change is emitted at once as a query patch; text after a short pause.
import { computed, onBeforeUnmount, reactive, watch } from 'vue'
import { api } from '../lib/api.js'
import { superscript } from '../lib/format.js'
import { oderian, respelled } from '../lib/settings.js'
import { splitList } from '../lib/columns.js'
import CdsIcon from './CdsIcon.vue'

const props = defineProps({
  sections: { type: Array, required: true },
  query: { type: Object, required: true },
  names: { type: Object, default: () => ({}) }, // headwords of entries, for “formed with”
  idPrefix: { type: String, default: 'ff' },
  compact: Boolean, // column menu: smaller fields
})
const emit = defineEmits(['update', 'submit'])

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
  <div class="filter-fields" :class="{ compact }">
    <div v-for="s in shownSections" :key="s.param" class="field" :data-param="s.param">
      <!-- free text -->
      <template v-if="s.type === 'text'">
        <label class="cds--label" :for="`${idPrefix}-${s.param}`">{{ s.label }}</label>
        <div class="text-wrap">
          <input
            :id="`${idPrefix}-${s.param}`"
            v-model="drafts[s.param]"
            class="cds--text-input"
            :class="{ 'cds--text-input--sm': compact }"
            :placeholder="s.placeholder"
            autocomplete="off"
            spellcheck="false"
            @input="setText(s.param)"
            @keydown.enter="flush(); emit('submit')"
          />
          <button v-if="drafts[s.param]" type="button" class="clear-text" :aria-label="`Clear ${s.label.toLowerCase()}`" @click="drafts[s.param] = ''; setText(s.param); flush()">
            <CdsIcon name="Close" />
          </button>
        </div>
        <p v-if="s.help" class="help">{{ s.help }}</p>
      </template>

      <!-- tick any number of options -->
      <fieldset v-else-if="s.type === 'multi'">
        <legend class="cds--label">
          {{ s.label }}
          <span v-if="selected(s).length" class="picked">{{ selected(s).length }} picked</span>
        </legend>
        <input
          v-if="s.searchable"
          v-model="searches[s.param]"
          class="cds--text-input cds--text-input--sm option-search"
          :placeholder="`Find ${s.label.toLowerCase()}…`"
          :aria-label="`Find ${s.label.toLowerCase()}`"
        />
        <ul class="options" :class="{ scroll: s.searchable && s.options.length > 8, grid: s.columns === 2 && !compact }">
          <li v-for="o in visibleOptions(s)" :key="o.value">
            <label class="option" :class="{ on: selected(s).includes(o.value) }">
              <input type="checkbox" :checked="selected(s).includes(o.value)" @change="toggle(s, o.value)" />
              <span class="option-label">
                {{ o.label }}
                <span v-if="o.help && !compact" class="option-help">{{ o.help }}</span>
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
          :size="compact ? 'sm' : 'md'"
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
          <span v-if="s.help && !compact" class="option-help">{{ s.help }}</span>
        </span>
      </label>

      <!-- from … to … -->
      <fieldset v-else-if="s.type === 'daterange'">
        <legend class="cds--label">{{ s.label }}</legend>
        <div class="date-range">
          <input type="date" class="cds--text-input" :class="{ 'cds--text-input--sm': compact }" :aria-label="`${s.label}: from`" :value="query[s.param] || ''" @change="emit('update', { [s.param]: $event.target.value })" />
          <span class="and">and</span>
          <input type="date" class="cds--text-input" :class="{ 'cds--text-input--sm': compact }" :aria-label="`${s.label}: until`" :value="query[s.to] || ''" @change="emit('update', { [s.to]: $event.target.value })" />
        </div>
      </fieldset>

      <!-- an entry, found by its spelling -->
      <template v-else-if="s.type === 'entry'">
        <label class="cds--label" :for="`${idPrefix}-${s.param}`">{{ s.label }}</label>
        <div v-if="query[s.param]" class="picked-entry">
          <RouterLink :to="{ name: 'entry', params: { id: query[s.param] } }" class="picked-name">{{ oderian(names[query[s.param]]) || `#${query[s.param]}` }}</RouterLink>
          <button type="button" class="clear-text" :aria-label="`Clear ${s.label.toLowerCase()}`" @click="emit('update', { [s.param]: '' })"><CdsIcon name="Close" /></button>
        </div>
        <AppCombobox
          v-else
          :id="`${idPrefix}-${s.param}`"
          :search="findEntries"
          clear-on-pick
          :size="compact ? 'sm' : 'md'"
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
  --ff-field: var(--cds-field-02, var(--cds-field));
  --dd-bg: var(--ff-field);
}
.filter-fields.compact {
  gap: 0;
}
.compact .field {
  padding: 0.625rem 1rem;
  border-top: 1px solid var(--cds-border-subtle-01);
}
fieldset {
  border: 0;
  margin: 0;
  padding: 0;
  min-width: 0;
}
legend.cds--label {
  display: flex;
  width: 100%;
  align-items: baseline;
}
.picked {
  margin-left: auto;
  color: var(--cds-link-primary);
}
.cds--text-input,
:deep(.app-combobox .cds--text-input) {
  background: var(--ff-field);
  width: 100%;
}
.text-wrap {
  position: relative;
}
.text-wrap .cds--text-input {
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
  border: 0;
  background: none;
  color: var(--cds-icon-secondary);
  cursor: pointer;
}
.clear-text:hover {
  color: var(--cds-icon-primary);
}
.clear-text:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.help {
  margin-top: 0.375rem;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  line-height: 1.35;
}
.option-search {
  margin-bottom: 0.25rem;
}
.options {
  list-style: none;
  margin: 0;
  padding: 0;
}
.options.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  column-gap: 0.5rem;
}
.options.scroll {
  max-height: 13.5rem;
  overflow-y: auto;
  border-bottom: 1px solid var(--cds-border-subtle-01);
}
.option {
  display: flex;
  align-items: flex-start;
  gap: 0.5rem;
  padding: 0.3125rem 0.25rem;
  font-size: 0.875rem;
  line-height: 1.25;
  cursor: pointer;
  color: var(--cds-text-secondary);
}
.option:hover {
  background: var(--cds-layer-hover-01);
  color: var(--cds-text-primary);
}
.option.on {
  color: var(--cds-text-primary);
}
.option input {
  margin: 0.125rem 0 0;
  accent-color: var(--cds-interactive, var(--cds-focus));
  width: 1rem;
  height: 1rem;
  flex: 0 0 auto;
}
.option.check {
  padding-inline: 0;
}
.option-label {
  flex: 1;
  min-width: 0;
}
.option-help {
  display: block;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.count {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}
.date-range {
  display: flex;
  align-items: center;
  gap: 0.5rem;
}
.date-range .and {
  color: var(--cds-text-helper);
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
  background: var(--ff-field);
  border-bottom: 1px solid var(--cds-border-strong-01);
}
.compact .picked-entry {
  height: 2rem;
  padding-left: 0.75rem;
}
.picked-name {
  font-family: var(--garina-serif);
  font-weight: 600;
  font-size: 1rem;
  color: var(--cds-link-primary);
  text-decoration: none;
}
</style>
