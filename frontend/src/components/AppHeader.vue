<script setup>
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../lib/api.js'
import { store } from '../lib/store.js'
import { oderian } from '../lib/settings.js'
import ActionMenu from './ActionMenu.vue'
import AppIcon from './AppIcon.vue'

const emit = defineEmits(['settings', 'account'])
const route = useRoute()
const router = useRouter()
const nav = ref(null)

const PAGES = [
  { to: '/dictionary', text: 'Dictionary', icon: 'Book', at: ['lexicon', 'entry', 'edit', 'new'] },
  { to: '/grammar', text: 'Grammar', icon: 'WholeWord', at: ['grammar'] },
  { to: '/works', text: 'Works', icon: 'Scroll', at: ['works', 'authors'] },
  { to: '/wiki', text: 'Encyclopedia', icon: 'Document', at: ['wiki'] },
  { to: '/about', text: 'About', icon: 'Information', at: ['about', 'variety'] },
]
// only for editors: in a menu of their own at the right, or where the pages are in a menu, in that
const EDITOR_PAGES = [
  { to: '/tags', text: 'Topics & labels', icon: 'Tag', at: ['tags'] },
  { to: '/languages', text: 'Languages', icon: 'Language', at: ['languages'] },
  { to: '/roots', text: 'Roots', icon: 'Tree', at: ['roots'] },
  { to: '/pictures', text: 'Pictures', icon: 'Image', at: ['pictures'] },
  { to: '/word-of-the-day', text: 'Word of the day', icon: 'Time', at: ['word'] },
]
// (wiki-article, works-edit … belong to wiki, works; authors to works too)
const here = (p) => p.at.includes(String(route.name).split('-')[0])
const adminItems = computed(() => EDITOR_PAGES.map((p) => ({ label: p.text, icon: p.icon, to: p.to, current: here(p) })))

function newEntry() {
  // (already there: the list beside the editor keeps its filters)
  const query = route.name === 'new' ? route.query : route.query.kind === 'affix' ? { kind: 'affix' } : {}
  router.push({ name: 'new', query })
}
async function randomWord() {
  const e = await api.get('/entries/random')
  router.push({ name: 'entry', params: { id: e.id }, query: route.name === 'entry' || route.name === 'lexicon' ? route.query : {} })
}
</script>

<template>
  <header class="site-header">
    <a href="#main" class="skip-link">Skip to content</a>
    <button type="button" class="btn btn-icon menu-button" popovertarget="site-nav" aria-label="Menu"><AppIcon name="Menu" :size="20" /></button>
    <div class="site-line">
      <RouterLink to="/" class="site-name" title="Homepage">{{ oderian('wadgaris') }}</RouterLink>
      <!-- in the header where there is room; else a popover, opened by the menu button -->
      <nav id="site-nav" ref="nav" popover aria-label="Pages" @click="nav.hidePopover()">
        <RouterLink v-for="p in PAGES" :key="p.to" :to="p.to" :class="{ here: here(p) }" :aria-current="here(p) ? 'page' : null"><AppIcon :name="p.icon" />{{ p.text }}</RouterLink>
        <div v-if="store.session.editor" class="admin-pages" role="group" aria-labelledby="admin-pages">
          <p id="admin-pages"><AppIcon name="Lock" :size="12" /> Admin</p>
          <RouterLink v-for="p in EDITOR_PAGES" :key="p.to" :to="p.to" :class="{ here: here(p) }" :aria-current="here(p) ? 'page' : null"><AppIcon :name="p.icon" />{{ p.text }}</RouterLink>
        </div>
      </nav>
    </div>
    <div class="site-actions">
      <ActionMenu v-if="store.session.editor" :items="adminItems" label="Admin: pages for editors" class="admin-menu" :class="{ here: EDITOR_PAGES.some(here) }">
        <AppIcon name="Lock" :size="14" />Admin<AppIcon name="ChevronDown" :size="14" />
      </ActionMenu>
      <button v-if="store.session.editor" type="button" class="btn btn-icon" aria-label="New entry" title="New entry" @click="newEntry"><AppIcon name="Add" :size="20" /></button>
      <button type="button" class="btn btn-icon" aria-label="Random word" title="Random word" @click="randomWord"><AppIcon name="Shuffle" :size="20" /></button>
      <button type="button" class="btn btn-icon" aria-label="Settings" title="Settings" @click="emit('settings')"><AppIcon name="Settings" :size="20" /></button>
      <button
        v-if="store.session.editor"
        type="button"
        class="btn btn-icon"
        :aria-label="`Signed in as ${store.session.username}`"
        :title="`Signed in as ${store.session.username}`"
        @click="emit('account')"
      >
        <AppIcon name="UserAvatar" :size="20" />
      </button>
      <button v-else type="button" class="btn btn-icon quiet" aria-label="Editor sign-in" title="Editor sign-in" @click="store.signInOpen = true"><AppIcon name="Lock" :size="20" /></button>
    </div>
  </header>
