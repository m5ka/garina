<script setup>
// The form for an infobox: its heading, and rows of labels with values, subheadings, pictures
// (several side by side) and text, beside a preview. Emits `save` with its Markdown.
import { computed, nextTick, onMounted, provide, reactive, ref } from 'vue'
import { infoboxMarkdown } from '../lib/infobox.js'
import { renderArticle } from '../lib/markdown.js'
import { linkAt, linkMarkdown, linkTarget, plainLinkText } from '../lib/mdlink.js'
import ArticleBody from './ArticleBody.vue'
import CdsIcon from './CdsIcon.vue'
import LinkPopup from './LinkPopup.vue'
import PicturePicker from './PicturePicker.vue'

const props = defineProps({
  infobox: { type: Object, default: null }, // { title, rows } from findInfoboxes (null: a new one)
  title: { type: String, default: '' }, // the article's: the heading, unless another is given
  pictures: { type: Object, default: () => ({}) }, // library pictures by id
})
const emit = defineEmits(['save', 'remove', 'close', 'picture'])

let key = 0
const make = {
  property: () => ({ type: 'property', label: '', value: '' }),
  heading: () => ({ type: 'heading', text: '' }),
  text: () => ({ type: 'text', text: '' }),
}
const form = reactive({
  title: props.infobox?.title || '',
  rows: (props.infobox ? props.infobox.rows : [make.property(), make.property(), make.property()]).map((r) => ({
    ...r, key: ++key, ...(r.pictures && { pictures: r.pictures.map((p) => ({ ...p, caption: plainLinkText(p.caption) })) }),
  })),
})
const markdown = computed(() => infoboxMarkdown(form))
const original = markdown.value
const changed = computed(() => markdown.value !== original)
const preview = computed(() => renderArticle(markdown.value, { pictures: props.pictures, showMissing: true, title: props.title }))

const dialog = ref(null)
provide('floating-place', dialog)
onMounted(async () => {
  await nextTick()
  dialog.value?.showModal()
  if (!props.infobox) dialog.value?.querySelector('.row input')?.focus()
})

// --- rows

const PER_ROW = 4
async function add(row, after = form.rows.length - 1) {
  const added = { ...row, key: ++key }
  form.rows.splice(after + 1, 0, added)
  await nextTick()
  const el = dialog.value?.querySelector(`[data-row="${added.key}"]`)
  el?.querySelector('input, textarea')?.focus({ preventScroll: true })
  el?.scrollIntoView({ block: 'nearest' })
}
function move(i, by) {
  form.rows.splice(i + by, 0, ...form.rows.splice(i, 1))
  linking.value = null
}
function drop(i) {
  form.rows.splice(i, 1)
  linking.value = null
}
/** Enter goes on: from the label to its value, from the value to the next label. */
function onEnter(e, i) {
  const row = form.rows[i]
  if (e.target.tagName === 'INPUT') return e.target.closest('.row').querySelector('textarea').focus()
  const next = form.rows[i + 1]
  if (next?.type === 'property' && !next.label && !next.value) dialog.value.querySelector(`[data-row="${next.key}"] input`).focus()
  else if (row.label.trim() || row.value.trim()) add(make.property(), i)
}

// --- pictures
const picking = ref(null) // { row }: the row to add to; row null: a new one
function onPick(picture) {
  emit('picture', picture)
  const { row } = picking.value
  picking.value = null
  if (row) row.pictures.push({ id: picture.id, caption: '' })
  else add({ type: 'pictures', pictures: [{ id: picture.id, caption: '' }] })
}
function dropPicture(i, pi) {
  const { pictures } = form.rows[i]
  pictures.splice(pi, 1)
  if (!pictures.length) drop(i)
}

