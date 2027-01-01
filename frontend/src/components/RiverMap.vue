<script setup>
// Europe around the Oder, with east at the top, at the head of the homepage: water runs down them
// when the page opens, and goes on running in the Oder. Names lead to their entries. The group of
// peoples chosen is explained in the line below. The slot lies on the open sea.
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { oderian } from '../lib/settings.js'
import { FAMILIES, HEIGHT, PEOPLES, WATERS, WIDTH, landPath, oderMouth, oderSource, part, rivers } from '../lib/riverMap.js'

const narrowQuery = matchMedia('(max-width: 70rem)')
const narrow = ref(narrowQuery.matches)
const onWidth = (e) => { narrow.value = e.matches }
narrowQuery.addEventListener('change', onWidth)
onBeforeUnmount(() => narrowQuery.removeEventListener('change', onWidth))

// The map fills its box, and what does not fit can be dragged into view.
const START = [WIDTH / 2, HEIGHT / 2]
const START_NARROW = [69, HEIGHT / 2] // the Oder and its neighbours
const view = ref(null)
const map = ref(null)
const box = ref({ width: 1, height: 1 }) // in pixels
const centre = ref(null) // of what is shown, once dragged
const scale = computed(() => Math.max(box.value.width / WIDTH, box.value.height / HEIGHT)) // pixels to one unit of the map
const shown = computed(() => part(centre.value ?? (narrow.value ? START_NARROW : START), box.value.width / scale.value, box.value.height / scale.value))
const middle = () => [shown.value.x + shown.value.width / 2, shown.value.y + shown.value.height / 2]
const measure = () => { box.value = { width: map.value.clientWidth || 1, height: map.value.clientHeight || 1 } }
const resized = new ResizeObserver(measure)
onMounted(() => { measure(); resized.observe(map.value) })
onBeforeUnmount(() => resized.disconnect())

let press = null // where the pointer went down, and what was in the middle then
const dragging = ref(false)
function onDown(e) {
  if (e.button || !e.isPrimary) return
  press = { id: e.pointerId, x: e.clientX, y: e.clientY, middle: middle() }
}
function onMove(e) {
  if (e.pointerId !== press?.id) return
  const [dx, dy] = [e.clientX - press.x, e.clientY - press.y]
  if (!dragging.value) {
    if (Math.hypot(dx, dy) < 5) return // still a click
    if (e.pointerType === 'touch' && Math.abs(dy) > Math.abs(dx)) { press = null; return } // scrolling the page
    dragging.value = true
    hide()
    map.value.setPointerCapture(e.pointerId)
  }
  centre.value = [press.middle[0] - dx / scale.value, press.middle[1] - dy / scale.value]
  centre.value = middle() // no further than the bounds, so that it comes back at once
}
function onUp(e) {
  if (e.pointerId !== press?.id) return
  press = null
  setTimeout(() => { dragging.value = false }) // after the click that ends the drag
}
// letting go over a name does not follow it
const onClick = (e) => { if (dragging.value) { e.preventDefault(); e.stopPropagation() } }

const family = ref('') // the group of peoples chosen
const pointed = ref(null) // the name pointed at
const surveyed = ref(false) // the real courses of the rivers, over the plainer ones
const names = [...WATERS, ...PEOPLES]
const chosen = computed(() => FAMILIES.find((f) => f.id === family.value))
// what a people is called in English, in a small label by its name (the waters have theirs on the map)
const hint = ref(null)
function show(p, link) {
  pointed.value = p
  if (!p.families) return
  const name = link.querySelector('text').getBoundingClientRect()
  const edge = map.value.getBoundingClientRect()
  const from = view.value.getBoundingClientRect()
  const below = name.top - 40 < edge.top // no room over it
  const x = Math.min(Math.max(name.left + name.width / 2, edge.left + 88), edge.right - 88)
  hint.value = { text: p.name, below, style: { left: `${x - from.left}px`, top: `${(below ? name.bottom + 4 : name.top - 4) - from.top}px` } }
}
const hide = () => { pointed.value = hint.value = null }
/** Reached with the keyboard: a name out of sight, or behind what lies on the map, is brought into view. */
async function onFocus(p, link) {
  if (link.matches(':focus-visible')) {
    const { left, top, width, height } = link.querySelector('text').getBoundingClientRect()
    const seen = [0, 1].every((end) => link.contains(document.elementFromPoint(left + 2 + end * (width - 4), top + height / 2)))
    if (!seen) {
      centre.value = [p.x - (narrow.value ? 0 : shown.value.width / 6), p.y]
      centre.value = middle()
      await nextTick()
      map.value.scrollIntoView({ block: 'nearest', behavior: 'instant' }) // the browser has scrolled to where the name was
    }
  }
  show(p, link)
}
const point = (p) => ({
  onPointerenter: (e) => { if (!dragging.value) show(p, e.currentTarget) },
  onPointerleave: hide,
  onFocus: (e) => onFocus(p, e.currentTarget),
  onBlur: hide,
})
</script>

