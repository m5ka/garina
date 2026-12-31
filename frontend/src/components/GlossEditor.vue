<script setup>
// Editable list of glosses (senses); used recursively for sub-senses. Each is one line that opens
// into its fields; optional ones show once filled in or asked for (“+ Note”).
import { computed, nextTick, ref } from 'vue'
import { askConfirm } from '../lib/confirm.js'
import { store, tagById, toast } from '../lib/store.js'
import { captionOf, imageFiles, uploadPicture } from '../lib/pictures.js'
import { classical } from '../lib/oderian.js'
import { markKeys, sentenceText } from '../lib/sentence.js'
import ActionMenu from './ActionMenu.vue'
import AddPicker from './AddPicker.vue'
import AppIcon from './AppIcon.vue'
import EditChip from './EditChip.vue'
import GlossText from './GlossText.vue'
import PictureCredit from './PictureCredit.vue'
import PicturePicker from './PicturePicker.vue'
import EmojiPicker from './EmojiPicker.vue'
import PictureViewer from './PictureViewer.vue'
import RecordingField from './RecordingField.vue'
import VarietyPicker from './VarietyPicker.vue'
import { newCitation, newExample, newGloss, spanText } from '../lib/editing.js'

const props = defineProps({
  glosses: Array,
  depth: { type: Number, default: 0 },
  prefix: { type: String, default: '' },
})
// a sub-sense asking to become a sense of this list again (handled by the list above)
const emit = defineEmits(['outdent'])

// in examples, citations and their translations
const MARKS = '**bold** (Ctrl+B), *italics* (Ctrl+I), e.g. to highlight the word'
const GLOSS_MARKS = '**bold** (Ctrl+B), *italics* (Ctrl+I), e.g. *forms the past tense*'

// Sub-senses go at most MAX_DEPTH levels deep (1a, 1a.i …).
const MAX_DEPTH = 3
const height = (g) => (g.subsenses.length ? 1 + Math.max(...g.subsenses.map(height)) : 0)
/** The meaning above, if this one can go under it (with its own sub-senses). */
function indentTarget(i) {
  const above = props.glosses[i - 1]
  return above && props.depth + 1 + height(props.glosses[i]) <= MAX_DEPTH ? above : null
}
/** Make a sense a sub-sense of the one above it (its last sub-sense). */
function indent(i) {
  const above = indentTarget(i)
  if (!above) return
  const [g] = props.glosses.splice(i, 1)
  above.subsenses.push(g)
}
/** A sub-sense of glosses[i] comes out to this level, just after glosses[i]. */
function outdentFrom(i, si) {
  const [g] = props.glosses[i].subsenses.splice(si, 1)
  props.glosses.splice(i + 1, 0, g)
}

function move(i, d) {
  const list = props.glosses
  const j = i + d
  if (j < 0 || j >= list.length) return
  ;[list[i], list[j]] = [list[j], list[i]]
}
async function remove(i) {
  const g = props.glosses[i]
  const hasContent = g.text || g.examples.length || g.citations.length || g.subsenses.length
  if (hasContent) {
    const ok = await askConfirm({
      title: `Remove the sense “${g.text || 'untitled'}”${g.subsenses.length ? ' and its sub-senses' : ''}?`,
      body: 'This takes effect when you save the entry.',
      confirmText: 'Remove',
      danger: true,
    })
    if (!ok || props.glosses[i] !== g) return
  }
  props.glosses.splice(i, 1)
}
// --- pictures, from the library (or dropped / pasted: uploaded into it at once); they belong to
// the meaning when the entry is saved
function attach(g, picture) {
  if (!g.pictures.some((p) => p.id === picture.id)) {
    g.pictures.push({ ...picture, caption: '', caption_translation: '', default_caption: picture.description, default_translation: picture.translation })
  }
}
async function addPictures(g, files) {
  if (!files.length) return
  g._uploading = (g._uploading || 0) + files.length
  for (const file of files) {
    try {
      attach(g, await uploadPicture(file))
    } catch (e) {
      toast('Picture not added', { kind: 'error', subtitle: e.message })
    } finally {
      g._uploading -= 1
    }
  }
}
function pastePictures(g, e) {
  const files = imageFiles(e.clipboardData)
  if (!files.length) return // ordinary text
  e.preventDefault()
  addPictures(g, files)
}
function moveIn(list, i, by) {
  const [item] = list.splice(i, 1)
  list.splice(i + by, 0, item)
}
const viewing = ref(null)
const picking = ref(null) // the meaning a picture is being chosen for
const withCaptions = (list) => list.map((p) => ({ ...p, ...captionOf(p) }))

