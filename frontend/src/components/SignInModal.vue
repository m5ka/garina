<script setup>
import { nextTick, ref, watch } from 'vue'
import { api } from '../lib/api.js'
import { store, toast } from '../lib/store.js'

const username = ref('')
const password = ref('')
const code = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const step = ref('password')
const userInput = ref(null)
const codeInput = ref(null)

watch(() => store.signInOpen, async (open) => {
  if (!open) return
  error.value = notice.value = ''
  step.value = store.session.step === 'otp' ? 'otp' : 'password'
  await nextTick()
  setTimeout(() => (step.value === 'otp' ? codeInput : userInput).value?.focus(), 150)
})

function fail(e) {
  error.value = e.message
  if (e.status === 401 && step.value === 'otp' && /expired/.test(e.message)) step.value = 'password'
}

function checkSent() {
  if (store.session.code_sent === false) {
    error.value = "The email couldn't be sent. Try sending a new code, or use a backup code."
  }
}

async function resend() {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try {
    store.session = await api.post('/auth/resend')
    checkSent()
    if (store.session.code_sent) notice.value = 'A new code is on its way. Earlier ones no longer work.'
    code.value = ''
    codeInput.value?.focus()
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
  }
}

async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = notice.value = ''
  try {
    if (step.value === 'password') {
      await api.get('/auth/session') // refresh CSRF cookie
      store.session = await api.post('/auth/login', { username: username.value, password: password.value })
      password.value = ''
      if (store.session.editor) {
        // two-factor sign-in is turned off (local development)
        store.signInOpen = false
        toast(`Signed in as ${store.session.username}`)
        return
      }
      step.value = 'otp'
      checkSent()
      await nextTick()
      codeInput.value?.focus()
    } else {
      store.session = await api.post('/auth/verify', { code: code.value })
      code.value = ''
      store.signInOpen = false
      toast(`Signed in as ${store.session.username}`)
    }
  } catch (e) {
    fail(e)
  } finally {
    busy.value = false
  }
}

function back() {
  step.value = 'password'
  error.value = notice.value = ''
}
</script>

<template>
  <cds-modal :open="store.signInOpen" size="xs" @cds-modal-closed="store.signInOpen = false">
    <cds-modal-header>
      <cds-modal-close-button></cds-modal-close-button>
      <cds-modal-label>Editors only</cds-modal-label>
      <cds-modal-heading>{{ step === 'password' ? 'Sign in' : 'Two-factor code' }}</cds-modal-heading>
    </cds-modal-header>
    <cds-modal-body>
      <form class="signin" @submit.prevent="submit">
        <template v-if="step === 'password'">
          <div class="cds--form-item cds--text-input-wrapper">
            <label for="si-user" class="cds--label">Username</label>
            <input id="si-user" ref="userInput" v-model="username" class="cds--text-input" autocomplete="username" required />
          </div>
          <div class="cds--form-item cds--text-input-wrapper">
            <label for="si-pass" class="cds--label">Password</label>
            <input id="si-pass" v-model="password" type="password" class="cds--text-input" autocomplete="current-password" required />
          </div>
        </template>
        <template v-else>
          <p v-if="store.session.method === 'email'" class="hint">Enter the 6-digit code from the email we sent you, or one of your backup codes.</p>
          <p v-else class="hint">Enter the 6-digit code from your authenticator app, or one of your backup codes.</p>
          <div class="cds--form-item cds--text-input-wrapper">
            <label for="si-code" class="cds--label">Code</label>
            <input id="si-code" ref="codeInput" v-model="code" class="cds--text-input code" inputmode="numeric" autocomplete="one-time-code" maxlength="20" required />
          </div>
          <div v-if="store.session.method === 'email'">
            <button type="button" class="cds--btn cds--btn--ghost cds--btn--sm" :disabled="busy" @click="resend">Send a new code</button>
          </div>
          <div class="hint" role="status">{{ notice }}</div>
        </template>
        <div v-if="error" class="error" role="alert">{{ error }}</div>
        <button type="submit" class="visually-hidden" tabindex="-1">Continue</button>
      </form>
    </cds-modal-body>
    <cds-modal-footer>
      <cds-modal-footer-button v-if="step === 'otp'" kind="secondary" @click="back">Back</cds-modal-footer-button>
      <cds-modal-footer-button v-else kind="secondary" data-modal-close>Cancel</cds-modal-footer-button>
      <cds-modal-footer-button kind="primary" :disabled="busy" @click="submit">{{ step === 'password' ? 'Continue' : 'Sign in' }}</cds-modal-footer-button>
    </cds-modal-footer>
  </cds-modal>
</template>

<style scoped>
.signin {
  display: flex;
  flex-direction: column;
  gap: 1rem;
  padding-bottom: 1rem;
}
.hint {
  color: var(--cds-text-secondary);
}
.code {
  font-family: var(--garina-mono);
  letter-spacing: 0.3em;
  font-size: 1.25rem;
}
.error {
  padding: 0.75rem 1rem;
  border-left: 3px solid var(--cds-support-error);
  background: var(--cds-notification-background-error, var(--cds-layer-02));
  color: var(--cds-text-primary);
  font-size: 0.875rem;
  white-space: pre-line;
}
</style>
