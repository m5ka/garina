<script setup>
// Editable list of glosses (senses); used recursively for sub-senses.
import { computed, ref } from 'vue'
import { askConfirm } from '../lib/confirm.js'
import { store, tagById, toast } from '../lib/store.js'
import { captionOf, imageFiles, uploadPicture } from '../lib/pictures.js'
import CdsIcon from './CdsIcon.vue'
import PictureCredit from './PictureCredit.vue'
import PicturePicker from './PicturePicker.vue'
import PictureViewer from './PictureViewer.vue'
import { newGloss } from '../lib/editing.js'

const props = defineProps({
  glosses: Array,
  depth: { type: Number, default: 0 },
  prefix: { type: String, default: '' },
})
// a sub-sense asking to become a sense of this list again (handled by the list above)
const emit = defineEmits(['outdent'])

// Sub-senses go at most MAX_DEPTH levels deep (1a, 1a.i …).
const MAX_DEPTH = 3
const height = (g) => (g.subsenses.length ? 1 + Math.max(...g.subsenses.map(height)) : 0)
const label = (g) => (g.text.trim() ? `“${g.text.trim()}”` : 'the meaning above')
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
  above._open = true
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
  const hasContent = g.text || g.examples.length || g.subsenses.length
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
function movePicture(g, i, by) {
  const [p] = g.pictures.splice(i, 1)
  g.pictures.splice(i + by, 0, p)
}
const viewing = ref(null)
const picking = ref(null) // the meaning a picture is being chosen for
const withCaptions = (list) => list.map((p) => ({ ...p, ...captionOf(p) }))

function addTag(g, id) {
  if (id && !g.tags.includes(id)) g.tags.push(id)
}
// usage labels, with their kind (register, grammar …) as a hint
const labelOptions = computed(() => {
  const kinds = Object.fromEntries(store.meta.label_kinds.map((k) => [k.value, k.label.toLowerCase()]))
  return [...store.meta.labels].sort((a, b) => a.name.localeCompare(b.name))
    .map((l) => ({ value: l.name, label: l.name, hint: kinds[l.kind] || '' }))
})
function lastPeriodOptions(g) {
  const firstOrder = store.meta.periods.find((x) => x.slug === g.first_period)?.order ?? 0
  return [
    { value: null, label: '→ still in use' },
    ...store.meta.periods.map((p) => ({ value: p.slug, label: `until ${p.name}`, disabled: p.order < firstOrder })),
  ]
}
function addSub(g) {
  g.subsenses.push(newGloss(g.first_period))
  g._open = true
}
const number = (i) => (props.depth === 0 ? String(i + 1) : `${props.prefix}${String.fromCharCode(97 + i)}`)
</script>

