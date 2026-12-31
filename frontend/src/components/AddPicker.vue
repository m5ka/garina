<script setup>
// “+ Synonym”: a small button that turns into a search field, for picking one or several things.
// It goes back to a button when left empty, or on Esc. With `kinds`, a dropdown before the field
// says what is looked for.
import { computed, nextTick, ref } from 'vue'

const props = defineProps({
  label: { type: String, required: true }, // on the button
  name: { type: String, required: true }, // what the field is for (“Add a synonym”)
  placeholder: { type: String, default: '' },
  options: { type: Array, default: () => [] }, // these are passed on: see AppCombobox
  search: { type: Function, default: null },
  createLabel: { type: Function, default: null },
  // (text) => option or null: what text left in the field stands for, so it isn't lost
  keep: { type: Function, default: null },
  // [{ value, label, placeholder, search, keep? }]: for each kind, what replaces the props above
  kinds: { type: Array, default: null },
})
const emit = defineEmits(['pick'])

const open = ref(false)
const button = ref(null)
const field = ref(null)
const root = ref(null)
const kind = ref(props.kinds?.[0].value) // stays chosen for the next one
const now = computed(() => props.kinds?.find((k) => k.value === kind.value) ?? props)
async function changeKind() {
  await nextTick()
  field.value?.focus()
  field.value?.searchAgain() // what was typed stays
}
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
let left = '' // the text in the field when the focus went on to the dropdown
function onLeave(text, to) {
  if (!open.value) return
  left = text
  if (root.value?.contains(to)) return
  const option = text && now.value.keep?.(text)
  if (option) emit('pick', option)
  if (option || !text) open.value = false
}
function onLeaveKind(e) {
  // (still the active element: the whole window lost the focus)
  if (!root.value?.contains(e.relatedTarget) && !root.value?.contains(document.activeElement)) onLeave(left, e.relatedTarget)
}
// Clicking the dropdown doesn't blur the field first (to nothing, which would close it), but moves
// the focus on; not every browser focuses a clicked button.
const focusKind = (e) => e.currentTarget.querySelector('button')?.focus()
</script>

<template>
  <span ref="root" class="add-picker">
    <button v-if="!open" ref="button" type="button" class="add-chip" :aria-label="name" @click="start">+ {{ label }}</button>
    <template v-else>
      <span v-if="kinds" class="picker-kind" @mousedown.prevent @click="focusKind" @focusout="onLeaveKind" @keydown.esc.stop.prevent="cancel">
        <AppDropdown v-model="kind" :options="kinds" size="sm" aria-label="What to add" @change="changeKind" />
      </span>
      <AppCombobox
        ref="field"
        class="picker-field"
        size="sm"
        clear-on-pick
        :options="options"
        :search="now.search"
        :create-label="createLabel"
        :aria-label="name"
        :placeholder="now.placeholder"
        @pick="(o) => emit('pick', o)"
        @leave="onLeave"
        @keydown.esc.stop.prevent="cancel"
      />
    </template>
  </span>
</template>

<style scoped>
.add-picker {
  display: inline-flex;
  gap: 0.25rem;
  max-width: 100%;
}
.picker-kind {
  flex: 0 0 8rem;
}
.picker-field {
  flex: 0 1 20rem;
  width: 20rem;
  max-width: 100%;
}
</style>