// --- links in values and text: Ctrl+K, “[[” or the button, as in the article's text
const linking = ref(null) // { row, field, from, to, text, href, kind }
function openLink(row, field, el) {
  let from = el.selectionStart
  let to = el.selectionEnd
  const start = row[field].lastIndexOf('\n', from - 1) + 1
  const link = linkAt(row[field].slice(start).split('\n')[0], from - start)
  if (link && !link.picture && to <= start + link.to) {
    linking.value = { row, field, from: start + link.from, to: start + link.to, text: link.text, href: link.href, kind: linkTarget(link.href).kind }
    return
  }
  const text = row[field].slice(from, to)
  linking.value = { row, field, from, to, text, href: '', kind: 'entry' }
}
function linkButton(row, field, e) {
  openLink(row, field, e.currentTarget.closest('.row').querySelector('textarea'))
}
function onInput(row, field, e) {
  const el = e.target
  if (e.data !== '[' || !el.value.slice(0, el.selectionStart).endsWith('[[')) return
  linking.value = { row, field, from: el.selectionStart - 2, to: el.selectionStart, text: '', href: '', kind: 'entry' }
}
async function closeLink(text) {
  const { row, field, from, to } = linking.value
  let cursor = to
  if (text !== undefined) {
    row[field] = row[field].slice(0, from) + text + row[field].slice(to)
    cursor = from + text.length
  }
  linking.value = null
  await nextTick()
  const el = dialog.value?.querySelector(`[data-row="${row.key}"] textarea`)
  el?.focus()
  el?.setSelectionRange(cursor, cursor)
}

// --- leaving

const leaving = ref(false) // asking whether to drop the changes
async function close() {
  if (!changed.value) return emit('close')
  leaving.value = true
  await nextTick()
  dialog.value?.querySelector('.leaving button')?.focus()
}
function save() {
  if (markdown.value) emit('save', markdown.value)
  else if (props.infobox) emit('remove')
  else emit('close')
}
function onKey(e) {
  e.stopPropagation() // the page behind saves the article with Ctrl+S
  const mod = e.ctrlKey || e.metaKey
  if (e.key === 'Escape' && !e.defaultPrevented) {
    e.preventDefault()
    if (leaving.value) leaving.value = false
    else close()
  } else if (mod && (e.key === 's' || e.key === 'Enter')) {
    e.preventDefault()
    save()
  }
}
const lineCount = (s) => Math.min(8, s.split('\n').length)
const TYPE_NAMES = { property: 'property', heading: 'subheading', text: 'text', pictures: 'pictures' }
</script>

