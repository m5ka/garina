<script setup>
// The Markdown editor for articles, pages and works: CodeMirror with a toolbar, and popups at the cursor for
// links to dictionary entries, articles and web pages, and for pictures of the library. They open
// from the toolbar, with Ctrl+K, by typing “[[”, or from the note shown at an existing one. An
// infobox (lib/infobox.js) and a table (lib/table.js) are edited in forms of their own.
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from 'vue'
import { EditorSelection, EditorState } from '@codemirror/state'
import { Decoration, EditorView, ViewPlugin, drawSelection, keymap, placeholder as placeholderText } from '@codemirror/view'
import { defaultKeymap, history, historyKeymap } from '@codemirror/commands'
import { HighlightStyle, syntaxHighlighting } from '@codemirror/language'
import { markdown, markdownLanguage } from '@codemirror/lang-markdown'
import { tags as t } from '@lezer/highlight'
import { api } from '../lib/api.js'
import { toast } from '../lib/store.js'
import { superscript } from '../lib/format.js'
import { findInfoboxes } from '../lib/infobox.js'
import { linkAt, linkMarkdown, linkTarget, pictureId, pictureMarkdown, plainLinkText } from '../lib/mdlink.js'
import { imageFiles, uploadPicture } from '../lib/pictures.js'
import { sentenceText } from '../lib/sentence.js'
import { findTables } from '../lib/tableGrid.js'
import AppIcon from './AppIcon.vue'
import InfoboxEditor from './InfoboxEditor.vue'
import LinkPopup from './LinkPopup.vue'
import PicturePopup from './PicturePopup.vue'
import PicturePicker from './PicturePicker.vue'
import TableEditor from './TableEditor.vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  pictures: { type: Object, default: () => ({}) }, // library pictures by id, for those in the text
  title: { type: String, default: '' }, // the article's
  label: { type: String, default: 'Text' },
  placeholder: { type: String, default: '' },
})
// picture: one was added from the library or uploaded; cursor: it moved, or the text got the focus
const emit = defineEmits(['update:modelValue', 'picture', 'cursor'])

const tools = ref(null)
const wrap = ref(null)
const host = ref(null)
const view = shallowRef(null)
const popup = ref(null) // { type: 'link' | 'picture', from, to, … } being written or changed
const note = ref(null) // the link or picture at the cursor (as from linkAt, with document positions)
const at = ref({ left: 0, top: 0 }) // where the popup or note stands, in the wrapper
const picking = ref(false)
const boxing = ref(null) // the infobox being edited: { from, to, title, rows } (from === to: a new one)
const tabling = ref(null) // the table being edited: { from, to, markdown } (markdown '': a new one)

const highlight = HighlightStyle.define([
  { tag: t.heading1, fontSize: '1.375em', fontWeight: '600' },
  { tag: t.heading2, fontSize: '1.25em', fontWeight: '600' },
  { tag: [t.heading3, t.heading4, t.heading5, t.heading6], fontSize: '1.1em', fontWeight: '600' },
  { tag: t.strong, fontWeight: '600' },
  { tag: t.emphasis, fontStyle: 'italic' },
  { tag: t.strikethrough, textDecoration: 'line-through' },
  { tag: t.link, color: 'var(--color-link)' },
  { tag: t.url, color: 'var(--color-ink-faint)' },
  { tag: t.monospace, fontFamily: 'var(--font-data)' },
  { tag: t.quote, color: 'var(--color-ink-soft)' },
  { tag: [t.processingInstruction, t.contentSeparator], color: 'var(--color-ink-faint)' },
])

// the lines of an infobox stand on a ground of their own
const boxLine = Decoration.line({ class: 'cm-infobox' })
function boxLines({ doc }) {
  const out = []
  for (const { from, to } of findInfoboxes(doc.toString())) {
    for (let n = doc.lineAt(from).number; n <= doc.lineAt(to).number; n++) out.push(boxLine.range(doc.line(n).from))
  }
  return Decoration.set(out)
}
const boxGround = ViewPlugin.define((v) => ({
  decorations: boxLines(v.state),
  update(u) { if (u.docChanged) this.decorations = boxLines(u.state) },
}), { decorations: (plugin) => plugin.decorations })

