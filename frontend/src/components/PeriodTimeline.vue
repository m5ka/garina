<script setup>
// A row of cells, one per period, filled where the word or sense is attested,
// like a spreadsheet row with conditional formatting.
import { computed } from 'vue'
import { store } from '../lib/store.js'
import { formatYear } from '../lib/format.js'

const props = defineProps({
  first: String,
  last: String, // null = still attested
  size: { type: String, default: 'sm' }, // sm | lg
  showNames: Boolean,
})

const cells = computed(() => {
  const periods = store.meta?.periods ?? []
  const firstOrder = periods.find((p) => p.slug === props.first)?.order ?? 99
  const lastOrder = props.last ? periods.find((p) => p.slug === props.last)?.order ?? 99 : 99
  return periods.map((p) => ({ ...p, on: p.order >= firstOrder && p.order <= lastOrder }))
})
const summary = computed(() => {
  const on = cells.value.filter((c) => c.on)
  if (!on.length) return 'no attestation'
  const a = on[0]
  const b = on[on.length - 1]
  return a === b ? `${a.name} only` : `${a.name} to ${b.end_year == null ? 'today' : b.name}`
})
</script>

<template>
  <span class="timeline" :class="`timeline--${size}`" role="img" :aria-label="`Attested: ${summary}`" :title="summary">
    <span
      v-for="c in cells"
      :key="c.slug"
      class="cell"
      :class="[`period-${c.slug}`, { on: c.on }]"
      :title="`${c.emoji} ${c.name} (${formatYear(c.start_year)} – ${formatYear(c.end_year)})`"
    >
      <template v-if="showNames">{{ c.emoji }} {{ c.name }}</template>
    </span>
  </span>
</template>

<style scoped lang="scss">
.timeline {
  display: inline-flex;
  gap: 2px;
  vertical-align: middle;
}
.cell {
  background: var(--cds-layer-accent-01, #e0e0e0);
  border-radius: 1px;
}
.cell.on {
  background: var(--period);
}
.timeline--sm .cell {
  width: 0.875rem;
  height: 0.5rem;
}
.timeline--lg {
  display: flex;
  width: 100%;
}
.timeline--lg .cell {
  flex: 1;
  min-height: 0.375rem;
  font-size: 0.75rem;
  line-height: 1.5rem;
  padding: 0 0.5rem;
  color: var(--cds-text-secondary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.timeline--lg .cell.on {
  color: #fff;
}
</style>
