<script setup>
// Choosing a picture for a meaning: from the library (searched), a new upload, or a file on
// Wikimedia Commons (imported with its author, licence and source). Emits `pick` with the
// library picture; stays open, so several can be added.
import { nextTick, onMounted, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { toast } from '../lib/store.js'
import { ACCEPT, importFromCommons, uploadPicture } from '../lib/pictures.js'
import CdsIcon from './CdsIcon.vue'

const props = defineProps({ taken: { type: Array, default: () => [] }, suggest: { type: String, default: '' } })
const emit = defineEmits(['pick', 'close'])

const dialog = ref(null)
const q = ref(props.suggest)
const results = ref(null)
const commonsUrl = ref('')
const busy = ref('')
const fileInput = ref(null)

let seq = 0
async function search() {
  const mine = ++seq
  try {
    const page = await api.get('/pictures', { q: q.value.trim(), limit: 48 })
    if (mine === seq) results.value = page
  } catch (e) {
    if (mine === seq) results.value = { items: [], count: 0, error: e.message }
  }
}
let debounce
watch(q, () => {
  clearTimeout(debounce)
  debounce = setTimeout(search, 200)
})
onMounted(async () => {
  await nextTick()
  dialog.value?.showModal()
  search()
  // nothing found for the meaning's words: show the whole library instead
  if (props.suggest) {
    await new Promise((r) => setTimeout(r, 400))
    if (results.value && !results.value.count && q.value === props.suggest) q.value = ''
  }
})

function pick(picture) {
  emit('pick', picture)
  toast(`Added “${picture.title || 'picture'}”`)
}
async function upload(e) {
  const files = [...e.target.files]
  e.target.value = ''
  for (const file of files) {
    busy.value = 'Uploading…'
    try {
      pick(await uploadPicture(file))
    } catch (err) {
      toast('Picture not added', { kind: 'error', subtitle: err.message })
    }
  }
  busy.value = ''
  search()
}
async function importCommons() {
  if (!commonsUrl.value.trim()) return
  busy.value = 'Importing from Wikimedia Commons…'
  try {
    const result = await importFromCommons(commonsUrl.value)
    pick(result.picture)
    if (!result.new) toast('Already in the library: that copy was added', { kind: 'info' })
    for (const w of result.warnings) toast('Check this picture', { kind: 'warning', subtitle: w })
    commonsUrl.value = ''
    search()
  } catch (e) {
    toast('Not imported', { kind: 'error', subtitle: e.message })
  } finally {
    busy.value = ''
  }
}
function onKey(e) {
  e.stopPropagation() // the word list listens on the window
}
</script>

<template>
  <dialog ref="dialog" class="picker" aria-labelledby="picker-title" @close="emit('close')" @keydown="onKey" @click.self="dialog.close()">
    <div class="box">
      <header class="top">
        <h2 id="picker-title" class="cds--type-heading-03">Add a picture</h2>
        <button type="button" class="cds--btn cds--btn--ghost cds--btn--icon-only" aria-label="Close" title="Close (Esc)" @click="dialog.close()"><CdsIcon name="Close" /></button>
      </header>

      <div class="sources">
        <form class="commons" @submit.prevent="importCommons">
          <label class="cds--label" for="commons-url">From Wikimedia Commons</label>
          <div class="commons-row">
            <input id="commons-url" v-model="commonsUrl" class="cds--text-input" placeholder="https://commons.wikimedia.org/wiki/File:…" autocomplete="off" />
            <button type="submit" class="cds--btn cds--btn--tertiary cds--btn--md" :disabled="!commonsUrl.trim() || !!busy">Import</button>
          </div>
          <p class="hint">Its author, licence and source are filled in from Commons; the file is kept here.</p>
        </form>
        <div class="upload">
          <span class="cds--label">From your computer</span>
          <button type="button" class="cds--btn cds--btn--tertiary cds--btn--md" :disabled="!!busy" @click="fileInput.click()"><CdsIcon name="Image" />&nbsp;Upload</button>
          <input ref="fileInput" type="file" :accept="ACCEPT" multiple hidden @change="upload" />
        </div>
      </div>
      <p v-if="busy" class="busy" role="status">{{ busy }}</p>

      <div class="library">
        <label class="cds--label" for="picker-q">From the library</label>
        <input id="picker-q" v-model="q" class="cds--text-input" placeholder="Search by title, author, word or meaning" autocomplete="off" />
        <p v-if="results?.error" class="hint error">{{ results.error }}</p>
        <p v-else-if="results && !results.count" class="hint">{{ q ? 'No pictures match.' : 'The library is empty: import or upload one above.' }}</p>
        <ul v-if="results?.items.length" class="grid">
          <li v-for="p in results.items" :key="p.id">
            <button type="button" class="tile" :disabled="taken.includes(p.id)" :title="taken.includes(p.id) ? 'Already on this meaning' : `Add “${p.title || 'picture'}”`" @click="pick(p)">
              <img :src="p.thumb" alt="" loading="lazy" />
              <span class="tile-title">{{ p.title || 'Untitled' }}</span>
              <span class="tile-credit" :class="{ missing: !p.licence }">{{ [p.author, p.licence || 'no licence given'].filter(Boolean).join(' · ') }}</span>
            </button>
          </li>
        </ul>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.picker {
  width: min(52rem, 94vw);
  max-height: 88dvh;
  padding: 0;
  border: 0;
  background: var(--cds-layer-01);
  color: var(--cds-text-primary);
  box-shadow: 0 2px 24px rgb(0 0 0 / 0.3);
}
.picker::backdrop {
  background: rgb(22 22 22 / 0.5);
}
.box {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding: 1rem 1.5rem 1.5rem;
}
.top {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.sources {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 1.5rem;
  align-items: start;
}
.commons-row {
  display: flex;
  gap: 0.5rem;
}
.upload {
  display: flex;
  flex-direction: column;
}
.hint {
  margin-top: 0.25rem;
  color: var(--cds-text-helper);
  font-size: 0.75rem;
}
.error {
  color: var(--cds-text-error);
}
.busy {
  font-size: 0.875rem;
  color: var(--cds-text-secondary);
}
.grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(9rem, 1fr));
  gap: 0.5rem;
  margin: 0.75rem 0 0;
  padding: 0;
  list-style: none;
}
.tile {
  display: flex;
  flex-direction: column;
  width: 100%;
  padding: 0 0 0.5rem;
  border: 1px solid var(--cds-border-subtle-01);
  background: var(--cds-background);
  color: inherit;
  text-align: left;
  cursor: pointer;
}
.tile:hover:not(:disabled) {
  border-color: var(--cds-border-interactive);
}
.tile:disabled {
  opacity: 0.45;
  cursor: default;
}
.tile img {
  width: 100%;
  aspect-ratio: 4 / 3;
  object-fit: cover;
  background: var(--cds-layer-02, var(--cds-layer-01));
}
.tile-title {
  margin: 0.375rem 0.5rem 0;
  font-size: 0.875rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.tile-credit.missing {
  color: var(--cds-text-error);
}
.tile-credit {
  margin: 0 0.5rem;
  color: var(--cds-text-secondary);
  font-size: 0.75rem;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
@media (max-width: 640px) {
  .sources {
    grid-template-columns: 1fr;
  }
}
</style>
