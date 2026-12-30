<script setup>
// Writing about an author or translator of works: their name, address and page.
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { setTitle } from '../lib/title.js'
import { slugify } from '../lib/slug.js'
import { useTextForm } from '../lib/textForm.js'
import DocumentEditor from '../components/DocumentEditor.vue'

const route = useRoute()
const router = useRouter()
const FIELDS = ['title', 'slug', 'summary', 'body']

// (leaving for the author's page changes the route before the editor is gone: the text stays the same)
const slug = ref(route.name === 'authors-edit' ? String(route.params.slug) : '')
const address = (f) => slugify(f.slug) || slugify(f.title)
const text = useTextForm({
  what: 'author',
  source: () => (slug.value ? `/authors/${encodeURIComponent(slug.value)}` : null),
  create: '/authors',
  read: (a) => Object.fromEntries(FIELDS.map((k) => [k, a?.[k] || ''])),
  write: (f) => Object.fromEntries(FIELDS.map((k) => [k, f[k].trim()])),
  check: (f) => (!f.title.trim() ? 'The author needs a name.'
    : !address(f) ? 'Give the author an address: the name has no letters from a to z to make one from.' : ''),
  loadedAs: (a) => setTitle(a ? `Edit ${a.title}` : 'New author', 'Works'),
  saved: (a) => router.push({ name: 'authors-item', params: { slug: a.slug } }),
})
const view = computed(() => (slug.value ? { name: 'authors-item', params: { slug: slug.value } } : { name: 'authors' }))

async function remove() {
  if (await text.remove('Their page will be gone from the site.')) router.push({ name: 'authors' })
}
</script>

<template>
  <!-- one whom works name cannot be deleted -->
  <DocumentEditor :text="text" :heading="slug ? 'Edit author' : 'New author'" :view="view" label="About the author" :can-delete="Boolean(slug) && !text.loaded?.works.length" @delete="remove">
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
    <div class="full">
      <label class="label" for="a-summary">Introduction</label>
      <input id="a-summary" v-model="text.form.summary" class="input" maxlength="500" autocomplete="off" placeholder="A sentence or two, for the list of authors" />
    </div>
  </DocumentEditor>
</template>
