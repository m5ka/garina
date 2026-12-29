<script setup>
// The form for a table: its cells to type in, tools to join them, make them headings and align them,
// a menu for each row and column, and a preview. Emits `save` with its Markdown. What is done to the
// table is in lib/tableGrid.js; each change makes a new grid, and the earlier ones are kept to undo it.
import { computed, nextTick, onMounted, provide, ref, shallowRef } from 'vue'
import { renderArticle } from '../lib/markdown.js'
import { linkAt, linkMarkdown, linkTarget, plainLinkText } from '../lib/mdlink.js'
import { NEW_TABLE } from '../lib/table.js'
import {
  clearRange, emptyGrid, fillCells, inRange, insertColumn, insertRow, isEmpty, mergeAt, mergeRange, mergesHold, moveColumn, moveRow,
  rangeBetween, readCells, readTable, removeColumn, removeRow, setAlign, setHeading, setText, splitRange, writeCells, writeTable,
} from '../lib/tableGrid.js'
import ActionMenu from './ActionMenu.vue'
import ArticleBody from './ArticleBody.vue'
import AppIcon from './AppIcon.vue'
import LinkPopup from './LinkPopup.vue'

const props = defineProps({
  markdown: { type: String, default: '' }, // the table ('': a new one)
  pictures: { type: Object, default: () => ({}) }, // library pictures by id
})
const emit = defineEmits(['save', 'remove', 'close'])

const existing = props.markdown ? readTable(props.markdown) : null
const grid = shallowRef(existing || emptyGrid(3, 3))
const written = computed(() => writeTable(grid.value))
const original = written.value
const changed = computed(() => written.value !== original)
const holds = computed(() => mergesHold(grid.value))
const preview = computed(() => renderArticle(written.value, { pictures: props.pictures, showMissing: true }))

const dialog = ref(null)
provide('floating-place', dialog)
onMounted(async () => {
  await nextTick()
  dialog.value?.showModal()
  focusCell(0, 0)
})

// --- changes, and undoing them

const past = shallowRef([])
const future = shallowRef([])
let typing = '' // the cell being typed in: that is one change
function change(next, cell = '') {
  if (!next || next === grid.value) return
  if (!cell || cell !== typing) past.value = [...past.value.slice(-199), grid.value]
  typing = cell
  future.value = []
  grid.value = next
  linking.value = null
}
function step(from, to) {
  if (!from.value.length) return
  to.value = [...to.value, grid.value]
  grid.value = from.value.at(-1)
  from.value = from.value.slice(0, -1)
  typing = ''
  linking.value = null
  focusCell(head.value.r, head.value.c)
}
const undo = () => step(past, future)
const redo = () => step(future, past)

// --- the cells chosen: from the one where it began to the one with the cursor

const anchor = ref({ r: 0, c: 0 })
const head = ref({ r: 0, c: 0 })
const chosen = computed(() => rangeBetween(grid.value, anchor.value, head.value))
const covered = (r, c) => { const m = mergeAt(grid.value, r, c); return m && (m.r !== r || m.c !== c) }
const several = computed(() => {
  const { r, c, h, w } = chosen.value
  const m = mergeAt(grid.value, r, c)
  return h * w > 1 && !(m && m.h === h && m.w === w)
})
const cells = computed(() => grid.value.rows.map((row, r) => row.map((cell, c) => {
  const m = mergeAt(grid.value, r, c)
  return { ...cell, r, c, h: m?.h || 1, w: m?.w || 1 }
}).filter(({ c }) => !covered(r, c))))

function choose(r, c) {
  anchor.value = head.value = { r, c }
}
/** Put the cursor in a cell, or in the one it is part of. */
async function focusCell(r, c, { select = false } = {}) {
  r = Math.min(r, grid.value.rows.length - 1)
  c = Math.min(c, grid.value.aligns.length - 1)
  const m = mergeAt(grid.value, r, c)
  choose(m?.r ?? r, m?.c ?? c)
  await nextTick()
  const el = field(head.value.r, head.value.c)
  el?.focus()
  if (select) el?.select()
}
const field = (r, c) => dialog.value?.querySelector(`[data-cell="${r}-${c}"]`)
function onFocus(r, c) {
  if (inRange(chosen.value, r, c)) return // (also when the window has the focus again)
  typing = ''
  choose(r, c)
}
function extend(r, c) {
  head.value = { r, c }
}