<template>
  <figure class="river-map" :class="{ narrow }">
    <div ref="view" class="view">
      <svg
        ref="map"
        :class="{ dragging }"
        :viewBox="`${shown.x} ${shown.y} ${shown.width} ${shown.height}`"
        preserveAspectRatio="xMidYMid slice"
        role="group"
        aria-label="Map of the rivers and peoples around the Oder, with east at the top"
        @pointerdown="onDown"
        @pointermove="onMove"
        @pointerup="onUp"
        @pointercancel="onUp"
        @click.capture="onClick"
        @dragstart.prevent
      >
        <defs>
          <linearGradient id="oder-water" :class="{ pointed: pointed?.river === 'oder' }" gradientUnits="userSpaceOnUse" :x1="oderMouth[0] + 1.5" :x2="oderMouth[0] + 15" :y1="oderMouth[1]" :y2="oderMouth[1]">
            <stop offset="0" class="at-sea" /><stop offset="0.45" class="between" /><stop offset="1" class="inland" />
          </linearGradient>
          <!-- a soft light on it, which goes down with the water (the Oder runs west all the way) -->
          <linearGradient id="oder-light" gradientUnits="userSpaceOnUse" x1="-9" x2="9" y1="0" y2="0">
            <stop offset="0" stop-opacity="0" /><stop offset="0.25" stop-opacity="0.3" /><stop offset="0.5" /><stop offset="0.75" stop-opacity="0.3" /><stop offset="1" stop-opacity="0" />
            <animateTransform attributeName="gradientTransform" type="translate" :from="oderSource[0]" :to="oderMouth[0] + 8" begin="2.6s" dur="14s" repeatCount="indefinite" />
          </linearGradient>
        </defs>
        <path class="land" :d="landPath" />
        <!-- (pathLength: as if each were 100 long) -->
        <path v-for="r in rivers" :key="r.id" class="water" :class="[r.id, { pointed: pointed?.river === r.id }]" :d="r.d" pathLength="100" />
        <!-- it comes and goes gently at both ends -->
        <path class="current" :d="rivers[0].d" opacity="0">
          <animate attributeName="opacity" values="0; 0.4; 0.4; 0" keyTimes="0; 0.25; 0.65; 1" begin="2.6s" dur="14s" repeatCount="indefinite" />
        </path>
        <g v-if="surveyed" class="surveyed"><path v-for="r in rivers" :key="r.id" :d="r.surveyed" /></g>
        <g class="names">
          <RouterLink
            v-for="p in names"
            :key="p.name"
            :to="{ name: 'entry', params: { id: p.id } }"
            :class="[p.families ? `people size-${p.size}` : 'waterway', p.river, { faded: family && p.families && !p.families.includes(family), chosen: family && p.families?.includes(family) }]"
            :aria-label="`${oderian(p.word)}: ${p.name}`"
            v-bind="point(p)"
          >
            <text :x="p.x" :y="p.y">{{ oderian(p.word) }}<tspan v-if="!p.families" class="english" :x="p.x" :dy="(p.river === 'oder' ? 2.1 : 1.55) * (narrow ? 1.2 : 1)">{{ p.name.replace('the ', '') }}</tspan></text>
          </RouterLink>
        </g>
      </svg>
      <span v-if="hint" class="english-name" :class="{ below: hint.below }" :style="hint.style" aria-hidden="true">{{ hint.text }}</span>
      <slot />
    </div>
    <figcaption>
      <p class="said" aria-live="polite">
        <template v-if="chosen">{{ chosen.text }}</template>
        <template v-else>Traders with three kinds of speech met on the Oder, and Oderian grew out of what they had in common. East is at the top; drag the map to see more of Europe.</template>
      </p>
      <div class="choices" role="group" aria-label="Show on the map">
        <button v-for="f in FAMILIES" :key="f.id" type="button" class="chip" :aria-pressed="family === f.id" @click="family = family === f.id ? '' : f.id">{{ f.label }}</button>
        <button type="button" class="chip" :aria-pressed="surveyed" title="Draw the rivers as they really run" @click="surveyed = !surveyed">Real courses</button>
      </div>
    </figcaption>
  </figure>
</template>

