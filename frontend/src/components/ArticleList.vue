<script setup>
// Articles with the start of their text, their first picture and their categories.
import { tagById } from '../lib/store.js'
import { articleRoute } from '../lib/sections.js'
import { formatDate } from '../lib/format.js'

defineProps({ articles: { type: Array, required: true }, dates: Boolean })
</script>

<template>
  <ul class="article-list">
    <li v-for="a in articles" :key="a.id">
      <!-- (the title is the same link, for the keyboard and screen readers) -->
      <RouterLink v-if="a.thumbnail" :to="articleRoute(a)" class="thumbnail" tabindex="-1" aria-hidden="true">
        <img :src="a.thumbnail.url" :width="a.thumbnail.width" :height="a.thumbnail.height" alt="" loading="lazy" />
      </RouterLink>
      <h3><RouterLink :to="articleRoute(a)">{{ a.title }}</RouterLink><span v-if="a.translation" class="translation" lang="en">{{ a.translation }}</span></h3>
      <p v-if="a.excerpt" class="excerpt">{{ a.excerpt }}</p>
      <p v-if="dates || a.tags.length" class="about">
        <time v-if="dates" :datetime="a.created_at">{{ formatDate(a.created_at) }}</time>
        <template v-for="id in a.tags" :key="id">
          <RouterLink v-if="tagById(id)" :to="{ name: `${a.section}-category`, params: { name: tagById(id).name } }">{{ tagById(id).emoji }} {{ tagById(id).name }}</RouterLink>
        </template>
      </p>
    </li>
  </ul>
</template>

<style scoped>

li {
  display: flow-root;
  padding: 0.875rem 0;
}
.thumbnail {
  float: right;
  overflow: hidden;
  width: 7rem;
  height: 5.25rem;
  margin: 0.25rem 0 0.25rem 1.25rem;
  border-radius: 1rem;
  background: var(--color-fill);
}
.thumbnail img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
h3 {
  font-size: 1.1875rem;
  font-weight: 700;
  line-height: 1.3;
}
.translation {
  margin-left: 0.5rem;
  font-size: 0.9375rem;
  font-weight: 400;
  color: var(--color-ink-soft);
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
  color: var(--color-ink-faint);
}
.about a {
  color: var(--color-ink-soft);
}
@media (max-width: 40rem) {
  .thumbnail {
    width: 5rem;
    height: 5rem;
    margin-left: 1rem;
  }
}
</style>