const tagOptions = (g) => [...store.meta.tags].filter((t) => !g.tags.includes(t.id)).sort((a, b) => a.name.localeCompare(b.name))
  .map((t) => ({ value: t.id, label: `${t.emoji} ${t.name}`.trim(), also: [t.name] }))
// usage labels, with their kind (register, grammar …) as a hint
const labelOptions = computed(() => {
  const kinds = Object.fromEntries(store.meta.label_kinds.map((k) => [k.value, k.label.toLowerCase()]))
  return [...store.meta.labels].sort((a, b) => a.name.localeCompare(b.name))
    .map((l) => ({ value: l.name, label: l.name, hint: kinds[l.kind] || '' }))
})
function lastPeriodOptions(g) {
  const firstOrder = store.meta.periods.find((x) => x.slug === g.first_period)?.order ?? 0
  return [
    { value: null, label: 'still in use' },
    ...store.meta.periods.map((p) => ({ value: p.slug, label: p.name, disabled: p.order < firstOrder })),
  ]
}
const number = (i) => (props.depth === 0 ? String(i + 1) : `${props.prefix}${String.fromCharCode(97 + i)}`)

// --- opening, closing and what a closed line tells
const inGloss = (g, selector) => document.querySelector(`[data-gloss="${g._key}"] ${selector}`)
function focus(g, selector = '.text') {
  nextTick(() => inGloss(g, selector)?.focus())
}
function open(g) {
  g._open = true
  focus(g)
}
function close(g) {
  g._open = false
  focus(g, '.summary')
}
const count = (n, one, many = `${one}s`) => (n ? `${n} ${n === 1 ? one : many}` : '')
const extras = (g) => [
  count(g.examples.length, 'example'), count(g.citations.length, 'citation'), count(g.pictures.length, 'picture'), g.note.trim() && 'note',
].filter(Boolean).join(' · ')

function addSub(g) {
  const sub = newGloss(g.first_period)
  g.subsenses.push(sub)
  focus(sub)
}
function addField(g, name) {
  g._show[name] = true
  focus(g, `.f-${name}`)
}
function addExample(g) {
  g.examples.push(newExample())
  nextTick(() => [...document.querySelectorAll(`[data-gloss="${g._key}"] > .open .ex-text`)].at(-1)?.focus())
}
function addCitation(g) {
  g.citations.push(newCitation())
  nextTick(() => [...document.querySelectorAll(`[data-gloss="${g._key}"] > .open .cit-text`)].at(-1)?.focus())
}
const actions = (g, i) => [
  { label: 'Move up', icon: 'ArrowUp', disabled: i === 0, run: () => move(i, -1) },
  { label: 'Move down', icon: 'ArrowDown', disabled: i === props.glosses.length - 1, run: () => move(i, 1) },
  { label: 'Make it a sub-sense of the one above', icon: 'IndentMore', disabled: !indentTarget(i), run: () => indent(i) },
  ...(props.depth > 0 ? [{ label: 'Make it a meaning of its own', icon: 'IndentLess', run: () => emit('outdent', i) }] : []),
  { label: 'Remove', icon: 'TrashCan', danger: true, run: () => remove(i) },
]
// for a picture or citation
const itemActions = (list, i) => [
  { label: 'Move up', icon: 'ArrowUp', disabled: i === 0, run: () => moveIn(list, i, -1) },
  { label: 'Move down', icon: 'ArrowDown', disabled: i === list.length - 1, run: () => moveIn(list, i, 1) },
  { label: 'Remove', icon: 'TrashCan', danger: true, run: () => list.splice(i, 1) },
]
// pictures can be dropped anywhere on an open meaning; dragged text goes into its field as usual
const hasFiles = (e) => [...(e.dataTransfer?.types || [])].includes('Files')
function onDragover(g, e) {
  if (!hasFiles(e)) return
  e.preventDefault()
  g._drop = true
}
function onDrop(g, e) {
  g._drop = false
  if (!hasFiles(e)) return
  e.preventDefault()
  addPictures(g, imageFiles(e.dataTransfer))
}
</script>

