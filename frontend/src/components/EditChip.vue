<script setup>
// Something linked to an entry in the editor, with an × to remove it. With `items`, its text
// opens a menu of what else can be done with it.
import ActionMenu from './ActionMenu.vue'
import AppIcon from './AppIcon.vue'

defineProps({
  name: { type: String, required: true }, // for the buttons' labels
  removable: { type: Boolean, default: true },
  items: { type: Array, default: null }, // see ActionMenu
})
const emit = defineEmits(['remove'])
</script>

<template>
  <span class="edit-chip">
    <ActionMenu v-if="items" :items="items" :label="`Change ${name}`" class="chip-menu"><span class="cut"><slot /></span><AppIcon name="ChevronDown" class="chevron" /></ActionMenu>
    <span v-else class="chip-text" :class="{ alone: !removable }"><span class="cut"><slot /></span></span>
    <button v-if="removable" type="button" class="chip-remove" :title="`Remove ${name}`" :aria-label="`Remove ${name}`" @click="emit('remove')"><AppIcon name="Close" /></button>
  </span>
</template>

<style scoped>
.edit-chip {
  display: inline-flex;
  max-width: 100%;
  min-height: 1.75rem;
  border-radius: 0.875rem;
  overflow: hidden;
  background: var(--color-fill);
  color: var(--color-ink);
  font-size: 0.8125rem;
}
.chip-text {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
  padding: 0 0.25rem 0 0.75rem;
}
.chip-text.alone {
  padding-right: 0.75rem;
}
.chip-menu {
  align-items: stretch;
}
.chip-menu :deep(.action-trigger) {
  padding: 0 0.25rem 0 0.75rem;
}
.cut {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cut :deep(b) {
  font-weight: 600;
}
.cut :deep(strong) {
  font-family: var(--font-word);
  font-weight: 600;
}
.chevron {
  flex: 0 0 auto;
  width: 0.75rem;
  height: 0.75rem;
}
.chip-remove {
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  width: 1.75rem;
  background: none;
  color: inherit;
  cursor: pointer;
}
.chip-remove:hover {
  background: var(--color-fill-strong);
}
/* within the chip, and as round as its ends */
.chip-remove,
.chip-menu :deep(.action-trigger) {
  border-radius: 0.875rem;
}
.chip-remove:focus-visible,
.chip-menu :deep(.action-trigger:focus-visible) {
  outline-offset: -3px;
}
</style>
