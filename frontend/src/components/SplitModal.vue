<script setup>
// Which part of speech of an entry to make an entry of its own.
import { computed, ref } from 'vue'
import { superscript } from '../lib/format.js'

const props = defineProps({
  entry: { type: Object, required: true },
  parts: { type: Array, required: true }, // its parts of speech that can be split off
})
const emit = defineEmits(['close', 'split'])

// the later ones are the extra ones
const chosen = ref(props.parts.at(-1).id)
const options = computed(() => props.parts.map((p) => ({
  value: p.id, label: p.pos || 'part of speech', hint: p.glosses.map((g) => g.text).join('; '),
})))
const part = computed(() => props.parts.find((p) => p.id === chosen.value))
</script>

<template>
  <Teleport to="body">
    <cds-modal open size="xs" prevent-close-on-click-outside @cds-modal-closed="emit('close')">
      <cds-modal-header>
        <cds-modal-close-button></cds-modal-close-button>
        <cds-modal-label>{{ entry.headword }}{{ superscript(entry.homonym) }}</cds-modal-label>
        <cds-modal-heading>Split entry</cds-modal-heading>
      </cds-modal-header>
      <cds-modal-body>
        <p class="what">The part of speech you choose moves, with its meanings, to a new entry <strong>{{ entry.headword }}</strong>. The new entry gets a copy of the etymology and cognates; notes, see-also links and derived terms stay here.</p>
        <AppDropdown v-model="chosen" label="Part of speech to split off" :options="options" />
        <p class="cds--form__helper-text meanings">{{ part.glosses.map((g) => `${g.emoji} ${g.text}`.trim()).join('; ') }}</p>
      </cds-modal-body>
      <cds-modal-footer>
        <cds-modal-footer-button kind="secondary" @click="emit('close')">Cancel</cds-modal-footer-button>
        <cds-modal-footer-button kind="primary" @click="emit('split', part)">Split</cds-modal-footer-button>
      </cds-modal-footer>
    </cds-modal>
  </Teleport>
</template>

<style scoped>
.what { margin-bottom: 1rem; }
.meanings { margin-top: 0.5rem; overflow-wrap: anywhere; }
</style>
