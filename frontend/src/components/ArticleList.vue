<script setup>
// Articles with the start of their text and their categories.
import { tagById } from '../lib/store.js'
import { formatDate } from '../lib/format.js'

defineProps({ articles: { type: Array, required: true }, dates: Boolean })
</script>

<template>
  <ul class="article-list">
    <li v-for="a in articles" :key="a.slug">
      <h3><RouterLink :to="{ name: 'wiki-article', params: { slug: a.slug } }">{{ a.title }}</RouterLink></h3>
      <p v-if="a.excerpt" class="excerpt">{{ a.excerpt }}</p>
      <p v-if="dates || a.tags.length" class="about">
        <time v-if="dates" :datetime="a.created_at">{{ formatDate(a.created_at) }}</time>
        <template v-for="id in a.tags" :key="id">
          <RouterLink v-if="tagById(id)" :to="{ name: 'wiki-category', params: { name: tagById(id).name } }">{{ tagById(id).emoji }} {{ tagById(id).name }}</RouterLink>
        </template>
      </p>
    </li>
  </ul>
</template>

<style scoped>
.article-list {
  margin: 0;
  padding: 0;
  list-style: none;
}
li {
  padding: 0.875rem 0;
  border-bottom: 1px solid var(--cds-border-subtle-01);
}
h3 {
  font-family: var(--garina-serif);
  font-size: 1.1875rem;
  font-weight: 600;
  line-height: 1.3;
}
a {
  text-decoration: none;
}
a:hover {
  text-decoration: underline;
}
.excerpt {
  margin-top: 0.25rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}
.about {
  display: flex;
  flex-wrap: wrap;
  gap: 0.125rem 0.75rem;
  margin-top: 0.375rem;
  font-size: 0.75rem;
  color: var(--cds-text-helper);
}
.about a {
  color: var(--cds-text-secondary);
}
</style>