<template>
  <div class="gloss-list">
    <div v-for="(g, i) in glosses" :key="g._key" class="gloss" :class="`period-${g.first_period}`" :data-gloss="g._key">
      <div v-if="!g._open" class="line">
        <button type="button" class="summary" aria-expanded="false" @click="open(g)">
          <AppIcon name="ChevronRight" class="chevron" />
          <span class="num mono">{{ number(i) }}</span>
          <span v-if="g.emoji" class="sign">{{ g.emoji }}</span>
          <span class="what">
            <span v-if="g.varieties.length" class="in-variety">{{ g.varieties.map((v) => v.name).join(', ') }}</span>
            <GlossText v-if="g.text.trim()" :text="g.text" /><em v-else class="missing">no meaning yet</em>
            <em v-if="g.labelsText" class="quiet">{{ g.labelsText }}</em>
          </span>
          <span class="aside"><span v-if="extras(g)">{{ extras(g) }}</span><span>{{ spanText(g.first_period, g.last_period, store.meta.periods) }}</span></span>
        </button>
        <ActionMenu :items="actions(g, i)" :label="`Actions for meaning ${number(i)}`" />
      </div>

      <div v-else class="open" :class="{ dropping: g._drop }" @dragover="onDragover(g, $event)" @dragleave="g._drop = false" @drop="onDrop(g, $event)" @paste="pastePictures(g, $event)">
        <div class="line main">
          <button type="button" class="close" aria-expanded="true" title="Close" :aria-label="`Close meaning ${number(i)}`" @click="close(g)">
            <AppIcon name="ChevronDown" class="chevron" />
            <span class="num mono">{{ number(i) }}</span>
          </button>
          <EmojiPicker v-model="g.emoji" class="emoji" :meaning="g.text" />
          <input v-model="g.text" class="input text" aria-label="Meaning" placeholder="meaning, e.g. sun, daylight" :title="GLOSS_MARKS" required @keydown="markKeys" />
          <ActionMenu class="main-menu" :items="actions(g, i)" :label="`Actions for meaning ${number(i)}`" />
        </div>

        <div class="fields">
          <div class="basics">
            <div class="labels">
              <label class="label" :for="`gl-${g._key}`">Labels</label>
              <AppCombobox :id="`gl-${g._key}`" v-model="g.labelsText" separator="," :options="labelOptions" placeholder="poetic, vulgar…" title="Usage labels such as poetic, vulgar, reflexive. Separate with commas." />
            </div>
            <AppDropdown v-model="g.first_period" label="From" title="First attested in" :options="store.meta.periods.map((p) => ({ value: p.slug, label: `${p.emoji} ${p.name}` }))" />
            <AppDropdown v-model="g.last_period" label="Until" title="Last attested in" :options="lastPeriodOptions(g)" />
          </div>

          <div v-if="g._show.note">
            <label class="label" :for="`gn-${g._key}`">Note</label>
            <textarea :id="`gn-${g._key}`" v-model="g.note" class="input f-note" rows="2" placeholder="Shown under the meaning"></textarea>
          </div>
          <div v-if="g._show.origin">
            <label class="label" :for="`go-${g._key}`">Sense origin</label>
            <textarea :id="`go-${g._key}`" v-model="g.origin" class="input f-origin" rows="2" placeholder="How this meaning arose, e.g. calque english byte"></textarea>
          </div>
          <div v-if="g._show.date" class="date">
            <label class="label" :for="`gd-${g._key}`">Sense coined on</label>
            <input :id="`gd-${g._key}`" v-model="g.date_added" type="date" class="input f-date" />
          </div>

          <div v-if="g.examples.length">
            <span class="label">Examples</span>
            <div v-for="(ex, ei) in g.examples" :key="ex._key" class="example">
              <input v-model="ex.text" @change="ex.text = classical(ex.text)" class="input ex-text" placeholder="Oderian sentence, e.g. raudas **abāl**" aria-label="Example sentence" :title="MARKS" @keydown="markKeys" />
              <input v-model="ex.translation" class="input" placeholder="Translation, e.g. red **apple**" aria-label="Translation" :title="MARKS" @keydown="markKeys" />
              <button type="button" class="btn btn-icon" title="Remove example" aria-label="Remove example" @click="g.examples.splice(ei, 1)"><AppIcon name="Close" /></button>
              <input v-model="ex.note" class="input ex-note" placeholder="Note (optional)" aria-label="Example note" />
              <RecordingField v-model="ex.recording" class="ex-recording" :text="ex.text" :name="`example ${ei + 1}`" />
            </div>
          </div>

          <div v-if="g.citations.length">
            <span class="label">Citations</span>
            <div v-for="(c, ci) in g.citations" :key="c._key" class="citation">
              <div class="citation-fields">
                <textarea v-model="c.text" @change="c.text = classical(c.text)" class="input cit-text" rows="2" maxlength="5000" placeholder="Passage in Oderian" :aria-label="`Passage of citation ${ci + 1}`" :title="MARKS" @keydown="markKeys"></textarea>
                <textarea v-model="c.translation" class="input" rows="2" maxlength="5000" placeholder="Translation" :aria-label="`Translation of citation ${ci + 1}`" :title="MARKS" @keydown="markKeys"></textarea>
                <input v-model="c.source" class="input" maxlength="300" placeholder="Source: book, inscription, letter…" :aria-label="`Source of citation ${ci + 1}`" />
                <input v-model="c.author" class="input" maxlength="200" placeholder="Author" :aria-label="`Author of citation ${ci + 1}`" />
                <input v-model="c.date" class="input" maxlength="60" placeholder="Date, e.g. c. 150 BC" :aria-label="`Date of citation ${ci + 1}`" />
                <input v-model="c.locator" class="input" maxlength="200" placeholder="Where in it, e.g. book II, line 14" :aria-label="`Place in the source of citation ${ci + 1}`" />
                <input v-model="c.url" type="url" class="input" maxlength="500" placeholder="Link, https://…" :aria-label="`Link to the source of citation ${ci + 1}`" />
                <input v-model="c.note" class="input" maxlength="2000" placeholder="Note" :aria-label="`Note on citation ${ci + 1}`" />
                <RecordingField v-model="c.recording" class="cit-recording" :text="c.text" :name="`citation ${ci + 1}`" />
              </div>
              <ActionMenu :items="itemActions(g.citations, ci)" :label="`Actions for citation ${ci + 1}`" />
            </div>
          </div>

          <div v-if="g.pictures.length || g._uploading">
            <span class="label">Pictures</span>
            <div v-for="(p, pi) in g.pictures" :key="p.id" class="picture-row">
              <button type="button" class="picture-thumb" title="Open the picture" @click="viewing = { pictures: withCaptions(g.pictures), start: pi, thumbs: $event.currentTarget.closest('.picture-row').parentElement }">
                <img :src="p.thumb" :width="p.thumb_width" :height="p.thumb_height" alt="" />
              </button>
              <div class="picture-fields">
                <input v-model="p.caption" class="input" maxlength="500" :aria-label="`Caption of picture ${pi + 1}`" :placeholder="p.default_caption ? `Caption: ${p.default_caption}` : 'Caption, e.g. raudas **abāl**'" title="**bold** (Ctrl+B), *italics* (Ctrl+I). Empty: the picture’s own description is shown" @keydown="markKeys" />
                <input v-model="p.caption_translation" class="input" maxlength="500" :aria-label="`Translation of the caption of picture ${pi + 1}`" :placeholder="!p.caption && p.default_translation ? `Translation: ${p.default_translation}` : 'Translation, e.g. red **apple**'" title="Shown under the caption; **bold** (Ctrl+B), *italics* (Ctrl+I)" @keydown="markKeys" />
                <span class="picture-credit">
                  <strong>{{ p.title || 'Untitled' }}</strong>
                  <PictureCredit :picture="p" warn />
                  <a :href="`/pictures?edit=${p.id}`" target="_blank" rel="noopener" class="picture-edit" title="Licence, author and source are kept in the picture library (opens in a new tab)">edit details</a>
                </span>
              </div>
              <ActionMenu :items="itemActions(g.pictures, pi)" :label="`Actions for picture ${pi + 1}`" />
            </div>
            <span v-if="g._uploading" class="hint" role="status">Uploading…</span>
          </div>

          <div v-if="g.tags.length">
            <span class="label">Topics</span>
            <div class="chips">
              <EditChip v-for="t in g.tags" :key="t" :name="tagById(t)?.name || 'topic'" @remove="g.tags.splice(g.tags.indexOf(t), 1)">{{ tagById(t)?.emoji }} {{ tagById(t)?.name }}</EditChip>
            </div>
          </div>

          <div v-if="g.varieties.length">
            <span class="label">Only in</span>
            <div class="chips">
              <EditChip v-for="v in g.varieties" :key="v.id" :name="v.name" @remove="g.varieties.splice(g.varieties.indexOf(v), 1)">{{ v.name }}</EditChip>
            </div>
          </div>

          <div class="chips">
            <AddPicker label="Topic" name="Add a topic" placeholder="find a topic" :options="tagOptions(g)" @pick="(o) => g.tags.push(o.value)" />
            <VarietyPicker label="Variety" name="Add a variety of Oderian that has this meaning" :taken="g.varieties.map((v) => v.id)" @pick="(v) => g.varieties.push(v)" />
            <button v-if="!g._show.note" type="button" class="add-chip" @click="addField(g, 'note')">+ Note</button>
            <button type="button" class="add-chip" @click="addExample(g)">+ Example</button>
            <button type="button" class="add-chip" title="A passage from a text that uses this meaning, with its source" :disabled="g.citations.length >= 50" @click="addCitation(g)">+ Citation</button>
            <button v-if="depth < MAX_DEPTH" type="button" class="add-chip" @click="addSub(g)">+ Sub-sense</button>
            <button type="button" class="add-chip" title="From the library, Wikimedia Commons or your computer. You can also drop or paste one here." :disabled="g.pictures.length >= 20" @click="picking = g">+ Picture</button>
            <button v-if="!g._show.origin" type="button" class="add-chip" title="How this meaning arose" @click="addField(g, 'origin')">+ Sense origin</button>
            <button v-if="!g._show.date" type="button" class="add-chip" title="The date this sense was coined" @click="addField(g, 'date')">+ Coined on</button>
          </div>
        </div>
      </div>

      <GlossEditor v-if="g.subsenses.length" class="nested" :glosses="g.subsenses" :depth="depth + 1" :prefix="number(i)" @outdent="(si) => outdentFrom(i, si)" />
    </div>
    <PictureViewer v-if="viewing" :pictures="viewing.pictures" :start="viewing.start" :thumb="(i) => viewing.thumbs.querySelectorAll('.picture-thumb')[i]" @close="viewing = null" />
    <PicturePicker v-if="picking" :taken="picking.pictures.map((p) => p.id)" :suggest="sentenceText(picking.text).split(/[,;(]/)[0].trim()" @pick="(p) => attach(picking, p)" @close="picking = null" />
  </div>