onMounted(() => {
  view.value = new EditorView({
    parent: host.value,
    state: EditorState.create({
      doc: props.modelValue,
      extensions: [
        history(),
        drawSelection(), // the selection stays visible while a popup has the focus
        EditorView.lineWrapping,
        keymap.of([
          { key: 'Mod-b', run: () => (surround('**'), true) },
          { key: 'Mod-i', run: () => (surround('*'), true) },
          { key: 'Mod-k', run: () => (openLink(), true), preventDefault: true },
          ...defaultKeymap, ...historyKeymap,
        ]),
        markdown({ base: markdownLanguage, completeHTMLTags: false }),
        syntaxHighlighting(highlight),
        boxGround,
        placeholderText(props.placeholder),
        EditorView.contentAttributes.of({ 'aria-label': props.label, spellcheck: 'false' }),
        EditorView.inputHandler.of(onInput),
        EditorView.domEventHandlers({ paste: onFiles, drop: onFiles, blur: onBlur }),
        EditorView.updateListener.of((u) => {
          if (u.docChanged) emit('update:modelValue', u.state.doc.toString())
          if (u.docChanged || u.selectionSet || u.focusChanged) requestAnimationFrame(updateNote)
          if (!u.docChanged && (u.selectionSet || u.focusChanged)) emit('cursor')
        }),
      ],
    }),
  })
  document.addEventListener('pointerdown', onOutside, true)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onOutside, true)
  view.value?.destroy()
  view.value = null
})
watch(() => props.modelValue, (text) => {
  const v = view.value
  if (v && text !== v.state.doc.toString()) v.dispatch({ changes: { from: 0, to: v.state.doc.length, insert: text } })
})
/** Where things are on the screen, for the preview to follow; null while the text is not shown.
 * → { text, seen: { top, bottom } of all the text and of what is seen of it, cursor: its height or
 * null, lineTop: (line, from 0) => its height } */
function measure() {
  const v = view.value
  if (!v || !host.value.offsetParent) return null
  const { top, bottom } = host.value.getBoundingClientRect()
  const seen = { top: Math.max(top, tools.value.getBoundingClientRect().bottom), bottom: Math.min(bottom, window.innerHeight) }
  if (seen.bottom <= seen.top) return null
  const { doc, selection } = v.state
  const c = v.hasFocus && v.coordsAtPos(selection.main.head)
  const cursor = c ? (c.top + c.bottom) / 2 : null
  return {
    text: { top, bottom },
    seen,
    cursor: cursor >= seen.top && cursor <= seen.bottom ? cursor : null,
    lineTop: (n) => v.documentTop + v.lineBlockAt(doc.line(Math.min(n + 1, doc.lines)).from).top,
  }
}
defineExpose({ focus: () => view.value?.focus(), measure })

// --- formatting

function surround(mark, close = mark) {
  const v = view.value
  const n = mark.length
  const m = close.length
  v.dispatch(v.state.changeByRange((range) => {
    const doc = v.state.doc
    const has = doc.sliceString(range.from - n, range.from) === mark && doc.sliceString(range.to, range.to + m) === close
      // “*” is also the edge of “**”, “~” of “~~”
      && (n > 1 || doc.sliceString(range.from - 2, range.from) !== mark.repeat(2) || doc.sliceString(range.from - 3, range.from) === mark.repeat(3))
    if (has) {
      return {
        changes: [{ from: range.from - n, to: range.from }, { from: range.to, to: range.to + m }],
        range: EditorSelection.range(range.from - n, range.to - n),
      }
    }
    return {
      changes: [{ from: range.from, insert: mark }, { from: range.to, insert: close }],
      range: EditorSelection.range(range.from + n, range.to + n),
    }
  }))
  v.focus()
}