<template>
  <div class="gloss-list" :class="{ nested: depth > 0 }">
    <div v-for="(g, i) in glosses" :key="g._key" class="gloss" :class="[`period-${g.first_period}`, { open: g._open }]">
      <div class="row">
        <span class="num mono">{{ number(i) }}</span>
        <input v-model="g.emoji" class="cds--text-input emoji" aria-label="Emoji" placeholder="🙂" maxlength="16" />
        <AppCombobox v-model="g.labelsText" class="labels" separator="," :options="labelOptions" aria-label="Labels (comma separated)" placeholder="labels" title="Usage labels such as poetic, vulgar, reflexive. Separate with commas." />
        <input v-model="g.text" class="cds--text-input text" aria-label="Meaning" placeholder="meaning, e.g. sun, daylight" required />
        <AppDropdown v-model="g.first_period" class="period period-first" aria-label="First attested" title="First attested in" :options="store.meta.periods.map((p) => ({ value: p.slug, label: `${p.emoji} ${p.name}` }))" />
        <AppDropdown v-model="g.last_period" class="period" aria-label="Last attested" title="Last attested in" :options="lastPeriodOptions(g)" />
        <div class="row-actions">
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :aria-expanded="!!g._open" :title="g._open ? 'Hide details' : 'Topics, examples, notes, sub-senses'" @click="g._open = !g._open">
            <CdsIcon :name="g._open ? 'ChevronDown' : 'ChevronRight'" />
            <span v-if="!g._open && (g.examples.length || g.subsenses.length || g.tags.length || g.note)" class="dot" aria-hidden="true"></span>
          </button>
          <button v-if="depth > 0" type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Make this a meaning of its own again (not a sub-sense)" @click="emit('outdent', i)"><CdsIcon name="IndentLess" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :title="indentTarget(i) ? `Make this a sub-sense of ${label(glosses[i - 1])}` : i === 0 ? 'Move a meaning below another to make it a sub-sense of it' : 'Sub-senses can’t go deeper'" :disabled="!indentTarget(i)" @click="indent(i)"><CdsIcon name="IndentMore" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move up" :disabled="i === 0" @click="move(i, -1)"><CdsIcon name="ArrowUp" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move down" :disabled="i === glosses.length - 1" @click="move(i, 1)"><CdsIcon name="ArrowDown" /></button>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only danger" title="Remove sense" @click="remove(i)"><CdsIcon name="TrashCan" /></button>
        </div>
      </div>

      <div v-if="g._open" class="details">
        <div class="field-row">
          <div class="wide">
            <span class="cds--label">Topics</span>
            <div class="tag-picker">
              <button v-for="t in g.tags" :key="t" type="button" class="cds--tag cds--tag--filter cds--tag--sm tag-chip" :title="`Remove ${tagById(t)?.name}`" @click="g.tags.splice(g.tags.indexOf(t), 1)">
                <span class="cds--tag__label">{{ tagById(t)?.emoji }} {{ tagById(t)?.name }}</span>
                <CdsIcon name="Close" />
              </button>
              <AppDropdown
                :model-value="null"
                class="add-tag"
                size="sm"
                aria-label="Add topic"
                placeholder="+ add topic"
                searchable
                :options="[...store.meta.tags].sort((a, b) => a.name.localeCompare(b.name)).filter((t) => !g.tags.includes(t.id)).map((t) => ({ value: t.id, label: `${t.emoji} ${t.name}`.trim() }))"
                @change="(id) => addTag(g, id)"
              />
            </div>
          </div>
          <div>
            <label class="cds--label" :for="`gd-${g._key}`">Sense coined on</label>
            <input :id="`gd-${g._key}`" v-model="g.date_added" type="date" class="cds--text-input" />
          </div>
        </div>
        <div class="field-row">
          <div>
            <label class="cds--label" :for="`gn-${g._key}`">Note</label>
            <textarea :id="`gn-${g._key}`" v-model="g.note" class="cds--text-area" rows="2" placeholder="Shown under the meaning"></textarea>
          </div>
          <div>
            <label class="cds--label" :for="`go-${g._key}`">Sense origin</label>
            <textarea :id="`go-${g._key}`" v-model="g.origin" class="cds--text-area" rows="2" placeholder="How this meaning arose, e.g. calque english byte"></textarea>
          </div>
        </div>

        <div class="pictures" :class="{ dropping: g._drop }" @dragover.prevent="g._drop = true" @dragleave="g._drop = false" @drop.prevent="g._drop = false; addPictures(g, imageFiles($event.dataTransfer))" @paste="pastePictures(g, $event)">
          <span class="cds--label">Pictures</span>
          <div v-for="(p, pi) in g.pictures" :key="p.id" class="picture-row">
            <button type="button" class="picture-thumb" :title="'Open the picture'" @click="viewing = { pictures: withCaptions(g.pictures), start: pi }">
              <img :src="p.thumb" :width="p.thumb_width" :height="p.thumb_height" alt="" />
            </button>
            <div class="picture-fields">
              <input v-model="p.caption" class="cds--text-input" maxlength="500" :aria-label="`Caption of picture ${pi + 1}`" :placeholder="p.default_caption ? `Caption: ${p.default_caption}` : 'Caption, e.g. raudas **abāl**'" title="**bold**, *italics*. Empty: the picture’s own description is shown" />
              <input v-model="p.caption_translation" class="cds--text-input translation-input" maxlength="500" :aria-label="`Translation of the caption of picture ${pi + 1}`" :placeholder="!p.caption && p.default_translation ? `Translation: ${p.default_translation}` : 'Translation, e.g. red **apple**'" title="Shown under the caption; **bold**, *italics*" />
              <span class="picture-credit">
                <strong>{{ p.title || 'Untitled' }}</strong>
                <PictureCredit :picture="p" warn />
                <a :href="`/pictures?edit=${p.id}`" target="_blank" rel="noopener" class="picture-edit" title="Licence, author and source are kept in the picture library (opens in a new tab)">edit details</a>
              </span>
            </div>
            <div class="picture-actions">
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move up" :disabled="pi === 0" @click="movePicture(g, pi, -1)"><CdsIcon name="ArrowUp" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" title="Move down" :disabled="pi === g.pictures.length - 1" @click="movePicture(g, pi, 1)"><CdsIcon name="ArrowDown" /></button>
              <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only danger" title="Remove the picture" @click="g.pictures.splice(pi, 1)"><CdsIcon name="TrashCan" /></button>
            </div>
          </div>
          <div class="picture-add">
            <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" :disabled="g.pictures.length >= 20" @click="picking = g"><CdsIcon name="Image" />&nbsp;Add a picture</button>
            <span class="hint">{{ g._uploading ? 'Uploading…' : 'from the library, Wikimedia Commons or your computer; or drop or paste one here' }}</span>
          </div>
        </div>

        <div class="examples">
          <span class="cds--label">Example sentences</span>
          <div v-for="(ex, ei) in g.examples" :key="ex._key" class="example">
            <input v-model="ex.text" class="cds--text-input ex-text" placeholder="Oderian sentence" aria-label="Example sentence" />
            <input v-model="ex.translation" class="cds--text-input" placeholder="Translation" aria-label="Translation" />
            <input v-model="ex.note" class="cds--text-input" placeholder="Note (optional)" aria-label="Example note" />
            <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only danger" title="Remove example" @click="g.examples.splice(ei, 1)"><CdsIcon name="TrashCan" /></button>
          </div>
          <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="g.examples.push({ _key: Math.random(), text: '', translation: '', note: '' })">
            <CdsIcon name="Add" />&nbsp;Add example
          </button>
        </div>

        <div v-if="g.subsenses.length" class="subsenses">
          <span class="cds--label">Sub-senses</span>
          <GlossEditor :glosses="g.subsenses" :depth="depth + 1" :prefix="number(i)" @outdent="(si) => outdentFrom(i, si)" />
        </div>
        <button v-if="depth < MAX_DEPTH" type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="addSub(g)">
          <CdsIcon name="Add" />&nbsp;Add sub-sense
        </button>
      </div>
    </div>
    <PictureViewer v-if="viewing" :pictures="viewing.pictures" :start="viewing.start" @close="viewing = null" />
    <PicturePicker v-if="picking" :taken="picking.pictures.map((p) => p.id)" :suggest="picking.text.split(/[,;(]/)[0].trim()" @pick="(p) => attach(picking, p)" @close="picking = null" />
  </div>
