<script setup>
// A field for one emoji: a button that shows it and opens all there are, by kind and with a search.
// Those the dictionary already has for such a meaning come first: they know its words (river,
// oath, spear) better than any list of emoji. One typed or pasted into the search can be chosen as well.
//   <EmojiPicker v-model="g.emoji" label="Emoji" :meaning="g.text" />
import { computed, nextTick, reactive, ref, watch } from 'vue'
import AppIcon from './AppIcon.vue'
import { api } from '../lib/api.js'
import { emojiIn, loadEmoji, plain, searchEmoji, suggestEmoji, tellingWords, toned, toneOf, TONES } from '../lib/emoji.js'

const value = defineModel({ type: String, default: '' })
const props = defineProps({
  label: { type: String, default: 'Emoji' },
  meaning: { type: String, default: '' }, // what the emoji is for: some that fit are shown first
})

const COLUMNS = 8
const KINDS = ['😀', '👋', '🐻', '🍎', '🚗', '⚽', '💡', '🔣', '🏳️'] // in the order of the groups
const TONE_NAMES = ['No skin tone', 'Light', 'Medium-light', 'Medium', 'Medium-dark', 'Dark']

const button = ref(null)
const dialog = ref(null)
const list = ref(null)
const search = ref(null)
const open = ref(false)
const failed = ref('')
const groups = ref([])
const suggested = ref([])
const query = ref('')
const tone = ref('')
const place = reactive({})
const at = ref(0) // the emoji Tab leads to

const names = computed(() => new Map(groups.value.flatMap((g) => g.emojis).map((e) => [plain(e.emoji), e.name])))
/** Those the dictionary has for meanings with these words, as they are there. */
async function used(q, typing) {
  if (!q) return []
  try {
    return (await api.get('/emoji-uses', { q, typing })).map((emoji) => ({ emoji, name: names.value.get(plain(emoji)) || 'emoji' }))
  } catch {
    return [] // there are all the others
  }
}
const results = ref(null) // of the search, or null without one
let searching = Promise.resolve()
async function find() {
  const q = query.value.trim()
  const typed = emojiIn(q)
  let found = null
  if (typed) found = [{ name: 'Typed', emojis: [{ emoji: typed, name: 'the one typed' }] }]
  else if (q) found = [{ name: 'In the dictionary', emojis: await used(q, true) }, { name: 'All', emojis: searchEmoji(groups.value, q) }]
  if (q === query.value.trim()) results.value = found?.filter((s) => s.emojis.length) ?? null
}
watch([query, groups], () => { searching = find() })
const sections = computed(() => {
  if (results.value) return results.value
  return suggested.value.length ? [{ name: 'Suggested', emojis: suggested.value }, ...groups.value] : groups.value
})
// each section with the place of its first emoji among all
const numbered = computed(() => {
  let from = 0
  return sections.value.map((s) => {
    const out = { ...s, from }
    from += s.emojis.length
    return out
  })
})
const shown = (e) => (e.tones ? toned(e.emoji, tone.value) : e.emoji)

async function show() {
  query.value = ''
  results.value = null
  suggested.value = []
  at.value = 0
  failed.value = ''
  tone.value = toneOf(value.value) || tone.value
  open.value = true
  await nextTick()
  // under the button, or where there is room (on a phone, the styles place it)
  const r = button.value.getBoundingClientRect()
  dialog.value.showModal()
  const { offsetWidth: w, offsetHeight: h } = dialog.value
  place['--left'] = `${Math.max(8, Math.min(r.left, document.documentElement.getBoundingClientRect().width - w - 8))}px`
  place['--top'] = `${r.bottom + 6 + h <= innerHeight - 8 ? r.bottom + 6 : r.top - 6 - h >= 8 ? r.top - 6 - h : Math.max(8, innerHeight - h - 8)}px`
  // not where that would bring up a keyboard over half the screen
  if (!matchMedia('(pointer: coarse)').matches) search.value.focus()
  else dialog.value.focus()
  try {
    groups.value = await loadEmoji()
    const past = await used(tellingWords(props.meaning).join(' '), false)
    const had = new Set(past.map((e) => plain(e.emoji)))
    suggested.value = [...past, ...suggestEmoji(groups.value, props.meaning).filter((e) => !had.has(plain(e.emoji)))].slice(0, 2 * COLUMNS)
  } catch {
    failed.value = 'The emoji could not be loaded. Close this and try again.'
  }
}
function choose(emoji) {
  value.value = emoji
  dialog.value.close()
}
const cells = () => list.value?.querySelectorAll('[data-at]') || []
function onListClick(e) {
  const cell = e.target.closest('[data-at]')
  if (cell) choose(cell.textContent.trim())
}
function toTop() {
  at.value = 0
  list.value?.scrollTo(0, 0)
}
async function toGroup(i) {
  query.value = ''
  results.value = null
  await nextTick()
  const section = list.value.querySelectorAll('section')[i + (suggested.value.length ? 1 : 0)]
  section?.scrollIntoView({ block: 'start' })
  at.value = numbered.value[i + (suggested.value.length ? 1 : 0)]?.from ?? 0
}