/** Subscript (~) or superscript (^); its marks take no spaces, so words with spaces get the tag. */
function script(mark, tag) {
  const { state } = view.value
  if (state.selection.ranges.some((r) => /\s/.test(state.sliceDoc(r.from, r.to)))) surround(`<${tag}>`, `</${tag}>`)
  else surround(mark)
}

const LINES = {
  h2: { has: /^## /, mark: () => '## ' },
  h3: { has: /^### /, mark: () => '### ' },
  ul: { has: /^[-*+] /, mark: () => '- ' },
  ol: { has: /^\d+[.)] /, mark: (i) => `${i + 1}. ` },
  quote: { has: /^>:? ?/, mark: () => '> ' },
}
const ANY_MARK = /^(#{1,6} +|[-*+] |\d+[.)] |>:? ?)/
/** Make the selected lines headings, a list or a quotation; if they all are already, undo that. */
function lines(kind) {
  const v = view.value
  const { from, to } = v.state.selection.main
  const picked = []
  for (let n = v.state.doc.lineAt(from).number; n <= v.state.doc.lineAt(to).number; n++) picked.push(v.state.doc.line(n))
  const filled = picked.length > 1 ? picked.filter((l) => l.text.trim()) : picked
  const off = filled.length > 0 && filled.every((l) => LINES[kind].has.test(l.text))
  const changes = filled.map((l, i) => ({
    from: l.from, to: l.from + (ANY_MARK.exec(l.text)?.[0].length || 0), insert: off ? '' : LINES[kind].mark(i),
  }))
  const set = v.state.changes(changes)
  v.dispatch({ changes: set, selection: { anchor: set.mapPos(from, 1), head: set.mapPos(to, 1) } })
  v.focus()
}

// --- the note and the popups at the cursor

function atPosition(pos, width) {
  const v = view.value
  const box = wrap.value?.getBoundingClientRect()
  const c = v?.coordsAtPos(pos)
  if (!box || !c) return at.value
  return { left: Math.max(0, Math.min(c.left - box.left, box.width - width)), top: c.bottom - box.top + 6 }
}

function found() {
  const { main } = view.value.state.selection
  const line = view.value.state.doc.lineAt(main.from)
  const link = linkAt(line.text, main.from - line.from)
  if (!link || main.to > line.from + link.to) return null
  return { ...link, from: line.from + link.from, to: line.from + link.to }
}
/** The infobox whose first line the cursor is on. */
function boxOpening() {
  const { state } = view.value
  const line = state.doc.lineAt(state.selection.main.head)
  if (!line.text.startsWith(':::')) return null
  const box = findInfoboxes(state.doc.toString()).find((b) => b.from === line.from)
  return box ? { box: true, from: box.from, to: box.to } : null
}
/** The table the cursor is in. */
function tableHere() {
  const { state } = view.value
  const { head } = state.selection.main
  if (!state.doc.lineAt(head).text.includes('|')) return null
  const text = state.doc.toString()
  const table = findTables(text).find((t) => t.from <= head && head <= t.to)
  return table ? { table: true, ...table, markdown: text.slice(table.from, table.to) } : null
}
function updateNote() {
  if (!view.value || popup.value) return
  const link = view.value.hasFocus ? found() || boxOpening() || tableHere() : null
  note.value = link
  if (!link) return
  at.value = atPosition(link.from, 320)
  if (link.table) { // below the table, so as not to cover it
    const end = view.value.coordsAtPos(link.to) || view.value.coordsAtPos(view.value.state.selection.main.head)
    if (end) at.value = { left: 16, top: end.bottom - wrap.value.getBoundingClientRect().top + 6 }
  }
}
function onBlur(e) {
  if (!wrap.value?.contains(e.relatedTarget)) note.value = null
}

// what existing links lead to, by address
const names = reactive({})
async function nameOf(href) {
  const target = linkTarget(href)
  if (target.kind === 'web' || href in names) return
  names[href] = ''
  try {
    if (target.kind === 'entry') {
      const e = await api.get(`/entries/${target.id}`)
      const gloss = e.parts_of_speech[0]?.glosses[0]
      names[href] = `${e.headword}${superscript(e.homonym)}${gloss ? ` ‘${sentenceText(gloss.text)}’` : ''}`
    } else {
      names[href] = (await api.get(`/${target.section}/articles/${target.slug}`)).title
    }
  } catch (e) {
    if (e.status === 404) names[href] = target.kind === 'entry' ? 'an entry that does not exist' : 'an article that does not exist yet'
    else delete names[href]
  }
}
watch(() => note.value?.href, (href) => { if (href && !note.value.picture) nameOf(href) })
const noteText = computed(() => {
  const n = note.value
  if (!n) return ''
  if (n.box) return 'Infobox'
  if (n.table) return 'Table'
  if (n.picture) return props.pictures[pictureId(n.href)]?.title || 'Picture'
  return names[n.href] || n.href
})

async function show(next) {
  note.value = null
  popup.value = next
  at.value = atPosition(next.from, Math.min(384, wrap.value.clientWidth))
  await nextTick()
  wrap.value?.querySelector('.md-popup')?.scrollIntoView({ block: 'nearest' })
}
function openLink(kind = 'entry') {
  const existing = found()
  if (existing?.picture) return openPicture(existing)
  if (existing) return show({ type: 'link', ...existing, kind: linkTarget(existing.href).kind })
  const { main } = view.value.state.selection
  show({ type: 'link', from: main.from, to: main.to, kind, text: view.value.state.sliceDoc(main.from, main.to), href: '' })
}
function openPicture(link) {
  show({ type: 'picture', ...link, id: pictureId(link.href) })
}
function edit() {
  if (note.value.box) openInfobox()
  else if (note.value.table) openTable()
  else if (note.value.picture) openPicture(note.value)
  else openLink()
}
function close() {
  popup.value = null
  view.value?.focus()
}
function onOutside(e) {
  if (!popup.value || e.target.closest?.('.md-popup, [data-floating-layer]')) return
  popup.value = null
}
/** Write over what the popup is about, and put the cursor after it. */
function replace(text) {
  const { from, to } = popup.value
  popup.value = null
  view.value.dispatch({ changes: { from, to, insert: text }, selection: { anchor: from + text.length }, scrollIntoView: true, userEvent: 'input' })
  view.value.focus()
}
function insertLink({ text, href }) {
  replace(linkMarkdown(text, href))
}
function unlink() {
  replace(plainLinkText(popup.value.text))
}

// typing “[[” opens the link popup; what is chosen takes the brackets' place
function onInput(v, from, to, text) {
  if (text === '[' && from === to && v.state.sliceDoc(from - 1, from) === '[' && v.state.sliceDoc(from - 2, from - 1) !== '\\') {
    setTimeout(() => show({ type: 'link', from: from - 1, to: from + 1, kind: 'entry', text: '', href: '' }))
  }
  return false
}

// --- the infobox

/** Edit the infobox at the cursor, else the article's first, else begin one at the top. */
function openInfobox() {
  const { state } = view.value
  const { head } = state.selection.main
  const all = findInfoboxes(state.doc.toString())
  note.value = null
  boxing.value = all.find((b) => b.from <= head && head <= b.to) || all[0] || { from: 0, to: 0 }
}
function writeInfobox(text) {
  const { from, to } = boxing.value
  const { doc } = view.value.state
  const isNew = from === to
  let end = to
  // a new one keeps an empty line below it; one removed takes that along
  if (isNew && doc.length) text += '\n\n'
  else if (!text) while (end < doc.length && doc.sliceString(end, end + 1) === '\n') end++
  view.value.dispatch({ changes: { from, to: end, insert: text }, selection: { anchor: from + text.length }, scrollIntoView: true, userEvent: 'input' })
  closeInfobox()
}
async function closeInfobox() {
  boxing.value = null
  await nextTick() // the text cannot have the focus before the form is gone
  view.value?.focus()
}

/** Where a new block goes: below the paragraph at a position, with empty lines around it. */
function placeBelow(pos) {
  const { doc } = view.value.state
  let line = doc.lineAt(pos)
  while (line.text.trim() && line.number < doc.lines && doc.line(line.number + 1).text.trim()) line = doc.line(line.number + 1)
  return {
    at: line.to,
    above: line.text.trim() ? '\n\n' : line.number > 1 && doc.line(line.number - 1).text.trim() ? '\n' : '',
    below: line.number < doc.lines && doc.line(line.number + 1).text.trim() ? '\n' : '',
  }
}

// --- glosses

const SAMPLE = { text: 'kar esti catti', gloss: 'here be-3S sentence-NOM' }
/** Add a sample gloss (lib/interlinear.js) to write over; its first line is selected. */
function insertGloss() {
  const v = view.value
  const { at: from, above, below } = placeBelow(v.state.selection.main.head)
  const start = from + above.length + 2 // after “> ”
  v.dispatch({
    changes: { from, insert: `${above}> ${SAMPLE.text}\n>: ${SAMPLE.gloss}${below}` },
    selection: { anchor: start, head: start + SAMPLE.text.length }, scrollIntoView: true, userEvent: 'input',
  })
  v.focus()
}

// --- tables

/** Edit the table at the cursor, else begin one. */
function openTable() {
  const { head } = view.value.state.selection.main
  const table = tableHere()
  note.value = null
  tabling.value = table || { from: head, to: head, markdown: '' }
}
/** A changed table takes its own place, a new one that below the paragraph at the cursor. */
function writeTable(text) {
  const { doc } = view.value.state
  let { from, to } = tabling.value
  let above = ''
  let below = ''
  if (!tabling.value.markdown) {
    const place = placeBelow(from)
    above = place.above
    below = place.below
    from = to = place.at
  } else if (!text) while (to < doc.length && doc.sliceString(to, to + 1) === '\n') to++ // removed
  view.value.dispatch({
    changes: { from, to, insert: above + text + below },
    selection: { anchor: from + above.length + text.length }, scrollIntoView: true, userEvent: 'input',
  })
  closeTable()
}
async function closeTable() {
  tabling.value = null
  await nextTick()
  view.value?.focus()
}

// --- pictures

/** Put a picture on a line of its own, before the paragraph at the cursor. */
function insertPicture(picture, { edit: thenEdit = true } = {}) {
  emit('picture', picture)
  const v = view.value
  const line = v.state.doc.lineAt(v.state.selection.main.from)
  const text = pictureMarkdown(picture.id)
  const before = line.number > 1 && v.state.doc.line(line.number - 1).text.trim() ? '\n' : ''
  v.dispatch({
    changes: { from: line.from, insert: before + text + (line.text.trim() ? '\n\n' : '') },
    selection: { anchor: line.from + before.length + text.length }, scrollIntoView: true, userEvent: 'input',
  })
  if (thenEdit) nextTick(() => { const link = found(); if (link) openPicture(link) })
}
function onPick(picture) {
  picking.value = false
  insertPicture(picture)
}
function onFiles(e) {
  const files = imageFiles(e.clipboardData || e.dataTransfer)
  if (!files.length) return false
  e.preventDefault()
  upload(files)
  return true
}
const uploading = ref(false)
async function upload(files) {
  uploading.value = true
  for (const file of files) {
    try {
      const picture = await uploadPicture(file)
      if (view.value) insertPicture(picture, { edit: files.length === 1 })
    } catch (err) {
      toast('Picture not added', { kind: 'error', subtitle: err.message })
    }
  }
  uploading.value = false
}

const mod = /Mac|iPhone|iPad/.test(navigator.platform) ? '⌘' : 'Ctrl+'
const TOOLS = [
  { text: 'H2', title: 'Heading', run: () => lines('h2') },
  { text: 'H3', title: 'Smaller heading', run: () => lines('h3') },
  { icon: 'TextBold', title: `Bold (${mod}B)`, run: () => surround('**') },
  { icon: 'TextItalic', title: `Italics (${mod}I)`, run: () => surround('*') },
  { icon: 'TextSubscript', title: 'Subscript (H~2~O)', run: () => script('~', 'sub') },
  { icon: 'TextSuperscript', title: 'Superscript (x^2^)', run: () => script('^', 'sup') },
  { icon: 'ListBulleted', title: 'List', run: () => lines('ul') },
  { icon: 'ListNumbered', title: 'Numbered list', run: () => lines('ol') },
  { icon: 'Quotes', title: 'Quotation', run: () => lines('quote') },
]
const INSERTS = [
  { icon: 'Book', text: 'Dictionary entry', title: `Link to a dictionary entry (${mod}K, or type [[)`, run: () => openLink('entry') },
  { icon: 'Document', text: 'Article', title: 'Link to another article', run: () => openLink('article') },
  { icon: 'Link', text: 'Web page', title: 'Link to a web page', run: () => openLink('web') },
  { icon: 'Image', text: 'Picture', title: 'Add a picture from the library, or a new one', run: () => { picking.value = true } },
  { icon: 'WholeWord', text: 'Gloss', title: 'Add a sentence with a gloss under its words', run: insertGloss },
  { icon: 'Grid', text: 'Table', title: 'Add a table, or edit the one at the cursor', run: openTable },
  { icon: 'Table', text: 'Infobox', title: 'Add an infobox, or edit the one there is', run: openInfobox },
]
</script>

<template>
  <div class="md-editor">
    <div ref="tools" class="tools" role="toolbar" aria-label="Formatting">
      <!-- the text keeps its focus and selection while a tool is clicked -->
      <button v-for="b in TOOLS" :key="b.title" type="button" class="tool" :title="b.title" :aria-label="b.title" @pointerdown.prevent @mousedown.prevent @click="b.run()">
        <AppIcon v-if="b.icon" :name="b.icon" /><strong v-else>{{ b.text }}</strong>
      </button>
      <span class="gap" aria-hidden="true"></span>
      <button v-for="b in INSERTS" :key="b.title" type="button" class="tool named" :title="b.title" @pointerdown.prevent @mousedown.prevent @click="b.run()">
        <AppIcon :name="b.icon" /><span>{{ b.text }}</span>
      </button>
      <span v-if="uploading" class="uploading" role="status">Uploading…</span>
      <slot name="tools" />
    </div>
    <div ref="wrap" class="wrap">
      <div ref="host" class="host"></div>
      <div v-if="note && !popup" class="note" :style="{ left: `${at.left}px`, top: `${at.top}px` }">
        <AppIcon :name="note.box ? 'Table' : note.table ? 'Grid' : note.picture ? 'Image' : { entry: 'Book', article: 'Document', web: 'Link' }[linkTarget(note.href).kind]" />
        <span class="note-text">{{ noteText }}</span>
        <button type="button" @mousedown.prevent @click="edit">Edit</button>
      </div>
      <div v-if="popup" class="popup-place" :style="{ left: `${at.left}px`, top: `${at.top}px` }">
        <LinkPopup
          v-if="popup.type === 'link'" :key="`${popup.from}-${popup.kind}`"
          :kind="popup.kind" :text="popup.text" :href="popup.href" :label="names[popup.href] || ''"
          @insert="insertLink" @remove="unlink" @close="close"
        />
        <PicturePopup
          v-else :picture="pictures[popup.id] || null" :caption="popup.text" :position="popup.title"
          @update="({ caption, position }) => replace(pictureMarkdown(popup.id, caption, position))" @remove="replace('')" @close="close"
        />
      </div>
    </div>
    <PicturePicker v-if="picking" @pick="onPick" @close="picking = false" />
    <InfoboxEditor
      v-if="boxing" :infobox="boxing.rows ? boxing : null" :title="title" :pictures="pictures"
      @save="writeInfobox" @remove="writeInfobox('')" @close="closeInfobox" @picture="(p) => emit('picture', p)"
    />
    <TableEditor
      v-if="tabling" :markdown="tabling.markdown" :pictures="pictures"
      @save="writeTable" @remove="writeTable('')" @close="closeTable"
    />
  </div>
</template>

<style>
.md-editor {
  &:has(.cm-focused) { outline: 3px solid var(--color-focus); outline-offset: -1px; }
  border: 1px solid var(--color-line-strong);
  border-radius: var(--radius-panel);
  background: var(--color-field);

  .tools {
    position: sticky;
    top: var(--md-tools-top, var(--spacing-header));
    z-index: 6;
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    padding: 0.375rem 0.5rem;
    border-radius: var(--radius-panel) var(--radius-panel) 0 0;
    background: var(--color-surface);
  }
  .tool {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 0.375rem;
    min-width: 2rem;
    height: 2rem;
    padding: 0 0.5rem;
    border: 0;
    border-radius: 1rem;
    background: none;
    color: var(--color-ink);
    font: inherit;
    font-size: 0.8125rem;
    cursor: pointer;
  }
  .tool:hover { background: var(--color-hover); }
  .tool:focus-visible { outline-offset: -2px; }
  .gap { width: 1px; height: 1.25rem; margin: 0 0.25rem; background: var(--color-line); }
  .uploading { padding: 0 0.5rem; font-size: 0.75rem; color: var(--color-ink-soft); }

  .wrap { position: relative; }
  .cm-editor { min-height: 26rem; }
  .cm-editor.cm-focused { outline: 0; }
  .cm-scroller { font-family: inherit; line-height: 1.65; min-height: 26rem; }
  .cm-content { padding: 0.75rem 0; font-size: 1rem; caret-color: var(--color-ink); }
  .cm-line { padding: 0 1rem; }
  .cm-infobox { background: var(--color-fill); }
  .cm-cursor { border-left-color: var(--color-ink); }
  .cm-placeholder { color: var(--color-ink-faint); }
  .cm-editor .cm-scroller .cm-selectionLayer .cm-selectionBackground { background: var(--color-selected); }

  .note {
    position: absolute;
    z-index: 5;
    display: flex;
    align-items: center;
    gap: 0.5rem;
    max-width: 20rem;
    padding: 0.125rem 0.25rem 0.125rem 0.625rem;
    border-radius: var(--radius-control);
    background: var(--color-raised);
    box-shadow: var(--shadow-float);
    font-size: 0.8125rem;
  }
  .note svg { flex: none; }
  .note-text { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .note button {
    padding: 0.25rem 0.5rem;
    border: 0;
    background: none;
    color: var(--color-link);
    font: inherit;
    cursor: pointer;
  }
  .note button:hover { background: var(--color-hover); }
  .popup-place { position: absolute; z-index: 7; width: min(24rem, 100%); }
}
.md-popup {
  display: flex;
  flex-direction: column;
  gap: 0.75rem;
  padding: 0.75rem 1rem 1rem;
  scroll-margin: 12rem 0 1rem;
  border-radius: var(--radius-panel);
  background: var(--color-raised);
  box-shadow: var(--shadow-float);
  font-size: 0.875rem;
  --dd-bg: var(--color-field);

  .kinds { display: flex; flex-wrap: wrap; gap: 0.25rem; }
  .kinds label { padding: 0.25rem 0.625rem; border-radius: 1rem; background: var(--color-fill); font-size: 0.8125rem; cursor: pointer; }
  .kinds label.on { background: var(--color-ink); color: var(--color-page); }
  .kinds label:focus-within { outline: 2px solid var(--color-focus); outline-offset: 1px; }
  .problem { color: var(--color-danger); }
  .popup-hint { margin-top: 0.25rem; font-size: 0.75rem; color: var(--color-ink-faint); }
  .popup-buttons { display: flex; flex-wrap: wrap; align-items: center; gap: 0.25rem; }
  .open { display: inline-flex; align-items: center; gap: 0.25rem; font-size: 0.8125rem; }
  .open svg { width: 0.75rem; height: 0.75rem; }
  .popup-buttons .open { margin-left: auto; }
  .picture-row { display: flex; gap: 0.75rem; align-items: center; }
  .picture-row img { width: 5rem; height: 4rem; object-fit: cover; }
  .picture-row div { display: flex; flex-direction: column; gap: 0.25rem; min-width: 0; }
}
@media (max-width: 640px) {
  .md-editor .tool.named span { display: none; }
}
</style>
