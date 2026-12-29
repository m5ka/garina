<script setup>
// A row of lozenges, one per period, filled where the word or sense is attested and
// an outline where it is not; large, with the names and years of the periods.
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
      <i class="mark"></i><template v-if="showNames"><b>{{ c.name }}</b><small>{{ formatYear(c.start_year) }}</small></template>
    </span>
  </span>
</template>

<style scoped>
.timeline {
  --size: 0.5625rem;
  display: inline-flex;
  gap: 0.375rem;
  vertical-align: middle;
}
.mark {
  display: block;
  width: var(--size);
  height: var(--size);
  rotate: 45deg;
  border: 1.5px solid var(--color-line-strong);
  border-radius: 1px;
}
.on .mark {
  border-color: var(--period);
  background: var(--period);
}
.timeline--lg {
  --size: 0.6875rem;
  flex-wrap: wrap;
  gap: 0.375rem 1.5rem;

  .cell {
    display: grid;
    grid-template-columns: auto auto;
    column-gap: 0.5rem;
    align-items: center;
    line-height: 1.25;
    color: var(--color-ink-faint);
  }
  b {
    font-weight: 400;
  }
  .on b {
    color: var(--period);
    font-weight: 700;
  }
  small {
    grid-column: 2;
    font-size: 0.8125rem;
  }
  /* not attested: as faint as the outline */
  .cell:not(.on) {
    color: var(--color-line-strong);
    b { font-style: italic; }
  }
}
</style>