let dragging = false
function onDown(e, r, c) {
  if (e.button) return
  if (e.shiftKey) {
    e.preventDefault()
    extend(r, c)
    return
  }
  dragging = e.pointerType === 'mouse'
  typing = ''
  choose(r, c)
}
function onOver(e, r, c) {
  if (!(e.buttons & 1)) dragging = false
  if (dragging && (several.value || !inRange(chosen.value, r, c))) extend(r, c)
}

// --- the tools

const heading = computed(() => {
  const { r, c, h, w } = chosen.value
  // the first row's are headings anyway
  const list = grid.value.rows.slice(Math.max(1, r), r + h).flatMap((row) => row.slice(c, c + w))
  return { on: r === 0 && h === 1 || list.every((cell) => cell.heading), fixed: r === 0 && h === 1 }
})
const joined = computed(() => grid.value.merges.some((m) => inRange(m, chosen.value.r, chosen.value.c)) && !several.value)
function join() {
  const { r, c } = chosen.value
  if (joined.value) change(splitRange(grid.value, chosen.value))
  else if (several.value) change(mergeRange(grid.value, chosen.value))
  focusCell(r, c)
}
function toggleHeading() {
  change(setHeading(grid.value, chosen.value, !heading.value.on))
}
const ALIGNS = [['left', 'AlignLeft', 'Align left'], ['center', 'AlignCenter', 'Centre'], ['right', 'AlignRight', 'Align right']]
const aligned = (align) => grid.value.aligns.slice(chosen.value.c, chosen.value.c + chosen.value.w).every((a) => a === align)
function align(value) {
  change(setAlign(grid.value, chosen.value, aligned(value) ? null : value))
}

function rowItems(r) {
  const g = grid.value
  const all = { r, c: 0, h: 1, w: g.aligns.length }
  const isHeading = g.rows[r].every((cell, c) => cell.heading || covered(r, c))
  const go = (next, to) => () => { change(next); focusCell(to, head.value.c) }
  const up = moveRow(g, r, -1)
  const down = moveRow(g, r, 1)
  return [
    { label: 'Add row above', icon: 'Add', run: go(insertRow(g, r), r) },
    { label: 'Add row below', icon: 'Add', run: go(insertRow(g, r + 1), r + 1) },
    { label: 'Move up', icon: 'ArrowUp', disabled: !up, run: go(up, r - 1) },
    { label: 'Move down', icon: 'ArrowDown', disabled: !down, run: go(down, r + 1) },
    ...(r ? [{ label: isHeading ? 'Make ordinary cells' : 'Make headings', icon: 'Heading', run: go(setHeading(g, all, !isHeading), r) }] : []),
    { label: 'Remove row', icon: 'TrashCan', danger: true, disabled: g.rows.length === 1, run: go(removeRow(g, r), r) },
  ]
}
function columnItems(c) {
  const g = grid.value
  const all = { r: 0, c, h: g.rows.length, w: 1 }
  const isHeading = g.rows.every((row, r) => row[c].heading || covered(r, c))
  const go = (next, to) => () => { change(next); focusCell(head.value.r, to) }
  const left = moveColumn(g, c, -1)
  const right = moveColumn(g, c, 1)
  return [
    { label: 'Add column left', icon: 'Add', run: go(insertColumn(g, c), c) },
    { label: 'Add column right', icon: 'Add', run: go(insertColumn(g, c + 1), c + 1) },
    { label: 'Move left', icon: 'ArrowLeft', disabled: !left, run: go(left, c - 1) },
    { label: 'Move right', icon: 'ArrowRight', disabled: !right, run: go(right, c + 1) },
    ...(g.rows.length > 1 ? [{ label: isHeading ? 'Make ordinary cells' : 'Make headings', icon: 'Heading', run: go(setHeading(g, all, !isHeading), c) }] : []),
    { label: 'Remove column', icon: 'TrashCan', danger: true, disabled: g.aligns.length === 1, run: go(removeColumn(g, c), c) },
  ]
}
function addRow() {
  const at = grid.value.rows.length
  change(insertRow(grid.value, at))
  focusCell(at, 0)
}
function addColumn() {
  const at = grid.value.aligns.length
  change(insertColumn(grid.value, at))
  focusCell(0, at)
}
function useDeclension() {
  change(readTable(NEW_TABLE))
  focusCell(2, 1)
}

