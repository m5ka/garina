// The state of an editor for a long text (a page, a work, an author): loading it, saving it, not losing what
// was typed. DocumentEditor.vue shows it.
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate } from 'vue-router'
import { api } from './api.js'
import { store, toast } from './store.js'
import { askConfirm, leaveGuard } from './confirm.js'

/**
 * what: “page”, “work”, “author”: as messages call it.
 * source: () => the text's address in the API, or null for a new one; create: where a new one is posted to.
 * read: (the text as loaded, or null) => form, with a `body`; write: (form) => what is sent.
 * check: (form) => what is wrong with it, or ''. saved: (text) => goes to its page.
 */
export function useTextForm({ what, source, create = '', read, write, check = () => '', saved, loadedAs = () => {} }) {
  const form = ref(null)
  const loaded = ref(null) // the text as it was opened
  const original = ref('')
  const error = ref('')
  const failed = ref(null) // why there is nothing to edit
  const conflict = ref(false)
  const saving = ref(false)
  const pictures = reactive({}) // library pictures by id; null: not there

  const written = () => JSON.stringify(write(form.value))
  const dirty = computed(() => Boolean(form.value) && written() !== original.value)
  const isNew = computed(() => !loaded.value)

  async function load() {
    error.value = ''
    failed.value = null
    conflict.value = false
    form.value = null
    const url = source()
    try {
      loaded.value = url ? await api.get(url) : null
      for (const p of loaded.value?.pictures || []) pictures[p.id] = p
      form.value = read(loaded.value)
      original.value = written()
      loadedAs(loaded.value)
    } catch (e) {
      failed.value = e
    }
  }
  watch(source, load, { immediate: true })

  async function save({ overwrite = false } = {}) {
    if (saving.value || !form.value) return
    error.value = check(form.value)
    conflict.value = false
    if (error.value) return
    saving.value = true
    try {
      const data = { ...write(form.value), base_updated_at: overwrite ? null : loaded.value?.updated_at || null }
      const text = loaded.value ? await api.put(source(), data) : await api.post(create, data)
      original.value = written()
      toast(`${loaded.value ? 'Saved' : 'Added'} ${text.title}`)
      await saved(text)
    } catch (e) {
      error.value = e.message
      conflict.value = e.code === 'conflict'
      if (e.status === 401) store.signInOpen = true
    } finally {
      saving.value = false
    }
  }
  async function loadLatest() {
    const ok = await askConfirm({
      label: 'Someone else’s changes', title: 'Load the latest version?',
      body: 'Your changes in this form will be lost. To keep something, copy it first.',
      confirmText: 'Load latest', cancelText: 'Keep editing', danger: true,
    })
    if (ok) load()
  }
  /** Delete it (after asking) → whether it is gone */
  async function remove(body) {
    const ok = await askConfirm({ label: `Delete ${what}`, title: `Delete “${loaded.value.title}”?`, body, confirmText: 'Delete', danger: true })
    if (!ok) return false
    try {
      await api.delete(source())
      original.value = written() // nothing left to lose
      toast(`Deleted ${loaded.value.title}`)
      return true
    } catch (e) {
      error.value = e.message
      return false
    }
  }

  function mayLeave() {
    if (!dirty.value || saving.value) return true
    return askConfirm({
      label: 'Unsaved changes', title: 'Leave without saving?', body: `Your changes to this ${what} will be lost.`,
      confirmText: 'Leave', cancelText: 'Keep editing', danger: true,
    })
  }
  const guard = leaveGuard(mayLeave)
  onBeforeRouteLeave(guard)
  onBeforeRouteUpdate(guard)
  function beforeUnload(e) {
    if (!dirty.value) return
    e.preventDefault()
    e.returnValue = ''
  }
  function onKey(e) {
    if ((e.ctrlKey || e.metaKey) && e.key === 's') {
      e.preventDefault()
      save()
    }
  }
  onMounted(() => {
    window.addEventListener('beforeunload', beforeUnload)
    window.addEventListener('keydown', onKey)
  })
  onBeforeUnmount(() => {
    window.removeEventListener('beforeunload', beforeUnload)
    window.removeEventListener('keydown', onKey)
  })
  return reactive({ form, loaded, failed, error, conflict, saving, dirty, isNew, pictures, load, save, loadLatest, remove })
}
