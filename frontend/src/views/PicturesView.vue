<script setup>
// The picture library: every picture the dictionary uses, with its credit (author, licence,
// source); import from Wikimedia Commons or upload, edit the details, replace the file, see where each is used.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { askConfirm } from '../lib/confirm.js'
import { toast } from '../lib/store.js'
import { superscript } from '../lib/format.js'
import { oderian, oderianCaption } from '../lib/settings.js'
import { sentenceText } from '../lib/sentence.js'
import { renderInline } from '../lib/markdown.js'
import { ACCEPT, LICENCES, importFromCommons, replacePicture, uploadPicture } from '../lib/pictures.js'
import AppIcon from '../components/AppIcon.vue'
import LoadError from '../components/LoadError.vue'
import PictureCredit from '../components/PictureCredit.vue'
import PictureViewer from '../components/PictureViewer.vue'

const route = useRoute()
const router = useRouter()
const PAGE = 60

const q = ref('')
const show = ref('all') // all | unused | no_licence
const items = ref([])
const count = ref(0)
const loading = ref(false)
const failed = ref(null) // { error, more }: what load() could not do
const editing = ref(null)
const draft = reactive({ title: '', description: '', translation: '', author: '', licence: '', licence_url: '', source_url: '', attribution_required: true })
const commonsUrl = ref('')
const busy = ref('')
const fileInput = ref(null)
const replaceInput = ref(null)
let replacing = null // the picture a new file is being chosen for
const viewing = ref(null)
const list = ref(null)

let seq = 0
async function load(more = false) {
  const mine = ++seq
  loading.value = true
  failed.value = null
  try {
    const page = await api.get('/pictures', {
      q: q.value.trim(), unused: show.value === 'unused', no_licence: show.value === 'no_licence',
      offset: more ? items.value.length : 0, limit: PAGE,
    })
    if (mine !== seq) return
    items.value = more ? items.value.concat(page.items) : page.items
    count.value = page.count
  } catch (e) {
    if (mine === seq) failed.value = { error: e, more }
  } finally {
    if (mine === seq) loading.value = false
  }
}
let debounce
watch(q, () => {
  clearTimeout(debounce)
  debounce = setTimeout(() => load(), 200)
})
watch(show, () => load())

onMounted(async () => {
  // /pictures?edit=12: from the editor's “edit details”
  const id = Number(route.query.edit)
  if (id) {
    try {
      const found = await api.get(`/pictures/${id}`)
      items.value = [found]
      count.value = 1
      startEdit(found)
      return
    } catch { /* gone: the list instead */ }
  }
  load()
})
function showAll() {
  router.replace({ query: {} })
  editing.value = null
  load()
}

function startEdit(p) {
  editing.value = p.id
  for (const k of Object.keys(draft)) draft[k] = p[k]
}
function chooseLicence(name) {
  draft.licence = name
  const preset = LICENCES.find((l) => l.name === name)
  if (preset && (!draft.licence_url || LICENCES.some((l) => l.url === draft.licence_url))) draft.licence_url = preset.url
}
async function save(p) {
  try {
    const saved = await api.put(`/pictures/${p.id}`, { ...draft })
    items.value = items.value.map((x) => (x.id === p.id ? saved : x))
    editing.value = null
    toast('Picture saved')
  } catch (e) {
    toast('Not saved', { kind: 'error', subtitle: e.message })
  }
}
const textsOf = (p) => [
  ...(p.pages || []).map((t) => ({ title: t.title, to: `/${t.slug}` })),
  ...(p.works || []).map((t) => ({ title: t.title, to: `/works/${t.slug}` })),
  ...(p.authors || []).map((t) => ({ title: t.title, to: `/authors/${t.slug}` })),
]
// “2 meanings and 1 encyclopedia article”, or '' when nothing shows it
function usedBy(p) {
  const n = p.uses.length
  const articles = p.articles?.length
  const culture = p.culture?.length
  const varieties = p.varieties?.length
  const texts = textsOf(p).length
  return [n && `${n} ${n === 1 ? 'meaning' : 'meanings'}`, articles && `${articles} encyclopedia ${articles === 1 ? 'article' : 'articles'}`, culture && `${culture} culture ${culture === 1 ? 'article' : 'articles'}`, varieties && `${varieties} ${varieties === 1 ? 'variety' : 'varieties'}`, texts && `${texts} ${texts === 1 ? 'page, work or author' : 'pages, works and authors'}`].filter(Boolean).join(' and ')
}
async function remove(p) {
  const used = usedBy(p)
  const ok = await askConfirm({
    label: 'Delete picture',
    title: `Delete “${p.title || 'this picture'}”?`,
    body: used ? `It is shown with ${used}, which will no longer have it.` : 'Nothing uses it.',
    confirmText: 'Delete',
    danger: true,
  })
  if (!ok) return
  try {
    await api.delete(`/pictures/${p.id}`)
    items.value = items.value.filter((x) => x.id !== p.id)
    count.value -= 1
    toast('Picture deleted')
  } catch (e) {
    toast('Not deleted', { kind: 'error', subtitle: e.message })
  }
}