</template>

<style scoped>
.gloss + .gloss {
  margin-top: 0.25rem;
}
.nested {
  margin-left: 1.5rem;
}
.line {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  padding-right: 0.5rem;
}
.summary {
  flex: 1;
  min-width: 0;
  min-height: 2.75rem;
  padding: 0.5rem 0.75rem;
  text-align: left;
}
.summary,
.close {
  border-radius: var(--radius-control);
  display: flex;
  align-items: center;
  gap: 0.5rem;
  border: 0;
  background: none;
  color: var(--color-ink);
  font: inherit;
  cursor: pointer;
  &:hover { background: var(--color-hover); }
  &:focus-visible { outline-offset: -2px; }
}
.chevron {
  flex: 0 0 auto;
  color: var(--color-ink-soft);
}
.num {
  min-width: 1rem;
  color: var(--period);
  font-weight: 700;
}
.what {
  flex: 1 1 auto;
  min-width: 0;
  overflow-wrap: anywhere;
}
.in-variety {
  margin-right: 0.375rem;
  padding: 0 0.375rem;
  border-radius: 0.75rem;
  background: var(--color-fill);
  color: var(--color-ink-soft);
  font-size: 0.75rem;
}
.quiet,
.missing {
  margin-left: 0.25rem;
  font-style: italic;
  color: var(--color-ink-soft);
}
.missing {
  margin-left: 0;
  color: var(--color-danger);
}
.aside {
  flex: 0 0 auto;
  display: flex;
  gap: 1rem;
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
/* the one being edited: a sheet of its own on the card, its number in its period's colour */
.open {
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  margin-block: 0.5rem;
  &.dropping { outline: 2px dashed var(--color-focus); outline-offset: -2px; }
}
.main {
  padding: 0.75rem 0.75rem 0;
}
.close {
  flex: 0 0 auto;
  height: 2.5rem;
}
.emoji {
  flex: 0 0 3rem;
}
.text {
  flex: 1;
  min-width: 0;
  font-size: 1rem;
}
.fields {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 0.75rem 1rem 1rem 3rem;
}
.basics {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 10.5rem 10.5rem;
  gap: 1rem;
}
.date {
  max-width: 12rem;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 0.375rem;
}
.example {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  gap: 0.375rem;
  & + & { margin-top: 0.5rem; }
  .btn { height: 2.5rem; min-height: 0; padding-block: 0; align-items: center; }
}
.citation {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 0.5rem;
  align-items: start;
  & + & { margin-top: 0.75rem; }
}
.citation-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.375rem;
}
.ex-recording {
  grid-column: 1 / 3;
}
.cit-recording {
  grid-column: 1 / -1;
}
.ex-note {
  grid-column: 1 / 3;
  height: 2rem;
  font-size: 0.8125rem;
}
.picture-row {
  display: grid;
  grid-template-columns: 5rem minmax(0, 1fr) auto;
  gap: 0.5rem;
  align-items: start;
  & + & { margin-top: 0.5rem; }
}
.picture-thumb {
  display: grid;
  place-items: center;
  width: 5rem;
  height: 5rem;
  padding: 0;
  border: 0;
  border-radius: 1rem;
  overflow: hidden;
  background: var(--color-raised);
  cursor: zoom-in;
  img { max-width: 5rem; max-height: 5rem; width: auto; height: auto; }
}
.picture-fields {
  display: grid;
  gap: 0.375rem;
}
.picture-credit {
  display: flex;
  flex-wrap: wrap;
  gap: 0 0.5rem;
  padding: 0.25rem 0 0 1rem;
  color: var(--color-ink-soft);
  font-size: 0.75rem;
  strong { font-weight: 600; color: var(--color-ink); }
}
.picture-edit {
  margin-left: auto;
}
.hint {
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
/* follows the editor's width (it is in a dialog), not the window's */
@container editor (max-width: 40rem) {
  .nested { margin-left: 0.75rem; }
  .line { gap: 0.25rem; padding-right: 0; }
  /* closed: the meaning has the width, and the rest is a line below it */
  .line:not(.main) { align-items: flex-start; }
  .summary {
    display: grid;
    grid-template-columns: auto auto auto minmax(0, 1fr);
    align-items: start;
    gap: 0;
    padding: 0.5rem 0;
    .chevron { height: 1.45em; }
    .num { margin-left: 0.25rem; }
    .sign { margin-left: 0.375rem; }
    .what,
    .aside { grid-column: 4; margin-left: 0.5rem; }
  }
  .aside { flex-wrap: wrap; gap: 0 0.75rem; }
  /* open: the meaning on a line of its own, below its number, emoji and menu */
  .main {
    flex-wrap: wrap;
    padding: 0.5rem 0.75rem 0;
    .text { order: 1; flex: 1 0 100%; margin-top: 0.25rem; }
  }
  .main-menu { margin-left: auto; }
  .fields { padding: 0.75rem; }
  .basics { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.75rem 0.375rem; }
  .basics .labels { grid-column: 1 / -1; }
  .basics :deep(.dd-field) { gap: 0.25rem; padding-inline: 0.75rem 0.5rem; }
  .example { grid-template-columns: minmax(0, 1fr) auto; }
  .example > :nth-child(2) { grid-column: 1; grid-row: 2; }
  .ex-note,
  .ex-recording { grid-column: 1; }
  .ex-note { height: 2.5rem; }
  .example + .example,
  .citation + .citation { margin-top: 0.75rem; padding-top: 0.75rem; border-top: 1px solid var(--color-line); }
  .citation { gap: 0.25rem; }
  .citation-fields > * { grid-column: 1 / -1; }
  .citation-fields > :nth-child(4) { grid-column: 1; } /* author and date */
  .citation-fields > :nth-child(5) { grid-column: 2; }
  .picture-row { grid-template-columns: 4rem minmax(0, 1fr) auto; gap: 0.375rem; }
  .picture-thumb { width: 4rem; height: 4rem; }
  .picture-thumb img { max-width: 4rem; max-height: 4rem; }
}
</style>
