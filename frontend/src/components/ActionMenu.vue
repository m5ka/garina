<script setup>
// A button opening a short list of actions, “⋯” unless the slot gives it other contents:
//   <ActionMenu label="Actions for sense 1" :items="[{ label: 'Move up', icon: 'ArrowUp', disabled: true, run }]" />
// ↓ ↑ Home End move, Enter runs, Esc closes. `checked` marks the current one of a choice.
import { inject, nextTick, ref } from 'vue'
import CdsIcon from './CdsIcon.vue'
import { useFloatingMenu } from '../lib/floating.js'

defineProps({
  items: { type: Array, required: true }, // [{ label, run, icon?, disabled?, danger?, checked? }]
  label: { type: String, required: true },
})

const button = ref(null)
const menu = ref(null)
const place = inject('floating-place', 'body')
const { open, style, show, hide } = useFloatingMenu(button, menu, { minWidth: 224 })

const enabled = () => [...(menu.value?.querySelectorAll('button:not(:disabled)') || [])]
async function openMenu() {
  show()
  await nextTick()
  enabled()[0]?.focus({ preventScroll: true })
}
function close() {
  hide()
  button.value?.focus({ preventScroll: true })
}
async function run(item) {
  close() // first, so an action can move the focus elsewhere
  await item.run()
}
function onKeydown(e) {
  if (e.key === 'Escape' || e.key === 'Tab') {
    e.preventDefault()
    e.stopPropagation()
    close()
    return
  }
  const list = enabled()
  const at = list.indexOf(document.activeElement)
  const to = { ArrowDown: (at + 1) % list.length, ArrowUp: (at - 1 + list.length) % list.length, Home: 0, End: list.length - 1 }[e.key]
  if (to === undefined) return
  e.preventDefault()
  list[to]?.focus()
}
</script>

<template>
  <span class="action">
    <button ref="button" type="button" class="action-trigger" :class="{ open, dots: !$slots.default }" aria-haspopup="menu" :aria-expanded="open" :aria-label="label" :title="label" @click="open ? close() : openMenu()">
      <slot><CdsIcon name="OverflowMenu" /></slot>
    </button>
    <Teleport v-if="open" :to="place">
      <div ref="menu" class="action-menu" role="menu" :aria-label="label" data-floating-layer :style="style" @keydown="onKeydown">
        <button
          v-for="item in items"
          :key="item.label"
          type="button"
          :role="item.checked === undefined ? 'menuitem' : 'menuitemradio'"
          :aria-checked="item.checked"
          :disabled="item.disabled"
          :class="{ danger: item.danger }"
          @click="run(item)"
        >
          <CdsIcon v-if="item.icon" :name="item.icon" />
          <span>{{ item.label }}</span>
          <CdsIcon v-if="item.checked" name="Checkmark" class="check" />
        </button>
      </div>
    </Teleport>
  </span>
</template>

<style scoped>
.action {
  display: inline-flex;
  align-items: center;
  min-width: 0;
}
.action-trigger {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  cursor: pointer;
  outline: 2px solid transparent;
  outline-offset: -2px;
}
.action-trigger:hover,
.action-trigger.open {
  background: var(--cds-layer-hover-01);
}
.action-trigger:focus-visible {
  outline-color: var(--cds-focus);
}
.dots {
  flex: 0 0 auto;
  justify-content: center;
  padding: 0;
  width: 2rem;
  height: 2rem;
  color: var(--cds-icon-primary);
}
.action-menu {
  position: fixed;
  z-index: 9000;
  overflow-y: auto;
  background: var(--cds-layer-02, var(--cds-layer-01));
  box-shadow: 0 2px 6px rgba(0, 0, 0, 0.3);
}
.action-menu button {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.5rem;
  padding: 0.5rem 1rem;
  border: 0;
  background: none;
  color: var(--cds-text-primary);
  font: inherit;
  font-size: 0.875rem;
  text-align: left;
  cursor: pointer;
}
.action-menu button:hover,
.action-menu button:focus {
  background: var(--cds-layer-hover-02, var(--cds-layer-hover-01));
}
.action-menu button:focus-visible {
  outline: 2px solid var(--cds-focus);
  outline-offset: -2px;
}
.action-menu button:disabled {
  color: var(--cds-text-disabled);
  background: none;
  cursor: not-allowed;
}
.action-menu .danger:not(:disabled) {
  color: var(--cds-text-error);
}
.action-menu svg {
  flex: 0 0 auto;
}
.check {
  margin-left: auto;
}
</style>