function chooseReplacement(p) {
  replacing = p
  replaceInput.value.click()
}
async function replaceFile(e) {
  const file = e.target.files[0]
  e.target.value = ''
  const p = replacing
  if (!file || !p) return
  const used = usedBy(p)
  const ok = await askConfirm({
    label: 'Replace picture',
    title: `Replace “${p.title || 'this picture'}” with ${file.name}?`,
    body: `${used ? `It is shown with ${used}, which will show the new file.` : 'Nothing uses it yet.'} Its title, caption and credit stay as they are. The old file is deleted.`,
    confirmText: 'Replace',
    danger: true,
  })
  if (!ok) return
  busy.value = `Uploading ${file.name}…`
  try {
    const saved = await replacePicture(p.id, file)
    items.value = items.value.map((x) => (x.id === p.id ? saved : x))
    toast('Picture replaced')
  } catch (err) {
    toast('Not replaced', { kind: 'error', subtitle: err.message })
  } finally {
    busy.value = ''
  }
}

async function importCommons() {
  busy.value = 'Importing from Wikimedia Commons…'
  try {
    const result = await importFromCommons(commonsUrl.value)
    commonsUrl.value = ''
    toast(result.new ? `Imported “${result.picture.title}”` : 'That file is already in the library', { kind: result.new ? 'success' : 'info' })
    for (const w of result.warnings) toast('Check this picture', { kind: 'warning', subtitle: w })
    items.value = [result.picture, ...items.value.filter((x) => x.id !== result.picture.id)]
    if (result.new) count.value += 1
  } catch (e) {
    toast('Not imported', { kind: 'error', subtitle: e.message })
  } finally {
    busy.value = ''
  }
}
async function upload(e) {
  const files = [...e.target.files]
  e.target.value = ''
  for (const file of files) {
    busy.value = `Uploading ${file.name}…`
    try {
      const picture = await uploadPicture(file)
      items.value = [picture, ...items.value]
      count.value += 1
      startEdit(picture) // an upload has no credit yet
    } catch (err) {
      toast('Picture not added', { kind: 'error', subtitle: err.message })
    }
  }
  busy.value = ''
}

const forViewer = computed(() => items.value.map((p) => ({ ...p, caption: p.description ? oderianCaption(p.description, p.translation) : p.title, translation: p.description ? p.translation : '' })))
</script>