// --- keys

function onCellKey(e, cell) {
  if (e.isComposing) return
  const el = e.target
  const mod = e.ctrlKey || e.metaKey
  const { r, c, h, w } = cell
  const { rows, aligns } = grid.value
  const does = (run) => { e.preventDefault(); run() }

  if (mod && !e.altKey && e.key.toLowerCase() === 'k') return does(() => openLink())
  if (several.value && !mod && (e.key === 'Delete' || e.key === 'Backspace')) return does(() => change(clearRange(grid.value, chosen.value)))
  if (mod || e.altKey) return

  if (e.key === 'Tab') {
    const list = cells.value.flat()
    const to = list[list.findIndex((o) => o.r === r && o.c === c) + (e.shiftKey ? -1 : 1)]
    if (to) does(() => focusCell(to.r, to.c, { select: true }))
    else if (!e.shiftKey) does(addRow)
    return // (from the first cell back to the tools)
  }
  if (e.key === 'Enter' && !e.shiftKey) {
    return does(() => {
      if (r + h < rows.length) return focusCell(r + h, c, { select: true })
      change(insertRow(grid.value, rows.length))
      focusCell(rows.length, c)
    })
  }

  const by = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] }[e.key]
  if (!by) return
  // an arrow key leaves a cell only where there is no more text that way
  const { selectionStart: from, selectionEnd: to, value } = el
  const out = {
    ArrowUp: !value.slice(0, from).includes('\n'), ArrowDown: !value.slice(to).includes('\n'),
    ArrowLeft: to === 0, ArrowRight: from === value.length,
  }[e.key]
  if (!out && !(e.shiftKey && several.value)) return
  if (e.shiftKey) {
    const next = { r: head.value.r + by[0], c: head.value.c + by[1] }
    // over the whole of a merged cell
    const m = mergeAt(grid.value, head.value.r, head.value.c)
    if (m && by[0]) next.r = by[0] > 0 ? m.r + m.h : m.r - 1
    if (m && by[1]) next.c = by[1] > 0 ? m.c + m.w : m.c - 1
    if (next.r >= 0 && next.c >= 0 && next.r < rows.length && next.c < aligns.length) does(() => extend(next.r, next.c))
    return
  }
  const next = [by[0] > 0 ? r + h : r + by[0], by[1] > 0 ? c + w : c + by[1]]
  if (next[0] >= 0 && next[1] >= 0 && next[0] < rows.length && next[1] < aligns.length) does(() => focusCell(...next))
}

function onInput(e, { r, c }) {
  choose(r, c)
  change(setText(grid.value, r, c, e.target.value), `${r}-${c}`)
  // “[[” opens the link popup, as in the article's text
  const at = e.target.selectionStart
  if (e.data === '[' && e.target.value.slice(0, at).endsWith('[[')) linking.value = { r, c, from: at - 2, to: at, text: '', href: '', kind: 'entry' }
}

// --- copying and pasting cells, also from and to a spreadsheet

