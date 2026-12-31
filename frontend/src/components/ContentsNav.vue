<script setup>
// The contents of a long text, which follow the reader: the section being read is marked. Beside
// the text where there is room (see ReadingPage); else a bar below the site's header that names the
// section and opens the list.
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const props = defineProps({ toc: { type: Array, required: true } }) // [{ id, text, depth, number }] from renderArticle

const MANY = 20 // from here on, headings below the third depth show only around the section being read
const nav = ref(null)
const list = ref(null)
const more = ref(false) // the list goes on below what is visible of it
const active = ref('')
const wide = window.matchMedia('(min-width: 66rem)')
const open = ref(wide.matches)
const beside = ref(wide.matches)

const current = computed(() => props.toc.find((h) => h.id === active.value))
const branch = (number) => number.split('.').slice(0, 3).join('.')
const shown = computed(() => (!beside.value || props.toc.length < MANY ? props.toc
  : props.toc.filter((h) => h.depth <= 3 || (current.value && branch(h.number) === branch(current.value.number)))))

function follow() {
  const line = window.innerHeight * 0.25 // a section is being read once its heading is this high up
  let found = ''
  for (const { id } of props.toc) {
    const heading = document.getElementById(id)
    if (!heading) continue
    if (heading.getBoundingClientRect().top > line) break
    found = id
  }
  // the last sections may be too short to get that high
  const page = document.documentElement
  if (window.scrollY > 0 && window.scrollY + window.innerHeight >= page.scrollHeight - 2) found = props.toc.at(-1)?.id || ''
  active.value = found
}
let frame = 0
function onScroll() {
  frame ||= requestAnimationFrame(() => { frame = 0; follow() })
}
const scroller = () => (beside.value ? nav.value : list.value) // what scrolls, see the styles
function measure() {
  const box = scroller()
  more.value = !!box && box.scrollTop + box.clientHeight < box.scrollHeight - 2
}
// a long list scrolls along (only the list: never the page)
watch(active, async () => {
  await nextTick()
  const box = scroller()
  const link = box?.querySelector('[aria-current]')
  if (!link || box.scrollHeight <= box.clientHeight) return
  const at = link.getBoundingClientRect()
  const edge = box.getBoundingClientRect()
  if (at.top < edge.top + 32 || at.bottom > edge.bottom - 48) box.scrollTop += at.top - edge.top - edge.height / 2
})
watch(() => props.toc, () => nextTick(follow))

function onWidth() {
  open.value = beside.value = wide.matches
}
const size = new ResizeObserver(onScroll) // pictures loading move the headings
const listSize = new ResizeObserver(measure) // opened, closed, other headings shown, another window height
onMounted(() => {
  window.addEventListener('scroll', onScroll, { passive: true })
  wide.addEventListener('change', onWidth)
  size.observe(document.body)
  listSize.observe(nav.value)
  listSize.observe(list.value)
  follow()
})
onBeforeUnmount(() => {
  window.removeEventListener('scroll', onScroll)
  wide.removeEventListener('change', onWidth)
  size.disconnect()
  listSize.disconnect()
  cancelAnimationFrame(frame)
})
</script>

<template>
  <nav ref="nav" class="toc" :class="{ more }" aria-label="Contents" @scroll.passive="measure">
    <details :open="open" @toggle="open = $event.target.open">
      <summary>Contents<span v-if="!beside && !open && current" class="now"> · {{ current.text }}</span></summary>
      <ol ref="list" @scroll.passive="measure">
        <li v-for="h in shown" :key="h.id" :style="{ '--depth': h.depth - 1 }">
          <RouterLink :to="{ hash: `#${h.id}` }" :aria-current="h.id === active ? 'location' : null" @click="open = beside"><span v-if="h.number" class="number">{{ h.number }}</span>{{ ' ' + h.text }}</RouterLink>
        </li>
      </ol>
    </details>
  </nav>
</template>

<style scoped>
.toc {
  font-size: 0.875rem;
}
summary {
  padding: 0.5rem 0;
  font-weight: 600;
  cursor: pointer;
}
.now {
  font-weight: 400;
  color: var(--color-ink-soft);
}
ol {
  margin: 0;
  padding: 0;
  list-style: none;
}
a {
  display: block;
  padding: 0.25rem 0.5rem 0.25rem calc(0.75rem + var(--depth) * 1rem);
  border-left: 2px solid var(--color-line);
  line-height: 1.35;
  color: var(--color-ink-soft);
  text-decoration: none;
}
a:hover {
  color: var(--color-link);
  text-decoration: underline;
}
a[aria-current] {
  border-left-color: var(--color-accent);
  color: var(--color-accent);
  font-weight: 600;
}
.number {
  margin-right: 0.25rem;
  color: var(--color-ink-faint);
  font-weight: 400;
}
/* fades out at the bottom while there is more to scroll to; takes no room of its own */
.toc::after,
ol::after {
  position: sticky;
  bottom: 0;
  height: 3rem;
  margin-top: -3rem;
  background: linear-gradient(to bottom, transparent, var(--color-page));
  opacity: 0;
  transition: opacity 0.15s;
  pointer-events: none;
}
.more::after,
.more ol::after {
  opacity: 1;
}
@media (min-width: 66rem) {
  .toc::after {
    content: '';
    display: block;
  }
  .toc {
    position: sticky;
    top: calc(var(--spacing-header) + 1.5rem);
    align-self: start;
    max-height: calc(100dvh - var(--spacing-header) - 3rem);
    overflow-y: auto;
  }
}
@media (max-width: 65.99rem) {
  .toc {
    position: sticky;
    top: var(--spacing-header);
    z-index: 10;
    margin: -0.5rem -1.5rem 1rem;
    padding: 0 1.5rem;
    border-bottom: 1px solid var(--color-line);
    background: var(--color-page);
  }
  summary {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  ol::after {
    content: '';
    display: block;
  }
  ol {
    max-height: 60dvh;
    margin-bottom: 0.75rem;
    overflow-y: auto;
  }
  a {
    padding-block: 0.5rem;
  }
}
</style>
