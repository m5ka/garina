import { reactive } from 'vue'
import { api } from './api.js'

export const store = reactive({
  meta: null,
  listVersion: 0, // bumped when an entry is saved or deleted: the word list refreshes in place
  session: { editor: false, username: null, step: null },
  theme: localStorage.getItem('garina-theme') || 'g10',
  signInOpen: false,
  toasts: [],
})

export async function loadMeta() {
  store.meta = await api.get('/meta')
}

export async function loadSession() {
  store.session = await api.get('/auth/session')
}

export function setTheme(theme) {
  store.theme = theme
  localStorage.setItem('garina-theme', theme)
  document.documentElement.dataset.theme = theme
}

export function toast(title, { kind = 'success', subtitle = '' } = {}) {
  const id = Math.random().toString(36).slice(2)
  store.toasts.push({ id, title, subtitle, kind })
  setTimeout(() => {
    store.toasts = store.toasts.filter((t) => t.id !== id)
  }, kind === 'error' ? 8000 : 4000)
}

export const period = (slug) => store.meta?.periods.find((p) => p.slug === slug)
export const tagById = (id) => store.meta?.tags.find((t) => t.id === id)
export const labelKind = (name) => store.meta?.labels.find((l) => l.name === name)?.kind || 'other'