<style scoped>
.river-map {
  --water: light-dark(#d9e3f4, #293564);
  --land: light-dark(#f1eedf, #1e2236);
  --shore: light-dark(#fbfaf3, #35416f);
  --oder: light-dark(#1f3f9f, #8fa6ff);
  --oder-light: light-dark(#6f8de0, #d3dcff);
  margin: 0;
}
.view {
  position: relative;
  background: var(--water);
}
svg {
  display: block;
  width: 100%;
  height: clamp(26rem, 43.55vw, 74dvh);
  cursor: grab;
  scroll-margin-top: 5rem; /* under the page's header */
  touch-action: pan-y; /* up and down, a finger scrolls the page */
  -webkit-user-select: none;
  user-select: none;
  &.dragging,
  &.dragging a { cursor: grabbing; }
}
.land {
  fill: var(--land);
  stroke: var(--shore);
  stroke-width: 0.5;
}
.water,
.current,
.surveyed {
  fill: none;
  stroke-linecap: round;
  stroke-linejoin: round;
}
/* the water comes when the page opens, from the source to the sea */
.water {
  stroke: var(--water);
  stroke-width: 1;
  stroke-dasharray: 100 200;
  animation: run 1.8s var(--ease-out) both;
  transition: stroke 0.15s;

  &.pointed:not(.oder) { stroke: light-dark(#a9bdea, #45569a); }
  &.oder {
    stroke: url('#oder-water');
    stroke-width: 1.25;
    animation-duration: 2.4s;
    animation-delay: 0.4s;
  }
}
@keyframes run {
  from { stroke-dashoffset: 101; }
  to { stroke-dashoffset: 0; }
}
.current {
  stroke: url('#oder-light');
  stroke-width: 1.25;
}
#oder-water {
  stop { transition: stop-color 0.15s; }
  .at-sea { stop-color: var(--water); }
  .between { stop-color: color-mix(in oklab, var(--oder) 45%, var(--water)); }
  .inland { stop-color: var(--oder); }
  &.pointed { --oder: light-dark(#4a78f0, #ced8ff); }
}
#oder-light stop { stop-color: var(--oder-light); }
.surveyed {
  stroke: var(--color-rubric);
  stroke-width: 0.18;
}

.names {
  font-family: var(--font-word);
  font-size: 1.45px;
  font-weight: 500;

  a {
    fill: var(--color-ink-soft);
    outline: 0;
    text-decoration: none;
    transition: opacity 0.15s;
  }
  text {
    text-anchor: middle;
    dominant-baseline: central;
    /* easier to hit than the letters alone */
    pointer-events: bounding-box;
  }
  .size-3 { font-size: 1.7px; }
  .size-1 { font-size: 1.25px; }
  .waterway {
    fill: light-dark(#3f5da8, #b4c3f5);
    font-size: 1.8px;
  }
  .oder {
    fill: var(--oder);
    font-size: 2.7px;
  }
  .english {
    font-family: var(--font-text);
    font-size: 1.2px;
    font-style: italic;
    font-weight: 400;
  }
  .faded { opacity: 0.3; }
  .chosen,
  a:hover { fill: var(--color-rubric); }
  a:focus-visible text { outline: 0.2px solid var(--color-focus); outline-offset: 0.2px; }
}
.narrow .names {
  font-size: 1.95px;
  .size-3 { font-size: 2.2px; }
  .size-1 { font-size: 1.7px; }
  .waterway { font-size: 2.2px; }
  .oder { font-size: 3px; }
  .english { font-size: 1.6px; }
}

.english-name {
  position: absolute;
  z-index: 1;
  padding: 0.125rem 0.625rem;
  border-radius: var(--radius-chip);
  background: var(--color-ink);
  color: var(--color-surface);
  font-size: 0.9375rem;
  font-style: italic;
  white-space: nowrap;
  pointer-events: none;
  user-select: none;
  translate: -50% -100%;
  &.below { translate: -50% 0; }
}

figcaption {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem 2rem;
  max-width: 76rem;
  min-height: 4rem;
  margin-inline: auto;
  padding: 0.75rem 1.25rem;
}
.said {
  color: var(--color-ink-soft);
  text-wrap: pretty;
}
.choices {
  display: flex;
  flex: none;
  flex-wrap: wrap;
  gap: 0.375rem;
}
.chip {
  min-height: 2rem;
  padding-inline: 0.875rem;
  font-size: 0.875rem;
  &[aria-pressed='true'] {
    background: var(--color-accent);
    color: var(--color-on-accent);
  }
}
@media (max-width: 70rem) {
  /* what lies on the sea comes first, then the map */
  .view {
    display: flex;
    flex-direction: column-reverse;
  }
  svg { height: min(115vw, 36rem); }
  figcaption {
    flex-direction: column;
    align-items: flex-start;
  }
  .said { min-height: 2.9em; }
}
@media (prefers-reduced-motion: reduce) {
  .water { animation: none; }
  .current { display: none; }
}
</style>
