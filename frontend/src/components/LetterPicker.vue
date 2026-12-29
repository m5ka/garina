<script setup>
// The big letter at the head of its words, and a button: it opens the letters there are words
// under, to see only those of one. Typing a letter chooses it, arrows move, Esc closes.
import { nextTick, onMounted, ref } from 'vue'
import AppIcon from './AppIcon.vue'
import { useFloatingMenu } from '../lib/floating.js'

const props = defineProps({
  letter: { type: String, required: true },
  chosen: { type: String, default: '' }, // the letter the list is filtered by
  load: { type: Function, required: true }, // → [{ letter, count }], or null if it failed
  noun: { type: Function, required: true }, // count → “12 words”
})
const emit = defineEmits(['pick']) // a letter, or '' for all

const COLUMNS = 5
const NARROWEST = 0.42 // em: room for i and l, whose shape would reach past the edge of a phone
const button = ref(null)
const menu = ref(null)
const letters = ref([])
const { open, style, show, hide } = useFloatingMenu(button, menu, { minWidth: 256 })

// Where the middle of the letter as drawn is, in em from the corner of its line: a is low, k tall
// and g hangs down, and the button's shape is centred on each.
const middle = ref(null)
onMounted(async () => {
  const { fontFamily, fontWeight, fontSize } = getComputedStyle(button.value)
  const size = parseFloat(fontSize)
  const font = `${fontWeight} 100px ${fontFamily}`
  await document.fonts.load(font, props.letter).catch(() => {})
  const pen = document.createElement('canvas').getContext('2d')
  pen.font = font
  const m = pen.measureText(props.letter)
  // browsers round a font's height above and below the baseline to whole pixels
  const round = (v) => Math.round(v * size / 100) * 100 / size
  const baseline = (100 + round(m.fontBoundingBoxAscent) - round(m.fontBoundingBoxDescent)) / 2 // (line-height: 1)
  const indent = Math.max(0, NARROWEST * 100 - m.width) / 2
  middle.value = {
    '--x': `${(indent + (m.actualBoundingBoxRight - m.actualBoundingBoxLeft) / 2) / 100}em`,
    '--y': `${(baseline - (m.actualBoundingBoxAscent - m.actualBoundingBoxDescent) / 2) / 100}em`,
  }
})

let asked = 0
async function openMenu() {
  const mine = ++asked
  const found = await props.load()
  if (!found || mine !== asked || !button.value) return
  letters.value = found
  show()
  await nextTick()
  const at = found.findIndex((l) => l.letter === props.letter)
  buttons()[Math.max(at, 0)]?.focus({ preventScroll: true })
}
const buttons = () => [...(menu.value?.querySelectorAll('button') || [])]
function close() {
  hide()
  button.value?.focus({ preventScroll: true })
}
function pick(letter) {
  close()
  if (letter !== props.chosen) emit('pick', letter)
}
function onKeydown(e) {
  if (e.altKey || e.ctrlKey || e.metaKey) return
  e.stopPropagation() // the word list listens on the window
  if (e.key === 'Escape' || e.key === 'Tab') {
    e.preventDefault()
    return close()
  }
  const typed = letters.value.find((l) => l.letter === e.key.toLowerCase())
  if (typed) {
    e.preventDefault()
    return pick(typed.letter)
  }
  const all = buttons()
  const last = all.length - 1
  const at = all.indexOf(document.activeElement)
  const to = {
    ArrowRight: at + 1, ArrowLeft: at - 1, ArrowDown: at + COLUMNS, ArrowUp: at - COLUMNS, Home: 0, End: last,
  }[e.key]
  if (to === undefined) return
  e.preventDefault()
  // down from above a gap in the last row: to the last there is
  all[e.key === 'ArrowDown' ? Math.min(to, last) : to]?.focus()
}
</script>

<template>
  <button
    ref="button" type="button" class="letter-button word-type"
    :class="{ open }" :style="{ ...middle, minWidth: `${NARROWEST}em` }" title="Choose a letter"
    aria-haspopup="dialog" :aria-expanded="open" :aria-label="`${letter}: choose a letter`" @click="open ? close() : openMenu()"
  >{{ letter }}</button>
  <Teleport v-if="open" to="body">
    <div ref="menu" class="letter-picker" role="dialog" aria-label="Choose a letter" data-floating-layer :style="style" @keydown="onKeydown">
      <div class="grid" :style="{ '--columns': COLUMNS }">
        <button
          v-for="l in letters" :key="l.letter" type="button" class="word-type" :aria-pressed="l.letter === chosen"
          :aria-label="`${l.letter}, ${noun(l.count)}`" :title="noun(l.count)" @click="pick(l.letter)"
        >{{ l.letter }}</button>
      </div>
      <button v-if="chosen" type="button" class="all" @click="pick('')"><AppIcon name="Close" :size="14" />All letters</button>
    </div>
  </Teleport>
</template>

<style scoped>
.letter-button {
  position: relative;
  z-index: 0;
  color: inherit;
  font-size: inherit;
  line-height: 1;
  text-align: center;
  cursor: pointer;
  outline: 0;

  &::before {
    content: '';
    position: absolute;
    z-index: -1;
    left: var(--x, 50%);
    top: var(--y, 50%);
    width: 1.125em;
    height: 1.125em;
    translate: -50% -50%;
    border-radius: 0.375em;
  }
  &:hover::before,
  &.open::before { background: var(--color-fill); }
  &:focus-visible::before { outline: 2px solid var(--color-focus); }
}
.letter-picker {
  position: fixed;
  z-index: 9000;
  overflow-y: auto;
  margin: 0.625rem 0 0.625rem -0.5rem;
  padding: 0.5rem;
  border-radius: 1.5rem;
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
  transition: opacity 0.12s;
  @starting-style { opacity: 0; }

  button {
    border-radius: 1rem;
    cursor: pointer;
    &:hover { background: var(--color-fill); }
    &:focus-visible { outline-offset: -2px; }
  }
}
.grid {
  display: grid;
  grid-template-columns: repeat(var(--columns), 1fr);

  button {
    height: 2.75rem;
    padding-bottom: 0.25rem;
    color: var(--color-rubric);
    font-size: 1.75rem;
    line-height: 1;
    &[aria-pressed='true'] { background: var(--color-fill-strong); }
  }
}
.all {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 0.375rem;
  width: 100%;
  min-height: 2.25rem;
  margin-top: 0.25rem;
  font-size: 0.9375rem;
}
</style>
