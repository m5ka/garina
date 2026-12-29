// In-app confirmation dialog (rendered once by ConfirmDialog in App.vue), used instead of the
// browser's confirm():  if (!(await askConfirm({ title: 'Delete “x”?', danger: true }))) return
import { reactive } from 'vue'

export const confirmState = reactive({
  open: false,
  label: '',
  title: '',
  body: '',
  confirmText: 'OK',
  cancelText: 'Cancel',
  danger: false,
  resolve: null,
})

export function askConfirm({ title, body = '', label = '', confirmText = 'OK', cancelText = 'Cancel', danger = false }) {
  confirmState.resolve?.(false) // a dialog still open counts as cancelled
  return new Promise((resolve) => {
    Object.assign(confirmState, { open: true, title, body, label, confirmText, cancelText, danger, resolve })
  })
}

export function settleConfirm(answer) {
  const resolve = confirmState.resolve
  confirmState.resolve = null
  confirmState.open = false
  resolve?.(answer)
}

/** A route guard that asks before leaving: `mayLeave` → true, or a promise of the answer. The router
 * runs its guards again when it redirects (as when an entry gets the word list's filters): what was
 * agreed to is not asked twice. */
export function leaveGuard(mayLeave) {
  let agreed = null // the navigation that was let through
  return async (to) => {
    if (agreed && to.redirectedFrom === agreed) return true
    const ok = await mayLeave()
    agreed = ok ? to : null
    return ok
  }
}