function onCopy(e) {
  if (!several.value) return
  e.preventDefault()
  e.clipboardData.setData('text/plain', writeCells(grid.value, chosen.value))
  if (e.type === 'cut') change(clearRange(grid.value, chosen.value))
}
function onPaste(e) {
  const text = e.clipboardData.getData('text/plain')
  if (!text.trim()) return
  const { r, c } = chosen.value
  const table = readTable(text)
  // lines without tabs may be a column of a spreadsheet, or only a text with several lines
  const isCells = /\t/.test(text) || (/\n./.test(text) && /<table[\s>]/i.test(e.clipboardData.getData('text/html')))
  if (table && isEmpty(grid.value)) {
    e.preventDefault()
    change(table)
    focusCell(0, 0)
  } else if (table || isCells || several.value) {
    e.preventDefault()
    const texts = table ? table.rows.map((row) => row.map((cell) => cell.text)) : isCells ? readCells(text) : [[text.trim()]]
    change(fillCells(grid.value, r, c, texts))
    focusCell(r, c)
  }
}

// --- links, as in the article's text

const linking = shallowRef(null) // { r, c, from, to, text, href, kind }
function openLink() {
  const { r, c } = chosen.value
  const el = field(r, c)
  if (!el) return
  const { value, selectionStart: from, selectionEnd: to } = el
  const start = value.lastIndexOf('\n', from - 1) + 1
  const link = linkAt(value.slice(start).split('\n')[0], from - start)
  linking.value = link && !link.picture && to <= start + link.to
    ? { r, c, from: start + link.from, to: start + link.to, text: link.text, href: link.href, kind: linkTarget(link.href).kind }
    : { r, c, from, to, text: value.slice(from, to), href: '', kind: 'entry' }
  nextTick(() => dialog.value?.querySelector('.cell-link')?.scrollIntoView({ block: 'nearest' }))
}
async function closeLink(text) {
  const { r, c, from, to } = linking.value
  const old = grid.value.rows[r][c].text
  linking.value = null
  if (text !== undefined) change(setText(grid.value, r, c, old.slice(0, from) + text + old.slice(to)))
  await focusCell(r, c)
  const cursor = text === undefined ? to : from + text.length
  field(r, c)?.setSelectionRange(cursor, cursor)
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
  if (isEmpty(grid.value)) emit(existing ? 'remove' : 'close')
  else if (existing && !changed.value) emit('close')
  else emit('save', written.value)
}
function onKey(e) {
  e.stopPropagation() // the page behind saves the article with Ctrl+S
  const mod = (e.ctrlKey || e.metaKey) && !e.altKey
  const key = e.key.toLowerCase()
  if (e.key === 'Escape' && !e.defaultPrevented) {
    e.preventDefault()
    if (leaving.value) leaving.value = false
    else close()
  } else if (mod && (key === 's' || key === 'enter')) {
    e.preventDefault()
    save()
  } else if (mod && (key === 'z' || key === 'y') && !e.target.closest('.cell-link')) {
    e.preventDefault()
    if (key === 'y' || e.shiftKey) redo()
    else undo()
  }
}
const lineCount = (s) => s.split('\n').length
</script>

