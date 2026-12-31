<script setup>
import { nextTick, ref, watch } from 'vue'
import AppModal from './AppModal.vue'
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
  <!-- kept: password managers know its fields before it opens -->
  <AppModal keep :open="store.signInOpen" label="Editors only" :title="step === 'password' ? 'Sign in' : 'Two-factor code'" @close="store.signInOpen = false">
    <form class="signin" @submit.prevent="submit">
      <template v-if="step === 'password'">
        <div>
          <label for="si-user" class="label">Username</label>
          <input id="si-user" ref="userInput" v-model="username" class="input" autocomplete="username" required />
        </div>
        <div>
          <label for="si-pass" class="label">Password</label>
          <input id="si-pass" v-model="password" type="password" class="input" autocomplete="current-password" required />
        </div>
      </template>
      <template v-else>
        <p v-if="store.session.method === 'email'" class="hint">Enter the 6-digit code from the email we sent you, or one of your backup codes.</p>
        <p v-else class="hint">Enter the 6-digit code from your authenticator app, or one of your backup codes.</p>
        <div>
          <label for="si-code" class="label">Code</label>
          <input id="si-code" ref="codeInput" v-model="code" class="input code" inputmode="numeric" autocomplete="one-time-code" maxlength="20" required />
        </div>
        <div v-if="store.session.method === 'email'">
          <button type="button" class="btn btn-sm" :disabled="busy" @click="resend">Send a new code</button>
        </div>
        <div class="hint" role="status">{{ notice }}</div>
      </template>
      <div v-if="error" class="notice tone-error" role="alert">{{ error }}</div>
      <button type="submit" class="visually-hidden" tabindex="-1">Continue</button>
    </form>
    <template #footer="{ close }">
      <button type="button" class="btn btn-secondary" @click="step === 'otp' ? back() : close()">{{ step === 'otp' ? 'Back' : 'Cancel' }}</button>
      <button type="button" class="btn btn-primary" :disabled="busy" @click="submit">{{ step === 'password' ? 'Continue' : 'Sign in' }}</button>
    </template>
  </AppModal>
</template>

<style scoped>
.signin {
  display: flex;
  flex-direction: column;
  gap: 1rem;
}
.hint {
  color: var(--color-ink-soft);
}
.code {
  font-family: var(--font-data);
  letter-spacing: 0.3em;
  font-size: 1.25rem;
}
</style>
