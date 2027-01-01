<script setup>
// Writing about an author or translator of works: their name and address, and either a text about them
// or the article on Culture that is.
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { setTitle } from '../lib/title.js'
import { articleRoute, findArticles } from '../lib/sections.js'
import { slugify } from '../lib/slug.js'
import { useTextForm } from '../lib/textForm.js'
import AppCombobox from '../components/AppCombobox.vue'
import AppIcon from '../components/AppIcon.vue'
import DocumentEditor from '../components/DocumentEditor.vue'

const route = useRoute()
const router = useRouter()
const FIELDS = ['title', 'slug', 'summary', 'body']
const ABOUT = [{ value: 'text', label: 'Write here' }, { value: 'article', label: 'Culture article' }]

// (leaving for the author's page changes the route before the editor is gone: the text stays the same)
const slug = ref(route.name === 'authors-edit' ? String(route.params.slug) : '')
const address = (f) => slugify(f.slug) || slugify(f.title)
const text = useTextForm({
  what: 'author',
  source: () => (slug.value ? `/authors/${encodeURIComponent(slug.value)}` : null),
  create: '/authors',
  // (the form keeps both the text and the article while choosing between them; only one is saved)
  read: (a) => ({ ...Object.fromEntries(FIELDS.map((k) => [k, a?.[k] || ''])), about: a?.article ? 'article' : 'text', article: a?.article || null }),
  write: (f) => {
    const data = { ...Object.fromEntries(FIELDS.map((k) => [k, f[k].trim()])), article: null }
    return f.about === 'article' ? { ...data, summary: '', body: '', article: f.article?.id ?? null } : data
  },
  check: (f) => (!f.title.trim() ? 'The author needs a name.'
    : !address(f) ? 'Give the author an address: the name has no letters from a to z to make one from.'
      : f.about === 'article' && !f.article ? 'Choose the article about them, or write something here instead.' : ''),
  loadedAs: (a) => setTitle(a ? `Edit ${a.title}` : 'New author', 'Works'),
  saved: (a) => router.push({ name: 'authors-item', params: { slug: a.slug } }),
})
const view = computed(() => (slug.value ? { name: 'authors-item', params: { slug: slug.value } } : { name: 'authors' }))

async function articleOptions(q) {
  return (await findArticles(q, ['culture'])).map((a) => ({ value: a.id, label: a.title, hint: a.excerpt.slice(0, 80), article: a }))
}

async function remove() {
  if (await text.remove('Their page will be gone from the site.')) router.push({ name: 'authors' })
}
</script>

<template>
  <!-- one whom works name cannot be deleted -->
  <DocumentEditor :text="text" :heading="slug ? 'Edit author' : 'New author'" :view="view" label="About the author" :no-text="text.form?.about === 'article'" :can-delete="Boolean(slug) && !text.loaded?.works.length" @delete="remove">
    <template #crumb>
      <RouterLink :to="{ name: 'authors' }">Authors</RouterLink><template v-if="text.loaded"> / <RouterLink :to="view">{{ text.loaded.title }}</RouterLink></template>
    </template>
    <div class="half">
      <label class="label" for="a-name">Name</label>
      <input id="a-name" v-model="text.form.title" class="input" maxlength="200" autocomplete="off" spellcheck="false" aria-describedby="a-name-help" />
      <div v-if="text.loaded?.works.length" id="a-name-help" class="help">A change shows on all their works.</div>
    </div>
    <div class="half">
      <label class="label" for="a-slug">Address</label>
      <input id="a-slug" v-model="text.form.slug" class="input mono" :placeholder="slugify(text.form.title)" autocomplete="off" spellcheck="false" aria-describedby="a-slug-help" />
      <div id="a-slug-help" class="help">/authors/{{ address(text.form) || '…' }}<template v-if="slug && address(text.form) !== slug"> (links to the old address will stop working)</template></div>
    </div>
    <div class="full" role="radiogroup" aria-labelledby="a-about">
      <span id="a-about" class="label">About the author</span>
      <div class="switch">
        <label v-for="o in ABOUT" :key="o.value">
          <input v-model="text.form.about" type="radio" name="a-about" :value="o.value" class="visually-hidden" /><span>{{ o.label }}</span>
        </label>
      </div>
    </div>
    <div v-if="text.form.about === 'article'" class="full">
      <label class="label" for="a-article">Article</label>
      <p v-if="text.form.article" class="chosen"><AppIcon name="Document" /><RouterLink :to="articleRoute(text.form.article)" target="_blank">{{ text.form.article.title }}</RouterLink></p>
      <AppCombobox id="a-article" :search="articleOptions" clear-on-pick :placeholder="text.form.article ? 'Type to choose another…' : 'Type to search Culture…'" @pick="(o) => (text.form.article = o.article)" />
      <div class="help">
        Their page shows the start of the article, with a link to the rest.
        <template v-if="text.form.summary.trim() || text.form.body.trim()">What is written here about them is removed when you save.</template>
      </div>
    </div>
    <div v-else class="full">
      <label class="label" for="a-summary">Introduction</label>
      <input id="a-summary" v-model="text.form.summary" class="input" maxlength="500" autocomplete="off" placeholder="A sentence or two, for the list of authors" />
    </div>
  </DocumentEditor>
</template>

<style scoped>
.switch {
  display: grid;
  grid-template-columns: 1fr 1fr;
  max-width: 22rem;
  padding: 0.25rem;
  border-radius: var(--radius-chip);
  background: var(--color-fill);
}
.switch span {
  display: grid;
  place-items: center;
  height: 2rem;
  border-radius: var(--radius-chip);
  font-size: 0.875rem;
  cursor: pointer;
}
.switch input:checked + span {
  background: var(--color-accent);
  color: var(--color-on-accent);
  font-weight: 700;
}
.switch input:focus-visible + span {
  outline: 2px solid var(--color-focus);
  outline-offset: 1px;
}
.chosen {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  margin-bottom: 0.5rem;
  overflow-wrap: anywhere;
}
</style>
