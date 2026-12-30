<script setup>
// “+ Synonym”: a small button that turns into a search field, for picking one or several things.
// It goes back to a button when left empty, or on Esc.
import { nextTick, ref } from 'vue'

const props = defineProps({
  label: { type: String, required: true }, // on the button
  name: { type: String, required: true }, // what the field is for (“Add a synonym”)
  placeholder: { type: String, default: '' },
  options: { type: Array, default: () => [] }, // these are passed on: see AppCombobox
  search: { type: Function, default: null },
  createLabel: { type: Function, default: null },
  // (text) => option or null: what text left in the field stands for, so it isn't lost
  keep: { type: Function, default: null },
})
const emit = defineEmits(['pick'])

const open = ref(false)
const button = ref(null)
const field = ref(null)
async function start() {
  open.value = true
  await nextTick()
  field.value?.focus()
}
async function cancel() {
  open.value = false
  await nextTick()
  button.value?.focus()
}
function onLeave(text) {
  if (!open.value) return
  const option = text && props.keep?.(text)
  if (option) emit('pick', option)
  if (option || !text) open.value = false
}
</script>

<template>
  <span class="add-picker">
    <button v-if="!open" ref="button" type="button" class="add-chip" :aria-label="name" @click="start">+ {{ label }}</button>
    <AppCombobox
      v-else
      ref="field"
      class="picker-field"
      size="sm"
      clear-on-pick
      :options="options"
      :search="search"
      :create-label="createLabel"
      :aria-label="name"
      :placeholder="placeholder"
      @pick="(o) => emit('pick', o)"
      @leave="onLeave"
      @keydown.esc.stop.prevent="cancel"
    />
  </span>
</template>

<style scoped>
.add-picker {
  display: inline-flex;
  max-width: 100%;
}
.picker-field {
  width: 20rem;
  max-width: 100%;
}
</style>