</template>

<style scoped lang="scss">
.gloss {
  border-left: 3px solid var(--period);
  background: var(--cds-layer-01);
  margin-bottom: 1px;
}
.nested .gloss {
  background: var(--cds-layer-02, var(--cds-background));
}
.row {
  display: grid;
  grid-template-columns: 2rem 3.25rem minmax(6rem, 9rem) minmax(10rem, 1fr) 9.5rem 9.5rem auto;
  align-items: center;
  gap: 1px;
}
.row .cds--text-input,
.row :deep(.cds--text-input) {
  height: 2.5rem;
  border-bottom-color: transparent;
}
.row .cds--text-input:focus,
.row :deep(.cds--text-input:focus) {
  border-bottom-color: var(--cds-focus);
}
.row .period {
  --dd-border: transparent;
}
.num {
  text-align: center;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.emoji {
  text-align: center;
  padding: 0;
  font-size: 1.125rem;
}
.labels :deep(input) {
  font-style: italic;
}
.row-actions {
  display: flex;
  position: relative;
}
.dot {
  position: absolute;
  top: 0.5rem;
  left: 1.5rem;
  width: 0.375rem;
  height: 0.375rem;
  border-radius: 50%;
  background: var(--cds-interactive);
}
.danger:hover {
  color: var(--cds-text-error);
}
.details {
  padding: 1rem 1rem 1rem 2.5rem;
  display: flex;
  flex-direction: column;
  gap: 1rem;
  border-top: 1px dashed var(--cds-border-subtle-01);
}
.tag-picker {
  display: flex;
  flex-wrap: wrap;
  gap: 0.25rem;
  align-items: center;
}
.tag-chip {
  cursor: pointer;
  gap: 0.25rem;
}
.add-tag {
  width: 11rem;
}
.pictures {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  padding: 0.25rem;
  margin: -0.25rem;
  outline: 2px dashed transparent;
}
.pictures.dropping {
  outline-color: var(--cds-focus);
}
.picture-row {
  display: grid;
  grid-template-columns: 5rem 1fr auto;
  gap: 0.5rem;
  align-items: center;
}
.picture-thumb {
  display: grid;
  place-items: center;
  width: 5rem;
  height: 4rem;
  padding: 0;
  border: 0;
  background: var(--cds-layer-02, var(--cds-layer-01));
  cursor: zoom-in;
}
.picture-thumb {
  overflow: hidden;
}
.picture-thumb img {
  max-width: 5rem;
  max-height: 4rem;
  width: auto;
  height: auto;
}
.picture-fields {
  display: grid;
  gap: 1px;
}
.translation-input {
  height: 2rem !important;
  font-size: 0.8125rem;
}
.picture-credit {
  display: flex;
  flex-wrap: wrap;
  gap: 0 0.5rem;
  padding: 0.25rem 0 0 1rem;
  color: var(--cds-text-secondary);
  font-size: 0.75rem;
}
.picture-credit strong {
  font-weight: 600;
  color: var(--cds-text-primary);
}
.picture-edit {
  margin-left: auto;
}
.picture-actions {
  display: flex;
}
.picture-add {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}
.picture-add .hint {
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.examples {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  align-items: flex-start;
}
.example {
  display: grid;
  grid-template-columns: 2fr 2fr 1fr auto;
  gap: 1px;
  width: 100%;
}
.ex-text {
  font-family: var(--garina-serif);
  font-style: italic;
}
.subsenses {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
}
/* follows the editor's width (it sits in the word list's side pane), not the window's:
   the meaning on top, then number · emoji · labels, then the two periods under the labels */
@container editor (max-width: 56rem) {
  .row {
    grid-template-columns: 2rem 3.25rem 1fr 1fr;
  }
  .row .text {
    grid-column: 1 / -1;
    order: -1;
  }
  .row .labels {
    grid-column: 3 / -1;
  }
  .row .period-first {
    grid-column: 3;
  }
  .row-actions {
    grid-column: 1 / -1;
    justify-content: flex-end;
  }
  .example {
    grid-template-columns: 1fr auto;
  }
}
</style>
