<script setup>
// A button opening a short list of actions, “⋯” unless the slot gives it other contents:
//   <ActionMenu label="Actions for sense 1" :items="[{ label: 'Move up', icon: 'ArrowUp', disabled: true, run }]" />
// An item with `to` instead of `run` is a link to a page. ↓ ↑ Home End move, Enter runs, Esc closes.
// `checked` marks the current one of a choice.
import { inject, nextTick, ref } from 'vue'
import { RouterLink } from 'vue-router'
import AppIcon from './AppIcon.vue'
import { useFloatingMenu } from '../lib/floating.js'

defineProps({
  items: { type: Array, required: true }, // [{ label, run | to, icon?, disabled?, danger?, checked? }]
  label: { type: String, required: true },
})

const button = ref(null)
const menu = ref(null)
const place = inject('floating-place', 'body')
const { open, style, show, hide } = useFloatingMenu(button, menu, { minWidth: 224 })

const enabled = () => [...(menu.value?.querySelectorAll('a, button:not(:disabled)') || [])]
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
  await item.run?.() // (a link leads there by itself)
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
      <slot><AppIcon name="OverflowMenu" /></slot>
    </button>
    <Teleport v-if="open" :to="place">
      <div ref="menu" class="action-menu" role="menu" :aria-label="label" data-floating-layer :style="style" @keydown="onKeydown">
        <component
          :is="item.to ? RouterLink : 'button'"
          v-for="item in items"
          :key="item.label"
          :to="item.to"
          :type="item.to ? undefined : 'button'"
          :aria-current="item.current ? 'page' : undefined"
          :role="item.checked === undefined ? 'menuitem' : 'menuitemradio'"
          :aria-checked="item.checked"
          :disabled="item.disabled"
          :class="{ danger: item.danger }"
          @click="run(item)"
        >
          <AppIcon v-if="item.icon" :name="item.icon" />
          <span>{{ item.label }}</span>
          <AppIcon v-if="item.checked" name="Checkmark" class="check" />
        </component>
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
  background: none;
  color: inherit;
  cursor: pointer;
  outline: 2px solid transparent;
  outline-offset: -2px;
}
.action-trigger:hover,
.action-trigger.open {
  background: var(--color-hover);
}
.action-trigger:focus-visible {
  outline-color: var(--color-focus);
}
.dots {
  flex: 0 0 auto;
  justify-content: center;
  width: 2rem;
  height: 2rem;
  border-radius: 50%;
  color: var(--color-ink);
}
.action-menu {
  position: fixed;
  z-index: 9000;
  overflow-y: auto;
  margin-block: 0.25rem;
  padding: 0.375rem;
  border-radius: 1.25rem;
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
}
.action-menu :is(a, button) {
  display: flex;
  align-items: center;
  gap: 0.625rem;
  width: 100%;
  min-height: 2.25rem;
  padding: 0.375rem 0.875rem;
  border-radius: 1rem;
  background: none;
  color: var(--color-ink);
  font: inherit;
  font-size: 0.875rem;
  text-align: left;
  text-decoration: none;
  cursor: pointer;
}
.action-menu [aria-current] {
  color: var(--color-accent);
  font-weight: 700;
}
.action-menu :is(a, button):hover,
.action-menu :is(a, button):focus {
  background: var(--color-hover);
}
.action-menu :is(a, button):focus-visible {
  outline-offset: -2px;
}
.action-menu button:disabled {
  color: var(--color-ink-ghost);
  background: none;
  cursor: not-allowed;
}
.action-menu .danger:not(:disabled) {
  color: var(--color-danger);
}
.action-menu svg {
  flex: 0 0 auto;
}
.check {
  margin-left: auto;
}
</style>
