<script setup>
// A dialog that explains an action (in the slot) and asks for one choice from a list:
//   <ChoiceModal title="Split entry" field="Part of speech" :options="[{ value, label, hint }]" …>
// The hint of the chosen option is shown in full under the field. Further fields go in the slot
// “more”, below it.
import { computed, ref } from 'vue'

const props = defineProps({
  label: { type: String, default: '' }, // small, above the title
  title: { type: String, required: true },
  field: { type: String, required: true },
  options: { type: Array, required: true },
  initial: { type: [String, Number], default: null }, // the value chosen at first; else the first
  confirmText: { type: String, default: 'OK' },
  danger: Boolean,
})
const emit = defineEmits(['close', 'choose'])

const chosen = ref(props.initial ?? props.options[0].value)
const hint = computed(() => props.options.find((o) => o.value === chosen.value)?.hint)
</script>

<template>
  <Teleport to="body">
    <cds-modal open size="xs" prevent-close-on-click-outside @cds-modal-closed="emit('close')">
      <cds-modal-header>
        <cds-modal-close-button></cds-modal-close-button>
        <cds-modal-label v-if="label">{{ label }}</cds-modal-label>
        <cds-modal-heading>{{ title }}</cds-modal-heading>
      </cds-modal-header>
      <cds-modal-body>
        <p class="what"><slot :chosen="chosen"></slot></p>
        <AppDropdown v-model="chosen" :label="field" :options="options" />
        <p v-if="hint" class="cds--form__helper-text hint">{{ hint }}</p>
        <div v-if="$slots.more" class="more"><slot name="more"></slot></div>
      </cds-modal-body>
      <cds-modal-footer>
        <cds-modal-footer-button kind="secondary" @click="emit('close')">Cancel</cds-modal-footer-button>
        <cds-modal-footer-button :kind="danger ? 'danger' : 'primary'" @click="emit('choose', chosen)">{{ confirmText }}</cds-modal-footer-button>
      </cds-modal-footer>
    </cds-modal>
  </Teleport>
</template>

<style scoped>
.what { margin-bottom: 1rem; }
.hint { margin-top: 0.5rem; overflow-wrap: anywhere; }
.more { margin-top: 1rem; }
</style>
