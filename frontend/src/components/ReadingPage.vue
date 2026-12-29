<script setup>
// The frame of a page with a long text: its contents beside it, if it has several headings.
import { computed } from 'vue'
import ContentsNav from './ContentsNav.vue'

const props = defineProps({ toc: { type: Array, default: () => [] } })
const hasContents = computed(() => props.toc.length > 1)
</script>

<template>
  <div class="reading-page" :class="{ 'with-contents': hasContents }">
    <ContentsNav v-if="hasContents" :toc="toc" />
    <article class="reading-text"><slot /></article>
  </div>
</template>

<style>
.reading-page {
  max-width: 50rem;
  margin: 0 auto;
  padding: 1.5rem 1.5rem 4rem;

  .bar {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: 0.5rem;
  }
  .crumb {
    font-size: 0.875rem;
    color: var(--color-ink-soft);
  }
  .title {
    margin: 0.5rem 0 1.25rem;
    font-size: 2.25rem;
    font-weight: 700;
    line-height: 1.2;
    overflow-wrap: anywhere;
  }
  /* a title with a button beside it: the row has its margins, so that the button is level with the words */
  .bar:has(> .title) {
    margin: 0.5rem 0 1.25rem;
  }
  .bar > .title {
    margin: 0;
  }
  .gone {
    margin: 1rem 0;
    color: var(--color-ink-soft);
  }
  .summary {
    margin: -0.5rem 0 1.75rem;
    font-size: 1.1875rem;
    line-height: 1.5;
    color: var(--color-ink-soft);
  }
  .meta {
    clear: both;
    display: flex;
    gap: 1rem;
    margin-top: 2rem;
    font-size: 0.75rem;
    color: var(--color-ink-faint);
  }
}
.reading-text {
  min-width: 0;
}
@media (min-width: 66rem) {
  .reading-page.with-contents {
    display: grid;
    grid-template-columns: 14rem minmax(0, 1fr);
    gap: 3rem;
    max-width: 67rem;
  }
}
@media (max-width: 65.99rem) {
  .reading-page.with-contents {
    --contents-bar: 2.5rem; /* headings scroll to below it */
  }
}
</style>
