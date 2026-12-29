<script setup>
import { ref } from 'vue'
import { store } from './lib/store.js'
import AppHeader from './components/AppHeader.vue'
import AppToasts from './components/AppToasts.vue'
import AccountModal from './components/AccountModal.vue'
import ConfirmDialog from './components/ConfirmDialog.vue'
import ConnectionNotice from './components/ConnectionNotice.vue'
import SettingsModal from './components/SettingsModal.vue'
import SignInModal from './components/SignInModal.vue'

const accountOpen = ref(false)
const settingsOpen = ref(false)
</script>

<template>
  <AppHeader @settings="settingsOpen = true" @account="accountOpen = true" />

  <main id="main" class="min-h-dvh pt-header">
    <RouterView v-if="store.meta" />
    <div v-else class="grid h-[60dvh] place-items-center"><span class="spinner spinner-lg" role="status" aria-label="Loading"></span></div>
  </main>

  <SignInModal />
  <AccountModal v-model:open="accountOpen" />
  <SettingsModal v-model:open="settingsOpen" />
  <ConfirmDialog />
  <AppToasts />
  <ConnectionNotice />
</template>