</template>

<style scoped>
.site-header {
  position: fixed;
  inset: 0 0 auto;
  z-index: 8000;
  display: flex;
  align-items: center;
  height: var(--spacing-header);
  padding-inline: max(1.25rem, (100% - 76rem) / 2);
  background: var(--color-page);
}
.skip-link {
  position: absolute;
  left: -999px;
  &:focus {
    left: 0.5rem;
    z-index: 1;
    padding: 0.5rem 1rem;
    background: var(--color-page);
  }
}
/* The name and the pages stand on one line of text, though their typefaces differ. The pages are
   centred like the buttons at the right: the taller name takes no part in that (its margins). */
.site-line {
  display: flex;
  align-items: baseline;
  min-width: 0;
}
.site-name {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  margin-block: -0.5rem;
  margin-right: 1.5rem;
  color: var(--color-ink);
  font-family: var(--font-word);
  font-size: 1.5rem;
  font-weight: 500;
  text-decoration: none;
}
.site-name::first-letter {
  color: var(--color-rubric); /* an initial, as a scribe would have it */
}
.site-actions {
  display: flex;
  margin-left: auto;
}
.quiet:not(:hover, :focus-visible) {
  opacity: 0.6;
}
#site-nav {
  position: static;
  display: flex;
  align-items: center;
  background: none;
  color: inherit;
  overflow: visible;

  a {
    display: flex;
    align-items: center;
    gap: 0.375rem;
    padding: 0.25rem 0.875rem;
    border-radius: var(--radius-chip);
    color: var(--color-ink-soft);
    text-decoration: none;
    white-space: nowrap;

    &:hover {
      background: var(--color-hover);
      color: var(--color-ink);
    }
    &:focus-visible {
      outline-offset: -2px;
    }
    &.here {
      color: var(--color-accent);
      font-weight: 700;
    }
  }
}
.admin-pages {
  display: none;
}
.admin-menu {
  margin-right: 0.5rem;
  color: var(--color-ink-soft);

  &.here {
    color: var(--color-accent);
    font-weight: 700;
  }
}
.admin-menu :deep(.action-trigger) {
  gap: 0.375rem;
  padding: 0.25rem 0.75rem;
  border-radius: var(--radius-chip);
}
.menu-button {
  display: none;
}
@media (max-width: 72rem) {
  .admin-menu {
    display: none;
  }
  .site-header {
    padding-inline: 0.375rem;
  }
  .site-name {
    margin-right: 0.5rem;
  }
  .menu-button {
    display: inline-flex;
  }
  #site-nav {
    position: fixed;
    inset: calc(var(--spacing-header) - 0.25rem) auto auto 0.5rem;
    width: min(15rem, 85vw);
    padding: 0.5rem;
    align-items: stretch;
    border-radius: var(--radius-panel);
    flex-direction: column;
    background: var(--color-raised);
    box-shadow: var(--shadow-float);

    &:not(:popover-open) {
      display: none;
    }
    a {
      min-height: 2.75rem;
    }
    .admin-pages {
      display: flex;
      flex-direction: column;
      margin-top: 0.5rem;
      padding-top: 0.5rem;
      border-top: 1px solid var(--color-line);
    }
    .admin-pages p {
      display: flex;
      align-items: center;
      gap: 0.375rem;
      padding: 0.25rem 0.875rem;
      font-size: 0.8125rem;
      color: var(--color-ink-faint);
    }
  }
}
@media (max-width: 26rem) {
  .site-actions .btn {
    width: 2.25rem;
  }
  .site-name {
    font-size: 1.25rem;
  }
}
</style>
