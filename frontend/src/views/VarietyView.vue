<script setup>
// The page about a variety (dialect) of Oderian, with the words that have a form in it.
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { setTitle } from '../lib/title.js'
import { superscript } from '../lib/format.js'
import { linkText, oderian } from '../lib/settings.js'
import { renderArticle } from '../lib/markdown.js'
import ArticleBody from '../components/ArticleBody.vue'
import CdsIcon from '../components/CdsIcon.vue'

const route = useRoute()
const variety = ref(null)
const error = ref('')
const PREVIEW = 50
const showAll = ref(false)

let seq = 0
async function load() {
  const mine = ++seq
  error.value = ''
  variety.value = null
  showAll.value = false
  try {
    const found = await api.get(`/varieties/${encodeURIComponent(route.params.slug)}`)
    if (mine !== seq) return
    variety.value = found
    setTitle(found.name)
  } catch (e) {
    if (mine !== seq) return
    error.value = e.message
    setTitle(e.status === 404 ? 'Variety not found' : 'Error')
  }
}
watch(() => route.params.slug, () => { if (route.name === 'variety') load() }, { immediate: true })

const rendered = computed(() => renderArticle(variety.value.body, {
  title: variety.value.name,
  entryText: linkText(variety.value.linked_words),
  pictures: Object.fromEntries(variety.value.pictures.map((p) => [p.id, p])),
}))
const words = computed(() => (showAll.value ? variety.value.words : variety.value.words.slice(0, PREVIEW)))
</script>

<template>
  <div class="page">
    <template v-if="error">
      <p class="crumb"><RouterLink :to="{ name: 'about' }">About</RouterLink></p>
      <p class="gone">{{ error }}</p>
    </template>
    <cds-skeleton-text v-else-if="!variety" paragraph lines="8"></cds-skeleton-text>
    <article v-else>
      <div class="bar">
        <p class="crumb"><RouterLink :to="{ name: 'about' }">About</RouterLink> / Varieties</p>
        <RouterLink v-if="store.session.editor" :to="{ name: 'variety-edit', params: { slug: variety.slug } }" class="cds--btn cds--btn--primary cds--btn--sm">Edit&nbsp;<CdsIcon name="Edit" /></RouterLink>
      </div>
      <h1 class="title">{{ variety.name }}</h1>
      <ArticleBody v-if="variety.body" :article="rendered" />
      <p v-else class="gone">Nothing has been written about this variety yet.</p>

      <section v-if="variety.words.length" class="words">
        <h2>Words <span class="mono">{{ variety.words.length }}</span></h2>
        <table>
          <thead><tr><th>{{ variety.name }}</th><th>standard</th><th>meaning</th></tr></thead>
          <tbody>
            <tr v-for="w in words" :key="w.id">
              <td class="form">{{ w.forms.map(oderian).join(', ') }}</td>
              <td class="form"><RouterLink :to="{ name: 'entry', params: { id: w.id } }">{{ oderian(w.headword) }}{{ superscript(w.homonym) }}</RouterLink></td>
              <td>{{ w.gloss }}</td>
            </tr>
          </tbody>
        </table>
        <button v-if="words.length < variety.words.length" type="button" class="cds--btn cds--btn--ghost cds--btn--sm" @click="showAll = true">Show all {{ variety.words.length }}</button>
      </section>
    </article>
  </div>
</template>

<style scoped>
.page {
  max-width: 50rem;
  margin: 0 auto;
  padding: 1.5rem 1.5rem 4rem;
}
.bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}
.crumb {
  font-size: 0.875rem;
  color: var(--cds-text-secondary);
}
.title {
  margin: 0.5rem 0 1.25rem;
  font-family: var(--garina-serif);
  font-size: 2.625rem;
  font-weight: 600;
  line-height: 1.2;
  overflow-wrap: anywhere;
}
.gone {
  margin: 1rem 0;
  color: var(--cds-text-secondary);
}
.words {
  clear: both;
  margin-top: 2.5rem;
}
.words h2 {
  margin-bottom: 0.5rem;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--cds-text-secondary);
}
.words h2 span {
  margin-left: 0.375rem;
  font-weight: 400;
  color: var(--cds-text-helper);
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.875rem;
}
th,
td {
  padding: 0.375rem 0.75rem;
  border: 1px solid var(--garina-grid-line);
  text-align: left;
  overflow-wrap: anywhere;
}
th {
  background: var(--garina-gutter);
  font-weight: 600;
}
.form {
  font-family: var(--garina-serif);
  font-size: 1rem;
  font-weight: 600;
}
</style>