<template>
  <dialog ref="dialog" class="infobox-editor" aria-labelledby="ib-heading" @cancel.prevent="close" @keydown="onKey">
    <div class="box">
      <header class="top">
        <h2 id="ib-heading" class="cds--type-heading-03">{{ infobox ? 'Edit infobox' : 'New infobox' }}</h2>
        <button type="button" class="cds--btn cds--btn--ghost cds--btn--icon-only" aria-label="Close" title="Close (Esc)" @click="close"><CdsIcon name="Close" /></button>
      </header>

      <div class="main">
        <div class="fields">
          <div>
            <label class="cds--label" for="ib-title">Heading</label>
            <input id="ib-title" v-model="form.title" class="cds--text-input" :placeholder="title || 'the article’s title'" autocomplete="off" spellcheck="false" />
          </div>

          <ol class="rows" aria-label="Rows">
            <li v-for="(row, i) in form.rows" :key="row.key" class="row" :class="`is-${row.type}`" :data-row="row.key">
              <div class="row-fields">
                <template v-if="row.type === 'property'">
                  <input v-model="row.label" class="cds--text-input" aria-label="Label" placeholder="Label" autocomplete="off" spellcheck="false" @keydown.enter.exact.prevent="onEnter($event, i)" />
                  <textarea
                    v-model="row.value" class="cds--text-area" :rows="lineCount(row.value)" aria-label="Value" placeholder="Value" spellcheck="false"
                    @input="onInput(row, 'value', $event)" @keydown.enter.exact.prevent="onEnter($event, i)" @keydown.ctrl.k.prevent="openLink(row, 'value', $event.target)" @keydown.meta.k.prevent="openLink(row, 'value', $event.target)"
                  ></textarea>
                </template>
                <input v-else-if="row.type === 'heading'" v-model="row.text" class="cds--text-input subheading" aria-label="Subheading" placeholder="Subheading" autocomplete="off" spellcheck="false" @keydown.enter.exact.prevent="add(make.property(), i)" />
                <textarea
                  v-else-if="row.type === 'text'" v-model="row.text" class="cds--text-area" :rows="lineCount(row.text)" aria-label="Text" placeholder="Text across the whole box" spellcheck="false"
                  @input="onInput(row, 'text', $event)" @keydown.ctrl.k.prevent="openLink(row, 'text', $event.target)" @keydown.meta.k.prevent="openLink(row, 'text', $event.target)"
                ></textarea>
                <ul v-else class="pictures">
                  <li v-for="(p, pi) in row.pictures" :key="pi">
                    <img v-if="pictures[p.id]" :src="pictures[p.id].thumb" alt="" />
                    <span v-else class="gone">Picture {{ p.id }} is not in the library.</span>
                    <input v-model="p.caption" class="cds--text-input cds--text-input--sm" aria-label="Caption" :placeholder="pictures[p.id]?.description || 'Caption'" autocomplete="off" spellcheck="false" />
                    <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :aria-label="`Remove ${pictures[p.id]?.title || 'picture'}`" title="Remove this picture" @click="dropPicture(i, pi)"><CdsIcon name="Close" /></button>
                  </li>
                  <li v-if="row.pictures.length < PER_ROW" class="beside">
                    <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="picking = { row }"><CdsIcon name="Add" />&nbsp;Picture beside {{ row.pictures.length > 1 ? 'these' : 'it' }}</button>
                  </li>
                </ul>
              </div>
              <div class="row-buttons">
                <button v-if="row.type === 'property' || row.type === 'text'" type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" aria-label="Link" title="Link to an entry, article or web page (Ctrl+K, or type [[)" @mousedown.prevent @click="linkButton(row, row.type === 'text' ? 'text' : 'value', $event)"><CdsIcon name="Link" /></button>
                <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" aria-label="Move up" title="Move up" :disabled="i === 0" @click="move(i, -1)"><CdsIcon name="ArrowUp" /></button>
                <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" aria-label="Move down" title="Move down" :disabled="i === form.rows.length - 1" @click="move(i, 1)"><CdsIcon name="ArrowDown" /></button>
                <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm cds--btn--icon-only" :aria-label="`Remove ${TYPE_NAMES[row.type]}`" :title="`Remove ${TYPE_NAMES[row.type]}`" @click="drop(i)"><CdsIcon name="TrashCan" /></button>
              </div>
              <LinkPopup
                v-if="linking?.row === row" class="row-link" :key="linking.from"
                :kind="linking.kind" :text="linking.text" :href="linking.href" :label="linking.href ? plainLinkText(linking.text) : ''"
                @insert="({ text, href }) => closeLink(linkMarkdown(text, href))" @remove="closeLink(plainLinkText(linking.text))" @close="closeLink()"
              />
            </li>
          </ol>
          <div class="adders" role="group" aria-label="Add a row">
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--sm" @click="add(make.property())"><CdsIcon name="Add" />&nbsp;Property</button>
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--sm" @click="add(make.heading())"><CdsIcon name="Add" />&nbsp;Subheading</button>
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--sm" @click="picking = { row: null }"><CdsIcon name="Add" />&nbsp;Picture</button>
            <button type="button" class="cds--btn cds--btn--tertiary cds--btn--sm" @click="add(make.text())"><CdsIcon name="Add" />&nbsp;Text</button>
          </div>
          <p class="hint">Enter goes to the next property, Shift+Enter to a new line. **Bold**, *italics*, H~2~O, x^2^ and links work everywhere. Empty rows are left out.</p>
        </div>

        <section class="preview" aria-label="Preview">
          <ArticleBody v-if="markdown" :article="preview" new-tab />
          <p v-else class="hint">The infobox appears here as you fill it in.</p>
        </section>
      </div>

      <footer class="bottom">
        <div v-if="leaving" class="leaving" role="alert">
          <span>Close without keeping your changes?</span>
          <button type="button" class="cds--btn cds--btn--danger cds--btn--md" @click="emit('close')">Discard changes</button>
          <button type="button" class="cds--btn cds--btn--secondary cds--btn--md" @click="leaving = false">Keep editing</button>
        </div>
        <template v-else>
          <button v-if="infobox" type="button" class="cds--btn cds--btn--danger--ghost cds--btn--md" @click="emit('remove')">Remove infobox</button>
          <button type="button" class="cds--btn cds--btn--secondary cds--btn--md push" @click="close">Cancel</button>
          <button type="button" class="cds--btn cds--btn--primary cds--btn--md" @click="save">{{ infobox ? 'Update' : 'Insert' }}</button>
        </template>
      </footer>
    </div>
  </dialog>
  <PicturePicker v-if="picking" @pick="onPick" @close="picking = null" />
</template>

<style scoped>
.infobox-editor {
  width: min(68rem, 96vw);
  max-height: 92dvh;
  padding: 0;
  border: 0;
  background: var(--cds-layer-01);
  color: var(--cds-text-primary);
  box-shadow: 0 2px 24px rgb(0 0 0 / 0.3);
}
.infobox-editor::backdrop {
  background: rgb(22 22 22 / 0.5);
}
.box {
  display: flex;
  flex-direction: column;
  max-height: 92dvh;
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 0.75rem 0.75rem 0.5rem 1.5rem;
}
.main {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 22rem;
  gap: 1.5rem;
  min-height: 0;
  padding: 0 1.5rem 1rem;
  overflow-y: auto;
}
.rows {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  margin: 1rem 0 0;
  padding: 0;
  list-style: none;
}
.row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 0.25rem;
  align-items: start;
}
.row-fields {
  display: flex;
  gap: 0.25rem;
  min-width: 0;
}
.row.is-property input {
  flex: 0 0 34%;
}
.row .cds--text-input,
.row .cds--text-area {
  min-width: 0;
  background: var(--cds-field-02, var(--cds-background));
}
#ib-title {
  background: var(--cds-field-02, var(--cds-background));
}
.row .cds--text-area {
  flex: 1;
  display: block;
  min-height: 2.5rem;
  padding: 0.6875rem 1rem 0.5rem;
  resize: vertical;
}
.subheading {
  font-weight: 600;
}
.row-buttons {
  display: flex;
  justify-content: flex-end;
  padding-top: 0.25rem;
}
.row-buttons .cds--btn {
  width: 2rem;
  min-width: 2rem;
  height: 2rem;
  min-height: 2rem;
  padding: 0;
  align-items: center;
  justify-content: center;
}
.row-link {
  grid-column: 1 / -1;
}
.pictures {
  flex: 1;
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin: 0;
  padding: 0.5rem;
  background: var(--cds-layer-accent-01);
  list-style: none;
}
.pictures li {
  position: relative;
  width: 9rem;
}
.pictures img,
.pictures .gone {
  display: block;
  width: 100%;
  height: 6rem;
  object-fit: contain;
  background: var(--cds-background);
}
.pictures .gone {
  padding: 0.5rem;
  font-size: 0.75rem;
  color: var(--cds-text-error);
}
.pictures li > .cds--btn--icon-only {
  position: absolute;
  top: 0;
  right: 0;
  width: 1.5rem;
  min-width: 1.5rem;
  height: 1.5rem;
  min-height: 1.5rem;
  padding: 0;
  align-items: center;
  justify-content: center;
  background: var(--cds-layer-01);
}
.pictures .beside {
  align-self: center;
  width: auto;
}
.adders {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  margin-top: 1rem;
}
.hint {
  margin-top: 0.75rem;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.preview {
  position: sticky;
  top: 0;
  align-self: start;
  min-width: 0;
  padding: 0 1rem 1rem;
  background: var(--cds-background);
}
.preview .hint {
  padding: 1rem 0 0;
}
.bottom {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0.5rem;
  padding: 0.75rem 1.5rem;
  border-top: 1px solid var(--cds-border-subtle-01);
}
.push {
  margin-left: auto;
}
.leaving {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.5rem;
  font-size: 0.875rem;
}
.leaving span {
  margin-right: 0.5rem;
}
@media (max-width: 58rem) {
  .main {
    grid-template-columns: minmax(0, 1fr);
  }
  .preview {
    position: static;
    align-self: stretch;
  }
}
@media (max-width: 40rem) {
  .main,
  .bottom {
    padding-inline: 1rem;
  }
  .row {
    grid-template-columns: minmax(0, 1fr);
    padding-bottom: 0.25rem;
    border-bottom: 1px solid var(--cds-border-subtle-01);
  }
  .row-buttons {
    padding-top: 0;
  }
}
</style>