function focusCell(i) {
  at.value = i
  cells()[i]?.focus()
}
async function onSearchKey(e) {
  if (e.isComposing) return
  if (e.key === 'Enter') {
    e.preventDefault() // not the form around it
    if (!query.value.trim()) return
    await searching
    await nextTick()
    cells()[0]?.click()
  } else if (e.key === 'ArrowDown' && cells().length) {
    e.preventDefault()
    focusCell(0)
  }
}
// arrows move among the emoji, also from one section into the next
function onListKey(e) {
  if (!e.target.dataset.at) return
  const i = Number(e.target.dataset.at)
  const s = numbered.value.findIndex((x) => i < x.from + x.emojis.length)
  const { from, emojis } = numbered.value[s]
  const column = (i - from) % COLUMNS
  const last = from + emojis.length - 1
  let to
  if (e.key === 'ArrowRight') to = i + 1
  else if (e.key === 'ArrowLeft') to = i - 1
  else if (e.key === 'Home') to = i - column
  else if (e.key === 'End') to = Math.min(i - column + COLUMNS - 1, last)
  else if (e.key === 'ArrowDown') {
    const next = numbered.value[s + 1]
    if (i - column + COLUMNS <= last) to = Math.min(i + COLUMNS, last)
    else to = next ? next.from + Math.min(column, next.emojis.length - 1) : i
  } else if (e.key === 'ArrowUp') {
    const before = numbered.value[s - 1]
    if (i - COLUMNS >= from) to = i - COLUMNS
    else if (before) {
      const row = before.from + Math.floor((before.emojis.length - 1) / COLUMNS) * COLUMNS
      to = Math.min(row + column, before.from + before.emojis.length - 1)
    } else to = -1
  } else return
  e.preventDefault()
  if (to < 0) search.value.focus()
  else if (to < cells().length) focusCell(to)
}
</script>

<template>
  <span class="emoji-field">
    <button ref="button" type="button" class="input field" :aria-label="value ? `${label}: ${value}` : `${label}: none`" :title="label" aria-haspopup="dialog" :aria-expanded="open" @click="show">
      <template v-if="value">{{ value }}</template><AppIcon v-else name="FaceAdd" class="none" />
    </button>
    <!-- what is typed or pasted in it is not for the form around it -->
    <dialog v-if="open" ref="dialog" class="picker" aria-label="Choose an emoji" tabindex="-1" :style="place" @close.stop="open = false" @cancel.stop @keydown.stop @paste.stop @pointerdown.self="dialog.close()">
      <div class="box">
        <div class="head">
          <input ref="search" v-model="query" type="search" class="input" placeholder="Search, e.g. river" aria-label="Search emoji" autocomplete="off" spellcheck="false" enterkeyhint="done" @input="toTop" @keydown="onSearchKey" />
          <button type="button" class="btn btn-icon btn-sm" aria-label="Close" title="Close" @click="dialog.close()"><AppIcon name="Close" /></button>
        </div>
        <div class="kinds" role="group" aria-label="Kinds of emoji">
          <button v-for="(g, i) in groups" :key="g.name" type="button" :title="g.name" :aria-label="g.name" @click="toGroup(i)">{{ KINDS[i] }}</button>
        </div>
        <div ref="list" class="list" :style="{ '--columns': COLUMNS }" @click="onListClick" @keydown="onListKey">
          <p v-if="failed" class="say" role="alert">{{ failed }}</p>
          <p v-else-if="!groups.length" class="say" role="status"><span class="spinner"></span> Loading…</p>
          <p v-else-if="!sections.length" class="say" role="status">No emoji found. Try another word, or paste one here.</p>
          <section v-for="s in numbered" v-else :key="s.name" :style="{ '--rows': Math.ceil(s.emojis.length / COLUMNS) }">
            <h3>{{ s.name }}</h3>
            <div class="grid">
              <button v-for="(e, i) in s.emojis" :key="e.emoji" type="button" :data-at="s.from + i" :tabindex="s.from + i === at ? 0 : -1" :title="e.name" :aria-label="e.name" :aria-pressed="shown(e) === value">{{ shown(e) }}</button>
            </div>
          </section>
        </div>
        <div class="foot">
          <div class="tones" role="radiogroup" aria-label="Skin tone">
            <label v-for="(t, i) in TONES" :key="t" :title="TONE_NAMES[i]">
              <input v-model="tone" type="radio" :value="t" :aria-label="TONE_NAMES[i]" class="visually-hidden" /><span>{{ toned('✋', t) }}</span>
            </label>
          </div>
          <button v-if="value" type="button" class="btn btn-sm" @click="choose('')">Remove {{ value }}</button>
        </div>
      </div>
    </dialog>
  </span>