<template>
  <div class="page">
    <h1 class="title-1">Pictures</h1>
    <p class="lead">
      The pictures meanings are illustrated with, and where each comes from. A picture is added to a meaning in the editor;
      the same picture can illustrate several meanings.
    </p>

    <section class="add">
      <form class="commons" @submit.prevent="importCommons">
        <label class="label" for="lib-commons">Import from Wikimedia Commons</label>
        <div class="row">
          <input id="lib-commons" v-model="commonsUrl" class="input" placeholder="https://commons.wikimedia.org/wiki/File:…" autocomplete="off" />
          <button type="submit" class="btn btn-primary" :disabled="!commonsUrl.trim() || !!busy">Import</button>
        </div>
        <p class="hint">Paste a file page from Commons (or a Wikipedia picture's link). Its author, licence and source are filled in; the file is kept here, so visitors never contact Wikimedia.</p>
      </form>
      <div>
        <span class="label">Upload</span>
        <button type="button" class="btn btn-outline" :disabled="!!busy" @click="fileInput.click()"><AppIcon name="Image" />&nbsp;From your computer</button>
        <input ref="fileInput" type="file" :accept="ACCEPT" multiple hidden @change="upload" />
      </div>
    </section>
    <input ref="replaceInput" type="file" :accept="ACCEPT" hidden @change="replaceFile" />
    <p v-if="busy" class="busy" role="status">{{ busy }}</p>

    <section>
      <div class="tools">
        <input v-model="q" class="input filter-input" placeholder="Search by title, author, word or meaning…" aria-label="Search pictures" />
        <div class="show" role="radiogroup" aria-label="Show">
          <label v-for="o in [['all', 'All'], ['unused', 'Not used'], ['no_licence', 'No licence']]" :key="o[0]" class="option" :class="{ on: show === o[0] }">
            <input v-model="show" type="radio" :value="o[0]" class="visually-hidden" />{{ o[1] }}
          </label>
        </div>
        <span class="count">{{ count }} {{ count === 1 ? 'picture' : 'pictures' }}</span>
        <button v-if="route.query.edit" type="button" class="btn btn-sm" @click="showAll">Show all pictures</button>
      </div>

      <ul ref="list" class="list">
        <li v-for="(p, i) in items" :key="p.id" class="item">
          <button type="button" class="thumb" :title="'Open the picture'" @click="viewing = i">
            <img :src="p.thumb" :width="p.thumb_width" :height="p.thumb_height" alt="" loading="lazy" />
          </button>

          <form v-if="editing === p.id" class="edit" @submit.prevent="save(p)" @keydown.esc="editing = null">
            <label class="label" :for="`pt-${p.id}`">Title</label>
            <input :id="`pt-${p.id}`" v-model="draft.title" class="input" maxlength="300" placeholder="What it shows, to find it again" />
            <label class="label" :for="`pd-${p.id}`">Description <span class="muted">(the caption, unless a meaning gives its own; **bold**, *italics*, H~2~O, x^2^)</span></label>
            <textarea :id="`pd-${p.id}`" v-model="draft.description" class="input" rows="2" maxlength="1000" placeholder="e.g. raudas **abāl**"></textarea>
            <label class="label" :for="`pr-${p.id}`">Translation <span class="muted">(shown under the caption)</span></label>
            <input :id="`pr-${p.id}`" v-model="draft.translation" class="input" maxlength="1000" placeholder="e.g. red **apple**" />
            <div class="two">
              <div>
                <label class="label" :for="`pa-${p.id}`">Author</label>
                <input :id="`pa-${p.id}`" v-model="draft.author" class="input" maxlength="500" placeholder="e.g. Jane Doe" />
              </div>
              <div>
                <label class="label" :for="`pl-${p.id}`">Licence</label>
                <input :id="`pl-${p.id}`" v-model="draft.licence" class="input" maxlength="100" :list="`licences-${p.id}`" placeholder="e.g. CC BY-SA 4.0" @change="chooseLicence(draft.licence)" />
                <datalist :id="`licences-${p.id}`"><option v-for="l in LICENCES" :key="l.name" :value="l.name" /></datalist>
              </div>
            </div>
            <div class="two">
              <div>
                <label class="label" :for="`pu-${p.id}`">Licence link</label>
                <input :id="`pu-${p.id}`" v-model="draft.licence_url" type="url" class="input" maxlength="500" placeholder="https://creativecommons.org/…" />
              </div>
              <div>
                <label class="label" :for="`ps-${p.id}`">Source</label>
                <input :id="`ps-${p.id}`" v-model="draft.source_url" type="url" class="input" maxlength="500" placeholder="https://… where it comes from" />
              </div>
            </div>
            <label class="check"><input v-model="draft.attribution_required" type="checkbox" /> The licence asks for the author to be credited</label>
            <div class="buttons">
              <button type="submit" class="btn btn-primary btn-sm">Save</button>
              <button type="button" class="btn btn-sm" @click="editing = null">Cancel</button>
              <button type="button" class="btn btn-sm replace" :disabled="!!busy" @click="chooseReplacement(p)"><AppIcon name="Upload" />&nbsp;Replace file…</button>
            </div>
          </form>

          <div v-else class="info">
            <p class="title">{{ p.title || 'Untitled' }}</p>
            <!-- eslint-disable vue/no-v-html -- sanitised: bold and italics only -->
            <p v-if="p.description" class="desc" v-html="renderInline(oderianCaption(p.description, p.translation))"></p>
            <p v-if="p.translation" class="desc translation" v-html="renderInline(p.translation)"></p>
            <!-- eslint-enable vue/no-v-html -->
            <p class="credit"><PictureCredit :picture="p" warn /></p>
            <p class="uses">
              <template v-if="p.uses.length">
                Shown with
                <template v-for="(u, ui) in p.uses" :key="ui">
                  <RouterLink :to="{ name: 'entry', params: { id: u.entry_id } }" :title="sentenceText(u.meaning)">{{ oderian(u.headword) }}<sup v-if="u.homonym">{{ superscript(u.homonym) }}</sup></RouterLink><span class="muted"> ‘{{ u.meaning }}’</span>{{ ui < p.uses.length - 1 ? ', ' : '' }}
                </template>
              </template>
              <span v-if="p.articles?.length" class="in-articles">
                In the encyclopedia:
                <template v-for="(a, ai) in p.articles" :key="a.slug"><RouterLink :to="{ name: 'wiki-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink>{{ ai < p.articles.length - 1 ? ', ' : '' }}</template>
              </span>
              <span v-if="p.culture?.length" class="in-articles">
                On Culture:
                <template v-for="(a, ai) in p.culture" :key="a.slug"><RouterLink :to="{ name: 'culture-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink>{{ ai < p.culture.length - 1 ? ', ' : '' }}</template>
              </span>
              <span v-if="p.varieties?.length" class="in-articles">
                About varieties:
                <template v-for="(v, vi) in p.varieties" :key="v.slug"><RouterLink :to="{ name: 'variety', params: { slug: v.slug } }">{{ v.title }}</RouterLink>{{ vi < p.varieties.length - 1 ? ', ' : '' }}</template>
              </span>
              <span v-if="textsOf(p).length" class="in-articles">
                Pages, works and authors:
                <template v-for="(t, ti) in textsOf(p)" :key="t.to"><RouterLink :to="t.to">{{ t.title }}</RouterLink>{{ ti < textsOf(p).length - 1 ? ', ' : '' }}</template>
              </span>
              <span v-if="!p.uses.length && !p.articles?.length && !p.culture?.length && !p.varieties?.length && !textsOf(p).length" class="muted">Not used anywhere.</span>
            </p>
          </div>

          <div v-if="editing !== p.id" class="actions">
            <button type="button" class="btn btn-sm btn-icon" :title="`Edit “${p.title || 'picture'}”`" @click="startEdit(p)"><AppIcon name="Edit" /></button>
            <button type="button" class="btn btn-sm btn-icon" :title="`Replace the file of “${p.title || 'picture'}”`" :disabled="!!busy" @click="chooseReplacement(p)"><AppIcon name="Upload" /></button>
            <button type="button" class="btn btn-sm btn-icon" :title="`Delete “${p.title || 'picture'}”`" @click="remove(p)"><AppIcon name="TrashCan" /></button>
          </div>
        </li>
      </ul>
      <LoadError v-if="failed" :error="failed.error" @retry="load(failed.more)" />
      <p v-else-if="!loading && !items.length" class="none">{{ q || show !== 'all' ? 'No pictures match.' : 'No pictures yet: import one from Wikimedia Commons or upload one above.' }}</p>
      <button v-if="items.length < count && !route.query.edit" type="button" class="btn btn-sm" :disabled="loading" @click="load(true)">Show more</button>
    </section>

    <PictureViewer v-if="viewing !== null" :pictures="forViewer" :start="viewing" :thumb="(i) => list.children[i]?.querySelector('.thumb')" @close="viewing = null" />
  </div>
</template>

<style scoped>
.page {
  max-width: 64rem;
  margin: 0 auto;
  padding: 2rem 1.5rem 4rem;
}
.lead {
  margin: 0.5rem 0 1.5rem;
  color: var(--color-ink-soft);
}
.add {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 2rem;
  align-items: start;
  padding: 1.25rem 1.5rem;
  border-radius: var(--radius-panel);
  background: var(--color-surface);
  margin-bottom: 0.5rem;
}
.add .label {
  display: block;
}
.row {
  display: flex;
  gap: 0.5rem;
}
.hint,
.muted {
  color: var(--color-ink-soft);
  font-size: 0.75rem;
}
.hint {
  margin-top: 0.375rem;
}
.busy {
  font-size: 0.875rem;
  color: var(--color-ink-soft);
  margin-bottom: 0.5rem;
}
section + section {
  margin-top: 2rem;
}
.tools {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.75rem;
  margin-bottom: 0.75rem;
}
.filter-input {
  max-width: 22rem;
}
.show {
  display: flex;
  gap: 0.25rem;
}
.option {
  padding: 0.25rem 0.75rem;
  border-radius: 1rem;
  background: var(--color-fill);
  font-size: 0.875rem;
  cursor: pointer;
}
.option.on {
  background: var(--color-accent);
  color: var(--color-on-accent);
}
.option:focus-within {
  outline: 2px solid var(--color-focus);
}
.count {
  margin-left: auto;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
}

.item {
  display: grid;
  grid-template-columns: 8rem 1fr auto;
  gap: 1rem;
  padding: 0.75rem 0;
  border-top: 1px solid var(--color-line);
}
.thumb {
  display: grid;
  place-items: center;
  width: 8rem;
  height: 6rem;
  border-radius: 1rem;
  background: var(--color-surface);
  cursor: zoom-in;
}
.thumb {
  overflow: hidden;
}
.thumb img {
  max-width: 8rem;
  max-height: 6rem;
  width: auto;
  height: auto;
}
.info p + p {
  margin-top: 0.25rem;
}
.title {
  font-weight: 600;
}
.desc {
  font-size: 0.875rem;
  color: var(--color-ink-soft);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.desc.translation {
  font-size: 0.75rem;
  color: var(--color-ink-faint);
}
.credit,
.uses {
  font-size: 0.75rem;
}
.uses sup {
  font-size: 0.6em;
}
.actions {
  display: flex;
  align-items: flex-start;
}
.edit {
  display: grid;
  gap: 0.375rem;
  grid-column: 2 / 4;
}
.two {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 0.75rem;
}
.check {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  font-size: 0.875rem;
  margin-top: 0.25rem;
}
.buttons {
  display: flex;
  gap: 0.5rem;
  margin-top: 0.5rem;
}
.replace {
  margin-left: auto;
}
.none {
  color: var(--color-ink-soft);
  padding: 1rem 0;
}
@media (max-width: 640px) {
  .add {
    grid-template-columns: 1fr;
  }
  .item {
    grid-template-columns: 5rem 1fr;
  }
  .thumb {
    width: 5rem;
    height: 4rem;
  }
  .thumb img {
    max-width: 5rem;
    max-height: 4rem;
  }
  .actions {
    grid-column: 2;
  }
  .edit {
    grid-column: 1 / -1;
  }
  .two {
    grid-template-columns: 1fr;
  }
}
</style>
