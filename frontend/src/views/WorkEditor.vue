<script setup>
// Adding or changing a work: what it is, its text in Markdown, its PDF.
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { setTitle } from '../lib/title.js'
import { slugify } from '../lib/slug.js'
import { useTextForm } from '../lib/textForm.js'
import { KINDS, MEDIA, STATUSES, fileSize, uploadPdf } from '../lib/works.js'
import AppIcon from '../components/AppIcon.vue'
import DocumentEditor from '../components/DocumentEditor.vue'
import MarkdownEditor from '../components/MarkdownEditor.vue'

const route = useRoute()
const router = useRouter()
const CREDITS = ['author', 'translator'] // by name; the server makes a page for someone new
const FIELDS = ['title', 'slug', 'summary', 'medium', 'original_title', 'preface', 'body']

// (leaving for the work's page changes the route before the editor is gone: the text stays the same)
const slug = ref(route.name === 'works-edit' ? String(route.params.slug) : '')
const address = (f) => slugify(f.slug) || slugify(f.title)
const text = useTextForm({
  what: 'work',
  source: () => (slug.value ? `/works/${encodeURIComponent(slug.value)}` : null),
  create: '/works',
  read: (w) => ({
    ...Object.fromEntries(FIELDS.map((k) => [k, w?.[k] || ''])),
    ...Object.fromEntries(CREDITS.map((k) => [k, w?.[k]?.title || ''])),
    kind: w?.kind || 'translation', status: w?.status || 'in_progress', document: w?.document || null,
  }),
  write: (f) => ({
    ...Object.fromEntries([...FIELDS, ...CREDITS].map((k) => [k, f[k].trim()])),
    kind: f.kind, status: f.status, document: f.document?.id ?? null,
    ...(f.kind === 'translation' ? {} : { original_title: '', translator: '' }),
  }),
  check: (f) => (!f.title.trim() ? 'The work needs a title.'
    : !address(f) ? 'Give the work an address: its title has no letters from a to z to make one from.'
      : uploading.value ? 'Wait until the PDF is uploaded.' : ''),
  loadedAs: (w) => setTitle(w ? `Edit ${w.title}` : 'New work', 'Works'),
  saved: (w) => router.push({ name: 'works-item', params: { slug: w.slug } }),
})
const view = computed(() => (slug.value ? { name: 'works-item', params: { slug: slug.value } } : { name: 'works' }))

const used = ref([])
const people = ref([])
onMounted(async () => {
  api.get('/authors').then((found) => { people.value = found.map((a) => a.title) }).catch(() => {})
  used.value = (await api.get('/works').catch(() => [])).map((w) => w.medium).filter(Boolean)
})
const media = computed(() => [...new Set([...used.value, ...MEDIA])].sort((a, b) => a.localeCompare(b)))

const newPerson = (name) => `There is no page about ${name} yet: saving adds one.`