<template>
  <dialog ref="dialog" class="table-editor" aria-labelledby="te-heading" @cancel.prevent="close" @keydown="onKey">
    <div class="box">
      <header class="top">
        <h2 id="te-heading" class="title-2">{{ existing ? 'Edit table' : 'New table' }}</h2>
        <button type="button" class="btn btn-icon" aria-label="Close" title="Close (Esc)" @click="close"><AppIcon name="Close" /></button>
      </header>

      <!-- the cell keeps its focus while a tool is clicked -->
      <div class="table-tools" role="toolbar" aria-label="Table" @mousedown.prevent>
        <button type="button" class="btn btn-sm" :class="{ on: joined }" :disabled="!joined && !several" title="Join the chosen cells into one, or split a joined one. Choose several by dragging, Shift+click or Shift+arrows" @click="join">
          <AppIcon :name="joined ? 'CellsSplit' : 'CellsMerge'" />{{ joined ? 'Split' : 'Join' }}
        </button>
        <button type="button" class="btn btn-sm" :class="{ on: heading.on }" :aria-pressed="heading.on" :disabled="heading.fixed" :title="heading.fixed ? 'The first row is always headings' : 'Make the chosen cells headings'" @click="toggleHeading">
          <AppIcon name="Heading" />Heading
        </button>
        <button type="button" class="btn btn-sm" title="Link to an entry, article or web page (Ctrl+K, or type [[)" @click="openLink"><AppIcon name="Link" />Link</button>
        <span class="gap" aria-hidden="true"></span>
        <button v-for="[value, icon, name] in ALIGNS" :key="value" type="button" class="btn btn-sm btn-icon" :class="{ on: aligned(value) }" :aria-pressed="aligned(value)" :aria-label="`${name} (whole column)`" :title="`${name} (whole column)`" @click="align(value)"><AppIcon :name="icon" /></button>
        <span class="gap" aria-hidden="true"></span>
        <button type="button" class="btn btn-sm btn-icon" aria-label="Undo" title="Undo (Ctrl+Z)" :disabled="!past.length" @click="undo"><AppIcon name="Undo" /></button>
        <button type="button" class="btn btn-sm btn-icon" aria-label="Redo" title="Redo (Ctrl+Shift+Z)" :disabled="!future.length" @click="redo"><AppIcon name="Redo" /></button>
        <button v-if="!existing && isEmpty(grid)" type="button" class="btn btn-sm push" title="Begin with cases, numbers and genders to fill in" @click="useDeclension">Start with a declension</button>
      </div>

      <div class="main">
        <div class="sheet">
          <table :class="{ several }" @copy="onCopy" @cut="onCopy" @paste="onPaste">
            <thead>
              <tr>
                <td></td>
                <td v-for="(_, c) in grid.aligns" :key="c" class="handle" :class="{ on: c >= chosen.c && c < chosen.c + chosen.w }"><ActionMenu :label="`Column ${c + 1}`" :items="columnItems(c)" /></td>
                <td class="handle"><button type="button" class="btn btn-sm btn-icon" aria-label="Add a column" title="Add a column" @click="addColumn"><AppIcon name="Add" /></button></td>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, r) in cells" :key="r">
                <td class="handle" :class="{ on: r >= chosen.r && r < chosen.r + chosen.h }"><ActionMenu :label="`Row ${r + 1}`" :items="rowItems(r)" /></td>
                <td
                  v-for="cell in row" :key="cell.c" class="cell" :colspan="cell.w" :rowspan="cell.h"
                  :class="{ heading: cell.heading, chosen: inRange(chosen, cell.r, cell.c) }"
                  @pointerdown="onDown($event, cell.r, cell.c)" @pointerover="onOver($event, cell.r, cell.c)" @click.self="field(cell.r, cell.c)?.focus()"
                >
                  <textarea
                    :data-cell="`${cell.r}-${cell.c}`" :value="cell.text" :rows="lineCount(cell.text)" :aria-label="`Row ${cell.r + 1}, column ${cell.c + 1}${cell.heading ? ', heading' : ''}`"
                    :style="{ textAlign: grid.aligns[cell.c] || undefined }" autocomplete="off" spellcheck="false"
                    @focus="onFocus(cell.r, cell.c)" @input="onInput($event, cell)" @keydown="onCellKey($event, cell)"
                  ></textarea>
                </td>
              </tr>
            </tbody>
            <tfoot>
              <tr><td class="handle"><button type="button" class="btn btn-sm btn-icon" aria-label="Add a row" title="Add a row" @click="addRow"><AppIcon name="Add" /></button></td></tr>
            </tfoot>
          </table>
        </div>
        <p v-if="!holds" class="problem" role="alert">A joined cell reaches from the heading rows into the rows below, and will come apart. Split it, or make the other cells of its lower rows headings.</p>
        <LinkPopup
          v-if="linking" :key="`${linking.r}-${linking.c}-${linking.from}`" class="cell-link"
          :kind="linking.kind" :text="linking.text" :href="linking.href" :label="linking.href ? plainLinkText(linking.text) : ''"
          @insert="({ text, href }) => closeLink(linkMarkdown(text, href))" @remove="closeLink(plainLinkText(linking.text))" @close="closeLink()"
        />
        <p class="hint">Tab and Enter go to the next cell, Shift+Enter to a new line. Drag, Shift+click or Shift+arrows choose several cells. Cells from a spreadsheet can be pasted. **Bold**, *italics*, H~2~O, x^2^ and links work everywhere. A first row left empty is not shown.</p>

        <section v-if="!isEmpty(grid)" class="preview" aria-label="Preview">
          <ArticleBody :article="preview" new-tab />
        </section>
      </div>

      <footer class="bottom">
        <div v-if="leaving" class="leaving" role="alert">
          <span>Close without keeping your changes?</span>
          <button type="button" class="btn btn-primary btn-danger" @click="emit('close')">Discard changes</button>
          <button type="button" class="btn btn-secondary" @click="leaving = false">Keep editing</button>
        </div>
        <template v-else>
          <button v-if="existing" type="button" class="btn btn-danger" @click="emit('remove')">Remove table</button>
          <button type="button" class="btn btn-secondary push" @click="close">Cancel</button>
          <button type="button" class="btn btn-primary" @click="save">{{ existing ? 'Update' : 'Insert' }}</button>
        </template>
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
.table-editor {
  margin: auto;
  width: min(68rem, 96vw);
  max-height: 92dvh;
  overflow: hidden;
  border-radius: 2rem;
  background: var(--color-raised);
  color: var(--color-ink);
  box-shadow: var(--shadow-float);
}
.table-editor::backdrop {
  background: var(--color-scrim);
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
.table-tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.125rem;
  padding: 0 1.25rem 0.5rem;
}
.table-tools .btn:not(:disabled) {
  --btn-text: var(--color-ink);
}
.table-tools .btn.on {
  --btn-fill: var(--color-selected);
}
.gap {
  width: 1px;
  height: 1.25rem;
  margin: 0 0.375rem;
  background: var(--color-line);
}
.main {
  min-height: 0;
  padding: 0 1.5rem 1rem;
  overflow-y: auto;
}
.sheet {
  overflow-x: auto;
}
table {
  border-collapse: collapse;
  font-size: 0.9375rem;
}
tr {
  border: 0;
}
.handle {
  text-align: center;
  vertical-align: middle;
  color: var(--color-ink-faint);
}
.handle.on {
  background: var(--color-hover);
}
.handle .btn {
  width: 2rem;
}
.cell {
  height: 1px; /* so that the field can be as high as the row */
  min-width: 7rem;
  padding: 0;
  border: 1px solid var(--color-line-strong);
  background: var(--color-field);
  cursor: text;
}
.cell.heading {
  background: var(--color-surface);
  font-weight: 600;
}
.several .cell.chosen {
  background: var(--color-selected-strong);
}
.cell textarea {
  display: block;
  width: 100%;
  min-width: 7rem;
  max-width: 24rem;
  height: 100%;
  min-height: 2.25rem;
  padding: 0.375rem 0.625rem;
  field-sizing: content;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  line-height: 1.45;
  resize: none;
}
.cell[colspan]:not([colspan='1']) textarea {
  max-width: none;
}
.cell textarea:focus {
  outline: 2px solid var(--color-focus);
  outline-offset: -2px;
}
.several textarea::selection {
  background: transparent;
}
.problem {
  margin-top: 0.75rem;
  color: var(--color-danger);
  font-size: 0.875rem;
}
.cell-link {
  max-width: 24rem;
  margin-top: 0.75rem;
}
.hint {
  margin-top: 0.75rem;
  color: var(--color-ink-faint);
  font-size: 0.75rem;
}
.preview {
  margin-top: 1rem;
  padding: 1rem;
  border-radius: var(--radius-panel);
  background: var(--color-page);
}
.bottom {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 0.5rem;
  padding: 0.75rem 1.5rem 1.25rem;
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
@media (max-width: 40rem) {
  .main,
  .bottom {
    padding-inline: 1rem;
  }
}
</style>
