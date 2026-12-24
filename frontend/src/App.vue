<script setup>
import ConfirmDialog from './components/ConfirmDialog.vue'
import { useRouter, useRoute } from 'vue-router'
import { store } from './lib/store.js'
import { api } from './lib/api.js'
import { oderian } from './lib/settings.js'
import CdsIcon from './components/CdsIcon.vue'
import SignInModal from './components/SignInModal.vue'
import AccountModal from './components/AccountModal.vue'
import SettingsModal from './components/SettingsModal.vue'
import { ref } from 'vue'

const router = useRouter()
const route = useRoute()
const accountOpen = ref(false)
const settingsOpen = ref(false)

const sideNav = ref(null)
const menuButton = ref(null)

function go(e, to) {
  e.preventDefault()
  router.push(to)
  // close the small-screen menu after choosing a page
  if (sideNav.value?.expanded) {
    sideNav.value.expanded = false
    if (menuButton.value) menuButton.value.active = false
  }
}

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
  <cds-header aria-label="Oderian dictionary">
    <a href="#main" class="skip-link">Skip to content</a>
    <cds-header-menu-button ref="menuButton" button-label-active="Close menu" button-label-inactive="Open menu"></cds-header-menu-button>
    <cds-header-name href="/" @click="go($event, '/')">{{ oderian('wadgarinas urdabāgs') }}</cds-header-name>
    <cds-header-nav menu-bar-label="Oderian dictionary">
      <cds-header-nav-item href="/" :is-active="(route.name === 'lexicon' || route.name === 'entry') || null" @click="go($event, '/')">Lexicon</cds-header-nav-item>
      <cds-header-nav-item href="/wiki" :is-active="String(route.name).startsWith('wiki') || null" @click="go($event, '/wiki')">Wiki</cds-header-nav-item>
      <cds-header-nav-item href="/about" :is-active="(route.name === 'about') || null" @click="go($event, '/about')">About</cds-header-nav-item>
      <cds-header-nav-item v-if="store.session.editor" href="/tags" :is-active="(route.name === 'tags') || null" title="Only for editors" @click="go($event, '/tags')">Tags &amp; labels<CdsIcon name="Lock" class="editor-lock" /></cds-header-nav-item>
      <cds-header-nav-item v-if="store.session.editor" href="/languages" :is-active="(route.name === 'languages') || null" title="Only for editors" @click="go($event, '/languages')">Languages<CdsIcon name="Lock" class="editor-lock" /></cds-header-nav-item>
      <cds-header-nav-item v-if="store.session.editor" href="/roots" :is-active="(route.name === 'roots') || null" title="Only for editors" @click="go($event, '/roots')">Roots<CdsIcon name="Lock" class="editor-lock" /></cds-header-nav-item>
      <cds-header-nav-item v-if="store.session.editor" href="/pictures" :is-active="(route.name === 'pictures') || null" title="Only for editors" @click="go($event, '/pictures')">Pictures<CdsIcon name="Lock" class="editor-lock" /></cds-header-nav-item>
    </cds-header-nav>
    <!-- Small screens: Carbon hides the header links and shows them in this menu instead. -->
    <cds-side-nav ref="sideNav" aria-label="Menu" collapse-mode="responsive" is-not-persistent>
      <cds-side-nav-items>
        <cds-side-nav-link href="/" :active="(route.name === 'lexicon' || route.name === 'entry') || null" @click="go($event, '/')">Lexicon</cds-side-nav-link>
        <cds-side-nav-link href="/wiki" :active="String(route.name).startsWith('wiki') || null" @click="go($event, '/wiki')">Wiki</cds-side-nav-link>
        <cds-side-nav-link href="/about" :active="(route.name === 'about') || null" @click="go($event, '/about')">About</cds-side-nav-link>
        <cds-side-nav-link v-if="store.session.editor" href="/tags" :active="(route.name === 'tags') || null" title="Only for editors" @click="go($event, '/tags')">Tags &amp; labels<CdsIcon name="Lock" class="editor-lock" /></cds-side-nav-link>
        <cds-side-nav-link v-if="store.session.editor" href="/languages" :active="(route.name === 'languages') || null" title="Only for editors" @click="go($event, '/languages')">Languages<CdsIcon name="Lock" class="editor-lock" /></cds-side-nav-link>
        <cds-side-nav-link v-if="store.session.editor" href="/roots" :active="(route.name === 'roots') || null" title="Only for editors" @click="go($event, '/roots')">Roots<CdsIcon name="Lock" class="editor-lock" /></cds-side-nav-link>
        <cds-side-nav-link v-if="store.session.editor" href="/pictures" :active="(route.name === 'pictures') || null" title="Only for editors" @click="go($event, '/pictures')">Pictures<CdsIcon name="Lock" class="editor-lock" /></cds-side-nav-link>
      </cds-side-nav-items>
    </cds-side-nav>
    <div class="cds--header__global">
      <cds-header-global-action v-if="store.session.editor" aria-label="New entry" tooltip-text="New entry" tooltip-alignment="right" @click="newEntry">
        <CdsIcon slot="icon" name="Add" />
      </cds-header-global-action>
      <cds-header-global-action aria-label="Random word" tooltip-text="Random word" @click="randomWord">
        <CdsIcon slot="icon" name="Shuffle" />
      </cds-header-global-action>
      <cds-header-global-action aria-label="Settings" tooltip-text="Settings" @click="settingsOpen = true">
        <CdsIcon slot="icon" name="Settings20" />
      </cds-header-global-action>
      <cds-header-global-action
        v-if="store.session.editor"
        :aria-label="`Signed in as ${store.session.username}`"
        :tooltip-text="`Signed in as ${store.session.username}`"
        tooltip-alignment="right"
        @click="accountOpen = true"
      >
        <CdsIcon slot="icon" name="UserAvatar" />
      </cds-header-global-action>
      <cds-header-global-action v-else aria-label="Editor sign-in" tooltip-text="Editor sign-in" tooltip-alignment="right" class="quiet" @click="store.signInOpen = true">
        <CdsIcon slot="icon" name="Locked" />
      </cds-header-global-action>
    </div>
  </cds-header>

  <main id="main">
    <RouterView v-if="store.meta" />
    <div v-else class="booting"><cds-loading active></cds-loading></div>
  </main>

  <SignInModal />
  <AccountModal v-model:open="accountOpen" />
  <SettingsModal v-model:open="settingsOpen" />
  <ConfirmDialog />

  <div class="toasts" aria-live="polite">
    <div v-for="t in store.toasts" :key="t.id" class="cds--toast-notification" :class="`cds--toast-notification--${t.kind}`" role="status">
      <div class="cds--toast-notification__details">
        <div class="cds--toast-notification__title">{{ t.title }}</div>
        <div v-if="t.subtitle" class="cds--toast-notification__subtitle">{{ t.subtitle }}</div>
      </div>
    </div>
  </div>
</template>

<style lang="scss">
cds-header {
  position: fixed;
  inset: 0 0 auto 0;
  z-index: 8000;
}
.cds--header__global {
  display: flex;
  flex: 1 1 0%;
  justify-content: flex-end;
  height: 100%;
}
cds-header-global-action.quiet {
  opacity: 0.6;
}
cds-header-global-action.quiet:hover,
cds-header-global-action.quiet:focus-within {
  opacity: 1;
}
.skip-link {
  position: absolute;
  left: -999px;
  &:focus {
    left: 0.5rem;
    top: 0.5rem;
    z-index: 9000;
    padding: 0.5rem 1rem;
    background: var(--cds-background);
  }
}
main {
  padding-top: var(--garina-header-height);
  min-height: 100dvh;
}
.booting {
  display: grid;
  place-items: center;
  height: 60dvh;
}
.toasts {
  position: fixed;
  right: 1rem;
  bottom: 1rem;
  z-index: 9000;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
}
.toasts .cds--toast-notification {
  margin: 0;
}
</style>
