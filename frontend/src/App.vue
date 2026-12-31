<script setup>
import { ref, watch } from 'vue'
import { connection } from './lib/connection.js'
import { loadMeta, loadSession, store } from './lib/store.js'
import AppHeader from './components/AppHeader.vue'
import AppToasts from './components/AppToasts.vue'
import AccountModal from './components/AccountModal.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import ConnectionNotice from './components/ConnectionNotice.vue'
import LoadError from './components/LoadError.vue'
import SettingsModal from './components/SettingsModal.vue'
import SignInModal from './components/SignInModal.vue'

const accountOpen = ref(false)
const settingsOpen = ref(false)

const failed = ref(null)
let started = false
let starting = false
async function start() {
  if (started || starting) return
  starting = true
  failed.value = null
  try {
    await Promise.all([loadMeta(), loadSession()])
    started = true
  } catch (e) {
    failed.value = e
  } finally {
    starting = false
  }
}
start()
// opened without a connection: the page loads once there is one
watch(() => connection.lost, (lost) => { if (!lost) start() })
</script>

<template>
  <AppHeader @settings="settingsOpen = true" @account="accountOpen = true" />

  <main id="main" class="min-h-dvh pt-header">
    <!-- the sections with articles share their views: each starts afresh in the other section -->
    <RouterView v-if="store.meta" v-slot="{ Component, route }"><component :is="Component" :key="route.meta.section" /></RouterView>
    <div v-else-if="failed" class="mx-auto max-w-[50rem] px-6 py-6"><LoadError :error="failed" @retry="start" /></div>
    <div v-else class="grid h-[60dvh] place-items-center"><span class="spinner spinner-lg" role="status" aria-label="Loading"></span></div>
  </main>

  <SignInModal />
  <AccountModal v-model:open="accountOpen" />
  <SettingsModal v-model:open="settingsOpen" />
  <ConfirmDialog />
  <AppToasts />
  <ConnectionNotice />
</template>
