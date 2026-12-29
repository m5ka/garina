<script setup>
// What the word list is sorted by, always in sight: a choice, and a button that turns the order round.
import { computed } from 'vue'
import AppDropdown from './AppDropdown.vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  sorts: { type: Array, required: true }, // sortOptions()
  sort: { type: String, default: '' }, // the one in effect, with - if turned round; '' = relevance
  searching: Boolean, // only then is anything more or less relevant
})
const emit = defineEmits(['update'])

const field = computed(() => props.sort.replace(/^-/, ''))
const descending = computed(() => props.sort.startsWith('-'))
const current = computed(() => props.sorts.find((o) => o.field === field.value))
const order = computed(() => current.value?.[descending.value ? 'desc' : 'asc'])
const choices = computed(() => [
  ...(props.searching ? [{ value: '', label: 'Relevance', hint: 'best match first' }] : []),
  ...props.sorts.map((o) => ({ value: o.field, label: o.label, hint: o.group === o.label ? '' : o.group.toLowerCase() })),
])
</script>

<template>
  <div class="sort" role="group" aria-label="Sorting">
    <span class="by" aria-hidden="true">Sorted by</span>
    <AppDropdown class="what" size="sm" aria-label="Sorted by" :menu-width="272" :model-value="field" :options="choices" @change="(v) => emit('update', v)" />
    <button v-if="current" type="button" class="order" :title="`${order}. Turn round`" :aria-label="`${order}: turn the order round`" @click="emit('update', descending ? field : `-${field}`)">
      <AppIcon :name="descending ? 'ArrowUp' : 'ArrowDown'" :size="14" /><span>{{ order }}</span>
    </button>
  </div>
</template>

<style scoped>
.sort {
  display: flex;
  align-items: center;
  gap: 0.125rem;
  min-width: 0;
  margin-right: -0.5rem; /* the text, not the shape around it, ends where the list does */
  font-size: 0.9375rem;
}
.by { white-space: nowrap; }
.what {
  flex: none;
  --dd-border: transparent;
  --dd-bg: transparent;
}
.what :deep(.dd-field) {
  gap: 0.25rem;
  padding: 0 0.5rem;
  font-size: 0.9375rem;
  font-weight: 700;
}
.order {
  display: flex;
  align-items: center;
  gap: 0.25rem;
  min-width: 0;
  min-height: 2rem;
  padding: 0 0.5rem;
  border-radius: var(--radius-control);
  color: inherit;
  cursor: pointer;
  &:hover { background: var(--color-fill); }
  &:focus-visible { outline-offset: -2px; }
  svg { flex: none; }
  span {
    max-width: 13rem;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}
@media (max-width: 640px) {
  .by { display: none; }
}
</style>
