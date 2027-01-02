<script setup>
// The visitor's settings. A change shows at once and is kept in this browser.
import { settings } from '../lib/settings.js'
import { ref } from 'vue'
import AppIcon from './AppIcon.vue'
import AppModal from './AppModal.vue'
import { respell } from '../lib/oderian.js'

defineProps({ open: Boolean })
const emit = defineEmits(['update:open'])

const SAMPLE = 'wadgarinas urdabāgs'
// one word each: a toggle at the end of the line
const SECTIONS = [
  {
    key: 'display', title: 'Display',
    toggles: [
      { key: 'theme', label: 'Theme', options: [{ value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }] },
      { key: 'listView', label: 'List view', options: [{ value: 'modern', label: 'Modern' }, { value: 'spreadsheet', label: 'Spreadsheet' }] },
      { key: 'listSort', label: 'Default order', options: [{ value: 'alphabetical', label: 'Alphabetical' }, { value: 'recent', label: 'Most recent' }] },
    ],
  },
  {
    key: 'language', title: 'Language',
    toggles: [
      { key: 'reflex', label: 'Proto-Indo-European /p/ becomes', options: [{ value: 'f', label: 'f' }, { value: 'p', label: 'p' }] },
      { key: 'orthography', label: 'Orthographic style', options: [{ value: 'classical', label: 'Classical' }, { value: 'medieval', label: 'Medieval' }], help: true },
    ],
  },
]
const explained = ref(false) // what the orthographic styles are
</script>

<template>
  <AppModal :open="open" size="sm" title="Settings" @close="emit('update:open', false)">
    <div class="settings">
      <section v-for="section in SECTIONS" :key="section.key" :aria-labelledby="`set-${section.key}`">
        <h3 :id="`set-${section.key}`" class="title-3">{{ section.title }}</h3>
        <template v-for="t in section.toggles" :key="t.key">
          <div class="line" role="radiogroup" :aria-labelledby="`set-${t.key}`">
            <span class="name">
              <span :id="`set-${t.key}`">{{ t.label }}</span>
              <button v-if="t.help" type="button" class="info" :aria-label="`About ${t.label.toLowerCase()}`" title="What is this?" :aria-expanded="explained" aria-controls="set-help" @click="explained = !explained"><AppIcon name="Information" /></button>
            </span>
            <span class="toggle">
              <label v-for="o in t.options" :key="o.value">
                <input :id="`set-${t.key}-${o.value}`" v-model="settings[t.key]" type="radio" class="visually-hidden" :name="`set-${t.key}`" :value="o.value" />
                <span :data-label="o.label">{{ o.label }}</span>
              </label>
            </span>
          </div>
          <p v-if="t.help" v-show="explained" id="set-help" class="explanation">
            Classical spelling marks long vowels with a macron and writes w and j: <em>{{ SAMPLE }}</em>.
            Medieval spelling marks them with an acute, and writes u and i instead: <em>{{ respell(SAMPLE, { orthography: 'medieval' }) }}</em>.
          </p>
        </template>
      </section>
      <p class="hint">Settings are saved in this browser. They only change how words are shown, not the dictionary itself.</p>
    </div>
    <template #footer="{ close }"><button type="button" class="btn btn-primary" @click="close">Done</button></template>
  </AppModal>
</template>

<style scoped>
.settings { display: grid; gap: 2rem; }
section { display: grid; gap: 0.875rem; }
.line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
}
.toggle {
  position: relative;
  flex: none;
  display: grid;
  grid-template-columns: 1fr 1fr;
  padding: 0.1875rem;
  border-radius: var(--radius-chip);
  background: var(--color-fill);

  /* what is behind the chosen one, which slides from one to the other */
  &::before {
    content: '';
    position: absolute;
    inset: 0.1875rem 50% 0.1875rem 0.1875rem;
    border-radius: var(--radius-chip);
    background: var(--color-accent);
    transition: translate 0.2s var(--ease-out);
  }
  &:has(label:last-child :checked)::before { translate: 100%; }

  label { position: relative; } /* holds its hidden input */
  span {
    display: grid;
    place-items: center;
    min-width: 3rem;
    height: 1.875rem;
    padding-inline: 0.875rem;
    border-radius: var(--radius-chip);
    align-content: center;
    color: var(--color-ink-soft);
    transition: color 0.2s var(--ease-out);
    /* room for it in bold, so that nothing moves when it is chosen */
    &::after {
      content: attr(data-label);
      height: 0;
      overflow: hidden;
      font-weight: 600;
      visibility: hidden;
    }
  }
  label:hover span { color: var(--color-ink); }
  input:checked + span {
    color: var(--color-on-accent);
    font-weight: 600;
  }
  input:focus-visible + span {
    outline: 3px solid var(--color-focus);
    outline-offset: 2px;
  }
}
.name {
  display: flex;
  align-items: center;
  gap: 0.125rem;
}
.info {
  display: grid;
  place-items: center;
  width: 2rem;
  height: 2rem;
  margin-block: -0.25rem;
  border-radius: 50%;
  color: var(--color-ink-soft);
  &:hover { background: var(--color-hover); }
  &[aria-expanded='true'] { background: var(--color-fill); color: var(--color-accent); }
}
.explanation {
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
em {
  font-family: var(--font-word);
  font-size: 1rem;
  font-style: normal;
}
.hint { color: var(--color-ink-soft); }
@media (max-width: 640px) {
  .settings { gap: 1.25rem; }
  section { gap: 0.625rem; }
  .line {
    flex-wrap: wrap; /* a wide toggle goes below its name */
    gap: 0.375rem 0.625rem;
    > :first-child { flex: 1 0 4.25rem; }
  }
  .toggle span { padding-inline: 0.625rem; }
}
@media (max-width: 22rem) {
  .toggle span { padding-inline: 0.25rem; }
}
</style>
