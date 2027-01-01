<script setup>
// The floating list of AppDropdown and AppCombobox (see lib/floating.js): options with a
// hint, the chosen one ticked, the keyboard-active one highlighted. Slots: `header` (a search
// field) and `footer` (e.g. “new language”). Marked data-floating-layer so that popovers holding
// a field know a click in it is not a click outside them.
import { inject, nextTick, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import GlossText from './GlossText.vue'

const props = defineProps({
  id: { type: String, required: true }, // id of the listbox; options get `${id}-opt-${i}`
  options: { type: Array, required: true }, // [{ value, label, hint?, disabled?, serif?, divided? }]; divided: a line above it
  active: { type: Number, default: -1 },
  isSelected: { type: Function, default: () => false },
  menuStyle: { type: Object, required: true },
  size: { type: String, default: 'md' },
  label: { type: String, default: '' },
  emptyText: { type: String, default: 'Nothing matches.' },
})
const emit = defineEmits(['choose', 'hover'])

const el = ref(null)
// in a modal dialog the list has to be inside it: nothing outside can be seen or clicked
const place = inject('floating-place', 'body')
const optionId = (i) => `${props.id}-opt-${i}`
function scrollToActive() {
  nextTick(() => el.value?.querySelector(`#${CSS.escape(optionId(props.active))}`)?.scrollIntoView({ block: 'nearest' }))
}
defineExpose({ el, optionId, scrollToActive })
</script>

<template>
  <Teleport :to="place">
    <div ref="el" class="dd-menu" :class="`size-${size}`" data-floating-layer :style="menuStyle">
      <slot name="header" />
      <ul v-if="options.length || emptyText" :id="id" role="listbox" class="dd-list" :aria-label="label || undefined">
        <template v-for="(o, i) in options" :key="String(o.value)">
          <li v-if="o.divided" class="dd-divider" role="presentation" />
          <li
            :id="optionId(i)"
            role="option"
            class="dd-option"
            :class="{ active: i === active, selected: isSelected(o), disabled: o.disabled }"
            :aria-selected="isSelected(o)"
            :aria-disabled="o.disabled || undefined"
            @pointerenter="!o.disabled && emit('hover', i)"
            @pointerdown.prevent
            @click="!o.disabled && emit('choose', o)"
          >
            <span class="dd-option-label" :class="{ serif: o.serif }">{{ o.label }}</span>
            <span v-if="o.hint" class="dd-hint"><GlossText :text="o.hint" /></span>
            <AppIcon v-if="isSelected(o)" name="Checkmark" class="dd-check" />
          </li>
        </template>
        <li v-if="!options.length && emptyText" class="dd-empty">{{ emptyText }}</li>
      </ul>
      <slot name="footer" />
    </div>
  </Teleport>
</template>

<style scoped>
.dd-menu {
  position: fixed;
  z-index: 9000;
  display: flex;
  flex-direction: column;
  margin-block: 0.25rem;
  border-radius: 1.25rem;
  background: var(--color-raised);
  color: var(--color-ink);
  box-shadow: var(--shadow-float);
  overflow: hidden;
}
.dd-list {
  overflow-y: auto;
  scrollbar-width: thin;
  padding: 0.375rem;
}
.dd-option {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  min-height: 2.25rem;
  padding: 0.5rem 0.875rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
  line-height: 1.3;
  cursor: pointer;
  border-radius: 1rem;
}
.dd-divider {
  margin: 0.375rem 0.875rem;
  border-top: 1px solid var(--color-line);
}
.dd-option.active {
  background: var(--color-hover);
  color: var(--color-ink);
}
.dd-option.selected {
  background: var(--color-selected);
  color: var(--color-ink);
}
.dd-option.selected.active {
  background: var(--color-selected-strong);
}
.dd-option.disabled {
  color: var(--color-ink-ghost);
  cursor: not-allowed;
}
.dd-option-label {
  flex: 0 1 auto;
  min-width: 0;
}
.dd-option-label.serif {
  font-family: var(--font-word);
  font-weight: 600;
  font-size: 0.9375rem;
  color: var(--color-ink);
}
.dd-hint {
  flex: 1 1 0; /* only the room the label leaves: a long hint must not squeeze it */
  min-width: 0;
  color: var(--color-ink-faint);
  font-size: 0.75rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dd-check {
  flex: 0 0 auto;
  margin-left: auto;
  align-self: center;
  color: var(--color-ink);
}
.size-sm .dd-option {
  min-height: 2rem;
  padding-block: 0.375rem;
}
.dd-empty,
:slotted(.dd-note) {
  padding: 0.625rem 1rem;
  color: var(--color-ink-faint);
  font-size: 0.75rem;
  line-height: 1.35;
}
:slotted(.dd-note) {
  border-top: 1px solid var(--color-line);
}
/* a field of its own inside the list, clear of its rounded corners */
:slotted(.dd-search) {
  flex: 0 0 auto;
  height: 2.25rem;
  margin: 0.375rem 0.375rem 0;
  padding: 0 0.875rem;
  border: 1px solid var(--color-line-strong);
  border-radius: 1rem;
  background: var(--color-field);
  color: var(--color-ink);
  font: inherit;
  font-size: 0.875rem;
}
@media (max-width: 640px) {
  :slotted(.dd-search) { font-size: 0.9375rem; } /* below 16px, iPhones zoom in on it */
}
:slotted(.dd-search:focus) {
  outline: 2px solid var(--color-focus);
  outline-offset: -1px;
}
</style>
