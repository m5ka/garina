<script setup>
// Writing a page of the site: About or Grammar.
import { useRouter } from 'vue-router'
import { setTitle } from '../lib/title.js'
import { useTextForm } from '../lib/textForm.js'
import DocumentEditor from '../components/DocumentEditor.vue'

const props = defineProps({ slug: { type: String, required: true } })
const router = useRouter()

const text = useTextForm({
  what: 'page',
  source: () => `/pages/${props.slug}`,
  read: ({ title, summary, body }) => ({ title, summary, body }),
  write: (f) => ({ title: f.title.trim(), summary: f.summary.trim(), body: f.body.trim() }),
  check: (f) => (f.title.trim() ? '' : 'The page needs a title.'),
  loadedAs: ({ title }) => setTitle(`Edit ${title}`),
  saved: () => router.push({ name: props.slug }),
})
</script>

<template>
  <DocumentEditor :text="text" heading="Edit page" :view="{ name: slug }" label="Text of the page">
    <template #crumb><RouterLink :to="{ name: slug }">{{ text.loaded.title }}</RouterLink></template>
    <div class="full">
      <label class="label" for="p-title">Title</label>
      <input id="p-title" v-model="text.form.title" class="input title-input" maxlength="200" autocomplete="off" spellcheck="false" />
    </div>
    <div class="full">
      <label class="label" for="p-summary">Introduction</label>
      <input id="p-summary" v-model="text.form.summary" class="input" maxlength="500" autocomplete="off" aria-describedby="p-summary-help" />
      <div id="p-summary-help" class="help">Below the title, and in link previews. The contents beside the text are made from its headings.</div>
    </div>
  </DocumentEditor>
</template>