</template>

<style scoped>
.emoji-field { display: block; }
.field {
  display: grid;
  place-items: center;
  padding: 0;
  font-size: 1.125rem;
  line-height: 1;
  cursor: pointer;
}
.none { color: var(--color-ink-faint); }

.picker {
  position: fixed;
  inset: var(--top, 0) auto auto var(--left, 0);
  width: 23rem;
  height: min(27rem, 100dvh - 1rem);
  margin: 0;
  padding: 0;
  overflow: hidden;
  border-radius: 1.5rem;
  background: var(--color-raised);
  color: var(--color-ink);
  box-shadow: var(--shadow-float);
  font-size: 1rem;
  text-align: left;
  outline: 0;
  transition: opacity 0.12s;
  @starting-style { opacity: 0; }

  &::backdrop { background: transparent; }
}
.box {
  display: flex;
  flex-direction: column;
  height: 100%;
}
.head {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  padding: 0.75rem 0.75rem 0.375rem;
  .input { flex: 1; min-width: 0; }
  ::-webkit-search-cancel-button { display: none; } /* it would stand beside the one that closes */
}
.kinds {
  display: flex;
  padding-inline: 0.625rem;
  button {
    flex: 1;
    height: 2.125rem;
    font-size: 1.125rem;
  }
}
.kinds button,
.grid button {
  display: grid;
  place-items: center;
  padding: 0;
  border-radius: 0.75rem;
  line-height: 1;
  cursor: pointer;
  &:hover { background: var(--color-fill); }
  &:focus-visible { outline-offset: -2px; }
}
.list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-width: thin;
  padding-inline: 0.625rem;
}
.list section {
  /* those out of sight cost nothing */
  content-visibility: auto;
  contain-intrinsic-height: auto calc(2rem + var(--rows) * 2.5rem);
}
.list h3 {
  display: flex;
  align-items: end;
  height: 2rem;
  padding: 0 0.375rem 0.25rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}
.grid {
  display: grid;
  grid-template-columns: repeat(var(--columns), minmax(0, 1fr));
  button {
    height: 2.5rem;
    font-size: 1.5rem;
    &[aria-pressed='true'] { background: var(--color-fill-strong); }
  }
}
.say {
  padding: 1.5rem 0.75rem;
  color: var(--color-ink-soft);
}
.foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
  min-height: 3rem;
  padding: 0.375rem 0.75rem;
}
.tones {
  display: flex;
  span {
    display: grid;
    place-items: center;
    width: 2rem;
    height: 2rem;
    border-radius: 0.75rem;
    font-size: 1.125rem;
    line-height: 1;
    cursor: pointer;
  }
  span:hover { background: var(--color-fill); }
  input:checked + span { background: var(--color-fill-strong); }
  input:focus-visible + span { outline: 2px solid var(--color-focus); outline-offset: -2px; }
}

/* on a phone: at the top, clear of the keyboard */
@media (max-width: 640px) {
  .picker {
    inset: 0.5rem 0.5rem auto;
    width: auto;
    max-width: none;
    height: min(32rem, 100dvh - 1rem);
    &::backdrop { background: var(--color-scrim); }
  }
}
</style>
