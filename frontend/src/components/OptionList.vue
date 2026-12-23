<script setup>
// The floating list of AppDropdown and AppCombobox (see lib/floating.js): options with a
// hint, the chosen one ticked, the keyboard-active one highlighted. Slots: `header` (a search
// field) and `footer` (e.g. “new language”). Marked data-floating-layer so that popovers holding
// a field (the column menu) know a click in it is not a click outside them.
import { inject, nextTick, ref } from 'vue'
import CdsIcon from './CdsIcon.vue'

const props = defineProps({
  id: { type: String, required: true }, // id of the listbox; options get `${id}-opt-${i}`
  options: { type: Array, required: true }, // [{ value, label, hint?, disabled?, serif? }]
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
        <li
          v-for="(o, i) in options"
          :id="optionId(i)"
          :key="String(o.value)"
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
          <span v-if="o.hint" class="dd-hint">{{ o.hint }}</span>
          <CdsIcon v-if="isSelected(o)" name="Checkmark" class="dd-check" />
        </li>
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
  background: var(--cds-layer-02, var(--cds-layer-01));
  color: var(--cds-text-primary);
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
  overflow: hidden;
}
.dd-list {
  list-style: none;
  margin: 0;
  padding: 0;
  overflow-y: auto;
}
.dd-option {
  display: flex;
  align-items: baseline;
  gap: 0.5rem;
  min-height: 2.5rem;
  padding: 0.6875rem 1rem 0.5rem;
  color: var(--cds-text-secondary);
  font-size: 0.875rem;
  line-height: 1.3;
  cursor: pointer;
  border-top: 1px solid var(--cds-border-subtle-02, var(--cds-border-subtle-01));
}
.dd-option:first-child {
  border-top-color: transparent;
}
.dd-option.active {
  background: var(--cds-layer-hover-02, var(--cds-layer-hover-01));
  color: var(--cds-text-primary);
}
.dd-option.selected {
  background: var(--cds-layer-selected-02, var(--cds-layer-selected-01));
  color: var(--cds-text-primary);
}
.dd-option.selected.active {
  background: var(--cds-layer-selected-hover-02, var(--cds-layer-selected-hover-01));
}
.dd-option.disabled {
  color: var(--cds-text-disabled);
  cursor: not-allowed;
}
.dd-option-label {
  flex: 0 1 auto;
  min-width: 0;
}
.dd-option-label.serif {
  font-family: var(--garina-serif);
  font-weight: 600;
  font-size: 0.9375rem;
  color: var(--cds-text-primary);
}
.dd-hint {
  flex: 1 1 auto;
  min-width: 0;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.dd-check {
  flex: 0 0 auto;
  margin-left: auto;
  align-self: center;
  color: var(--cds-icon-primary);
}
.size-sm .dd-option {
  min-height: 2rem;
  padding-block: 0.4375rem 0.3125rem;
}
.dd-empty,
:slotted(.dd-note) {
  padding: 0.625rem 1rem;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
  line-height: 1.35;
}
:slotted(.dd-note) {
  border-top: 1px solid var(--cds-border-subtle-02, var(--cds-border-subtle-01));
}
:slotted(.dd-search) {
  flex: 0 0 auto;
  height: 2.5rem;
  padding: 0 1rem;
  border: 0;
  border-bottom: 1px solid var(--cds-border-subtle-02, var(--cds-border-subtle-01));
  background: transparent;
  color: var(--cds-text-primary);
  font: inherit;
  font-size: 0.875rem;
  outline: 2px solid transparent;
  outline-offset: -2px;
}
:slotted(.dd-search:focus) {
  outline-color: var(--cds-focus);
}
</style>