// --- the PDF: uploaded at once, but the work only has it once it is saved
const fileInput = ref(null)
const uploading = ref(false)
const fileError = ref('')
async function addPdf(file) {
  if (!file || uploading.value) return
  fileError.value = ''
  uploading.value = true
  try {
    text.form.document = await uploadPdf(file)
  } catch (e) {
    fileError.value = e.message
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}

// --- what is seldom needed is out of the way until it is
const addressing = ref(false)
const slugInput = ref(null)
async function changeAddress() {
  addressing.value = true
  await nextTick()
  slugInput.value?.focus()
}
const prefacing = ref(false)
const prefaceBox = ref(null)
watch(() => text.form?.preface, (now) => { if (now) prefacing.value = true }) // it stays when emptied
async function addPreface() {
  prefacing.value = true
  await nextTick()
  prefaceBox.value?.querySelector('.cm-content')?.focus()
}

async function remove() {
  if (await text.remove(`It will be gone from the site${text.loaded.document ? ', with its PDF' : ''}.`)) router.push({ name: 'works' })
}
</script>

<template>
  <DocumentEditor :text="text" :heading="slug ? 'Edit work' : 'New work'" :view="view" label="Text of the work" :can-delete="Boolean(slug)" @delete="remove">
    <template #crumb>
      <RouterLink :to="{ name: 'works' }">Works</RouterLink><template v-if="text.loaded"> / <RouterLink :to="view">{{ text.loaded.title }}</RouterLink></template>
    </template>
    <div class="full">
      <input id="k-title" v-model="text.form.title" class="input title-input" maxlength="200" autocomplete="off" spellcheck="false" placeholder="Title" aria-label="Title" />
      <div class="address">
        <template v-if="addressing || (text.form.title.trim() && !address(text.form))">
          <label for="k-slug">/works/</label>
          <input id="k-slug" ref="slugInput" v-model="text.form.slug" @change="text.form.slug = slugify(text.form.slug)" class="input input-sm" :placeholder="slugify(text.form.title)" autocomplete="off" spellcheck="false" aria-label="Address" />
        </template>
        <template v-else>
          <span>/works/{{ address(text.form) || '…' }}</span>
          <button type="button" class="linklike" @click="changeAddress">Change address</button>
        </template>
        <span v-if="slug && address(text.form) !== slug" class="warn">Links to the old address will stop working.</span>
      </div>
    </div>

    <div class="full about">
      <div class="facts">
        <div class="fact">
          <label for="k-kind">Kind</label>
          <AppDropdown id="k-kind" v-model="text.form.kind" :options="KINDS" size="sm" />
        </div>
        <div class="fact">
          <label for="k-medium">Media type</label>
          <AppCombobox id="k-medium" v-model="text.form.medium" :options="media" size="sm" placeholder="Poem, Literature…" />
        </div>
        <div class="fact">
          <label for="k-status">Status</label>
          <AppDropdown id="k-status" v-model="text.form.status" :options="STATUSES" size="sm" />
        </div>
        <div v-if="text.form.kind === 'translation'" class="fact">
          <label for="k-original">Original title</label>
          <input id="k-original" v-model="text.form.original_title" class="input input-sm" maxlength="200" autocomplete="off" spellcheck="false" />
        </div>
        <div class="fact">
          <label for="k-author">Author</label>
          <AppCombobox id="k-author" v-model="text.form.author" :options="people" :new-hint="newPerson" size="sm" />
        </div>
        <div v-if="text.form.kind === 'translation'" class="fact">
          <label for="k-translator">Translator</label>
          <AppCombobox id="k-translator" v-model="text.form.translator" :options="people" :new-hint="newPerson" size="sm" />
        </div>
        <div class="fact wide">
          <label for="k-summary">Introduction</label>
          <input id="k-summary" v-model="text.form.summary" class="input input-sm" maxlength="500" autocomplete="off" placeholder="A sentence or two, for the list of works" />
        </div>
        <div class="fact wide" @dragover.prevent @drop.prevent="addPdf($event.dataTransfer.files[0])">
          <span id="k-pdf">PDF</span>
          <div class="pdf" role="group" aria-labelledby="k-pdf">
            <a v-if="text.form.document" :href="text.form.document.url" target="_blank" class="pdf-name">{{ text.form.document.filename }} ({{ fileSize(text.form.document.size) }})</a>
            <button type="button" class="btn btn-secondary btn-sm" :disabled="uploading" @click="fileInput.click()">{{ uploading ? 'Uploading…' : text.form.document ? 'Replace' : 'Upload' }}&nbsp;<AppIcon name="Upload" /></button>
            <button v-if="text.form.document" type="button" class="btn btn-sm" :disabled="uploading" @click="text.form.document = null">Remove</button>
            <input ref="fileInput" type="file" accept="application/pdf,.pdf" hidden @change="addPdf($event.target.files[0])" />
            <span v-if="fileError" class="warn" role="alert">{{ fileError }}</span>
            <span v-else-if="text.loaded?.document && text.loaded.document.id !== text.form.document?.id">The old file is deleted when you save.</span>
            <span v-else-if="!text.form.document">Instead of a text, or besides it. At most 25 MB.</span>
          </div>
        </div>
      </div>
    </div>

    <div v-if="prefacing || text.form.preface" ref="prefaceBox" class="full">
      <span class="label">Preface</span>
      <MarkdownEditor
        v-model="text.form.preface" class="preface-text" :pictures="text.pictures" :title="text.form.title.trim()" label="Preface"
        placeholder="About the work, not part of it: its background, notes on the translation…" @picture="(p) => (text.pictures[p.id] = p)"
      />
      <span class="label work-label">The work</span>
    </div>
    <div v-else class="full">
      <button type="button" class="btn btn-sm add-preface" title="About the work, not part of it: its background, notes on the translation…" @click="addPreface"><AppIcon name="Add" />&nbsp;Add a preface</button>
    </div>
  </DocumentEditor>
</template>

<style scoped>
.address {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem 0.75rem;
  min-height: 2rem;
  margin-top: 0.25rem;
  padding-left: 0.75rem;
  color: var(--color-ink-soft);
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}
.address label {
  margin-right: -0.5rem;
}
.address .input {
  flex: 0 1 20rem;
  width: auto;
  min-width: 0;
}
.linklike {
  background: none;
  color: var(--color-link);
  text-decoration: underline;
  cursor: pointer;
}
.warn {
  color: var(--color-danger);
}
/* what is known about the work: names beside their fields, in as many columns as there is room for */
.about {
  container-type: inline-size;
  padding: 1rem 1.25rem;
  border-radius: var(--radius-panel);
  background: var(--color-surface);
}
.facts {
  display: grid;
  gap: 0.5rem 1.5rem;
}
.fact {
  display: grid;
  grid-template-columns: 5.5rem minmax(0, 1fr);
  align-items: center;
}
.fact > :first-child {
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
}
@container (min-width: 36rem) {
  .facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .wide {
    grid-column: 1 / -1;
  }
}
@container (min-width: 58rem) {
  .facts {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}
.pdf {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 0.25rem 0.5rem;
  color: var(--color-ink-soft);
  font-size: 0.8125rem;
}
.pdf-name {
  margin-right: 0.25rem;
  font-size: 0.875rem;
  overflow-wrap: anywhere;
}
.preface-text :deep(:is(.cm-editor, .cm-scroller)) {
  min-height: 7rem;
}
.work-label {
  margin: 1.25rem 0 -1.125rem;
}
.add-preface {
  margin-block: -0.25rem -0.75rem;
}
</style>
