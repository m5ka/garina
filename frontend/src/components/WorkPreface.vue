<script setup>
// What is said about a work before it, set apart from the work itself.
import ArticleBody from './ArticleBody.vue'

defineProps({
  article: { type: Object, required: true }, // from renderArticle
  newTab: Boolean, // see ArticleBody
})
</script>

<template>
  <section class="preface" aria-labelledby="preface">
    <h2 id="preface">Preface</h2>
    <ArticleBody :article="article" :new-tab="newTab" />
  </section>
</template>

<style scoped>
.preface {
  margin-bottom: 2.5rem;
  padding: 1.25rem 1.5rem 1.5rem;
  border-radius: var(--radius-panel);
  background: var(--color-surface);
}
h2 {
  margin-bottom: 0.5rem;
  scroll-margin-top: calc(var(--spacing-header) + 1rem + var(--contents-bar, 0rem));
  font-size: 1rem;
  font-weight: 700;
  color: var(--color-ink-soft);
}
</style>
