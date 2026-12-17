<script setup>
import { ref } from 'vue'
import { api } from '../lib/api.js'
import { store, toast } from '../lib/store.js'
import { useRouter, useRoute } from 'vue-router'

defineProps({ open: Boolean })
const emit = defineEmits(['update:open'])
const router = useRouter()
const route = useRoute()

const current = ref('')
const next = ref('')
const error = ref('')
const busy = ref(false)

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
  if (['edit', 'new', 'tags'].includes(route.name)) router.push('/')
}
</script>

<template>
  <cds-modal :open="open" size="sm" @cds-modal-closed="emit('update:open', false)">
    <cds-modal-header>
      <cds-modal-close-button></cds-modal-close-button>
      <cds-modal-label>Signed in as {{ store.session.username }}</cds-modal-label>
      <cds-modal-heading>Account</cds-modal-heading>
    </cds-modal-header>
    <cds-modal-body>
      <form class="pw" @submit.prevent="changePassword">
        <h4 class="cds--type-heading-compact-01">Change password</h4>
        <div class="cds--form-item cds--text-input-wrapper">
          <label for="pw-cur" class="cds--label">Current password</label>
          <input id="pw-cur" v-model="current" type="password" class="cds--text-input" autocomplete="current-password" required />
        </div>
        <div class="cds--form-item cds--text-input-wrapper">
          <label for="pw-new" class="cds--label">New password</label>
          <input id="pw-new" v-model="next" type="password" class="cds--text-input" autocomplete="new-password" minlength="12" required />
          <div class="cds--form__helper-text">At least 12 characters, not a common password.</div>
        </div>
        <div v-if="error" class="error" role="alert">{{ error }}</div>
        <div><button class="cds--btn cds--btn--tertiary cds--btn--md" type="submit" :disabled="busy">Change password</button></div>
      </form>
      <p class="hint">Authenticator app and backup codes are managed on the server with <code>manage.py setup_2fa</code>.</p>
    </cds-modal-body>
    <cds-modal-footer>
      <cds-modal-footer-button kind="secondary" data-modal-close>Close</cds-modal-footer-button>
      <cds-modal-footer-button kind="danger" @click="signOut">Sign out</cds-modal-footer-button>
    </cds-modal-footer>
  </cds-modal>
</template>

<style scoped>
.pw { display: flex; flex-direction: column; gap: 1rem; margin-bottom: 1.5rem; }
.error { color: var(--cds-text-error); }
.hint { color: var(--cds-text-secondary); font-size: 0.875rem; padding-bottom: 1rem; }
</style>
