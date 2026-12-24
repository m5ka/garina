<script setup>
// The visitor's settings. A change shows at once and is kept in this browser.
import { settings } from '../lib/settings.js'
import { respell } from '../lib/oderian.js'

defineProps({ open: Boolean })
const emit = defineEmits(['update:open'])

const SAMPLE = 'wadgarinas urdabāgs'
const GROUPS = [
  { key: 'theme', label: 'Theme', options: [{ value: 'g10', label: 'Light' }, { value: 'g100', label: 'Dark' }] },
  {
    key: 'orthography', label: 'Orthographic style', options: [
      { value: 'classical', label: 'Classical', help: 'Macrons on long vowels, w and j:', sample: SAMPLE },
      { value: 'medieval', label: 'Medieval', help: 'Acutes on long vowels, u and i for w and j:', sample: respell(SAMPLE, { orthography: 'medieval' }) },
    ],
  },
  {
    key: 'reflex', label: 'Reflex of Proto-Indo-European /p/', options: [
      { value: 'f', label: 'f' },
      { value: 'p', label: 'p', help: 'Every f in an Oderian word is written p.' },
    ],
  },
]
</script>

<template>
  <cds-modal :open="open || null" size="sm" @cds-modal-closed="emit('update:open', false)">
    <cds-modal-header>
      <cds-modal-close-button></cds-modal-close-button>
      <cds-modal-heading>Settings</cds-modal-heading>
    </cds-modal-header>
    <cds-modal-body>
      <div class="settings">
        <fieldset v-for="g in GROUPS" :key="g.key">
          <legend class="cds--label">{{ g.label }}</legend>
          <div v-for="o in g.options" :key="o.value" class="option">
            <input :id="`set-${g.key}-${o.value}`" v-model="settings[g.key]" type="radio" :name="`set-${g.key}`" :value="o.value" :aria-describedby="o.help ? `set-${g.key}-${o.value}-help` : null" />
            <label :for="`set-${g.key}-${o.value}`">{{ o.label }}</label>
            <p v-if="o.help" :id="`set-${g.key}-${o.value}-help`" class="cds--form__helper-text">{{ o.help }} <em v-if="o.sample">{{ o.sample }}</em></p>
          </div>
        </fieldset>
        <p class="hint">Settings are saved in this browser. They only change how words are shown, not the dictionary itself.</p>
      </div>
    </cds-modal-body>
    <cds-modal-footer>
      <cds-modal-footer-button kind="primary" data-modal-close>Done</cds-modal-footer-button>
    </cds-modal-footer>
  </cds-modal>
</template>

<style scoped>
.settings { display: flex; flex-direction: column; gap: 1.5rem; padding-bottom: 1rem; }
fieldset { margin: 0; padding: 0; border: 0; }
.option {
  display: grid;
  grid-template-columns: auto 1fr;
  gap: 0.125rem 0.5rem;
  align-items: center;
}
.option + .option { margin-top: 0.75rem; }
.option input {
  /* Carbon's radio button */
  appearance: none;
  box-sizing: border-box;
  width: 1.125rem;
  height: 1.125rem;
  margin: 0;
  border: 1px solid var(--cds-icon-primary);
  border-radius: 50%;
  cursor: pointer;
}
.option input:checked { background: radial-gradient(circle, var(--cds-icon-primary) 0 0.25rem, transparent 0.3rem); }
.option input:focus-visible { outline: 2px solid var(--cds-focus); outline-offset: 1.5px; }
.option label { font-size: 0.875rem; cursor: pointer; }
.option .cds--form__helper-text { grid-column: 2; margin: 0; }
.option em { font-family: var(--garina-serif); font-size: 0.875rem; }
.hint { color: var(--cds-text-secondary); font-size: 0.875rem; }
</style>
