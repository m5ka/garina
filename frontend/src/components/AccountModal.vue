<script setup>
import { ref, watch } from 'vue'
import AppModal from './AppModal.vue'
import { api } from '../lib/api.js'
import { store, toast } from '../lib/store.js'
import { useRouter, useRoute } from 'vue-router'

const props = defineProps({ open: Boolean })
const emit = defineEmits(['update:open'])
const router = useRouter()
const route = useRoute()

const current = ref('')
const next = ref('')
const error = ref('')
const busy = ref(false)

const name = ref('')
const nameError = ref('')
const naming = ref(false)
watch(() => props.open, (open) => {
  if (!open) return
  name.value = store.session.display_name || ''
  nameError.value = ''
}, { immediate: true })
async function saveName() {
  naming.value = true
  nameError.value = ''
  try {
    store.session = await api.put('/auth/display-name', { display_name: name.value })
    name.value = store.session.display_name
    toast(name.value ? `Others now see you as ${name.value}` : 'Others now see you as “an editor”')
  } catch (e) {
    nameError.value = e.message
  } finally {
    naming.value = false
  }
}

async function changePassword() {
  busy.value = true
  error.value = ''
  try {
    await api.post('/auth/password', { current_password: current.value, new_password: next.value })
    current.value = next.value = ''
    toast('Password changed')
    emit('update:open', false)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

async function signOut() {
  store.session = await api.post('/auth/logout')
  emit('update:open', false)
  toast('Signed out')
  if (['edit', 'new', 'tags', 'word-days'].includes(route.name)) router.push('/')
}
</script>

<template>
  <AppModal :open="open" size="sm" :label="`Signed in as ${store.session.username}`" title="Account" @close="emit('update:open', false)">
    <form class="pw" @submit.prevent="saveName">
      <div>
        <label for="ac-name" class="label">Display name</label>
        <div class="name-row">
          <input id="ac-name" v-model="name" class="input" maxlength="60" autocomplete="nickname" spellcheck="false" placeholder="an editor" aria-describedby="ac-name-help" />
          <button class="btn btn-outline" type="submit" :disabled="naming || name.trim() === (store.session.display_name || '')">Save</button>
        </div>
        <div id="ac-name-help" class="help">Shown to other editors beside what you change. They never see your username.</div>
        <div v-if="nameError" class="error" role="alert">{{ nameError }}</div>
      </div>
    </form>
    <form class="pw" @submit.prevent="changePassword">
      <h3 class="title-3">Change password</h3>
      <div>
        <label for="pw-cur" class="label">Current password</label>
        <input id="pw-cur" v-model="current" type="password" class="input" autocomplete="current-password" required />
      </div>
      <div>
        <label for="pw-new" class="label">New password</label>
        <input id="pw-new" v-model="next" type="password" class="input" autocomplete="new-password" minlength="12" required />
        <div class="help">At least 12 characters, not a common password.</div>
      </div>
      <div v-if="error" class="error" role="alert">{{ error }}</div>
      <div><button class="btn btn-outline" type="submit" :disabled="busy">Change password</button></div>
    </form>
    <p class="hint">Authenticator app and backup codes are managed on the server with <code>manage.py setup_2fa</code>.</p>
    <template #footer="{ close }">
      <button type="button" class="btn btn-secondary" @click="close">Close</button>
      <button type="button" class="btn btn-primary btn-danger" @click="signOut">Sign out</button>
    </template>
  </AppModal>
</template>

<style scoped>
.pw { display: flex; flex-direction: column; gap: 1rem; margin-bottom: 1.5rem; }
.name-row { display: flex; gap: 0.5rem; }
.error { color: var(--color-danger); }
.hint { color: var(--color-ink-soft); font-size: 0.875rem; }
</style>
