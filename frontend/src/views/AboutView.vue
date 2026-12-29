<script setup>
// About: the history of the language (edited in the app), then the dictionary in figures.
import { computed } from 'vue'
import { store } from '../lib/store.js'
import DictionaryFigures from '../components/DictionaryFigures.vue'
import LongPage from '../components/LongPage.vue'

const sections = computed(() => [
  { id: 'the-dictionary', text: 'The dictionary', depth: 1 },
  { id: 'periods', text: 'Periods', depth: 2 },
  ...(store.meta.varieties.length || store.session.editor ? [{ id: 'varieties', text: 'Varieties', depth: 2 }] : []),
  { id: 'growth', text: 'How the lexicon grew', depth: 2 },
  { id: 'reading-an-entry', text: 'Reading an entry', depth: 2 },
])
</script>

<template>
  <LongPage slug="about" :more="sections"><DictionaryFigures /></LongPage>
</template>
