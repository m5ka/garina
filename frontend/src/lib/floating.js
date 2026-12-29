// A list that floats under (or above) a field: rendered in <body> so scrolling containers don't
// clip it, closed by a click elsewhere, by scrolling the page or by resizing the window.
// Shared by AppDropdown (pick one of a list) and AppCombobox (type, with suggestions).
import { computed, onBeforeUnmount, ref, watch } from 'vue'

export function useFloatingMenu(anchor, menu, { onClose, minWidth = 160 } = {}) {
  const open = ref(false)
  const pos = ref({ top: 0, left: 0, width: 0, maxHeight: 280, up: false })

  function place() {
    const r = anchor.value?.getBoundingClientRect()
    if (!r) return
    const below = window.innerHeight - r.bottom - 8
    const above = r.top - 8
    const up = below < 200 && above > below
    const width = Math.max(r.width, minWidth)
    pos.value = {
      left: Math.max(8, Math.min(r.left, document.documentElement.getBoundingClientRect().width - width - 8) /* beside the scrollbar, not under it */),
      width,
      top: up ? undefined : r.bottom,
      bottom: up ? window.innerHeight - r.top : undefined,
      maxHeight: Math.min(320, up ? above : below),
      up,
    }
  }
  const style = computed(() => ({
    left: `${pos.value.left}px`,
    width: `${pos.value.width}px`,
    top: pos.value.top != null ? `${pos.value.top}px` : undefined,
    bottom: pos.value.bottom != null ? `${pos.value.bottom}px` : undefined,
    maxHeight: `${pos.value.maxHeight}px`,
  }))

  // Above everything (a popover): even the scrollbar of a dialog it is in, which some browsers
  // draw over all that the dialog holds. When to close it is still decided here.
  watch(menu, (el) => {
    if (!el) return
    el.popover = 'manual'
    el.showPopover()
  }, { flush: 'post' })

  function onOutside(e) {
    if (anchor.value?.contains(e.target) || menu.value?.contains(e.target)) return
    hide()
  }
  function onScroll(e) {
    if (menu.value?.contains(e.target)) return
    hide()
  }
  function show() {
    place()
    if (open.value) return
    open.value = true
    document.addEventListener('pointerdown', onOutside, true)
    window.addEventListener('scroll', onScroll, true)
    window.addEventListener('resize', hide)
  }
  function hide() {
    if (!open.value) return
    open.value = false
    document.removeEventListener('pointerdown', onOutside, true)
    window.removeEventListener('scroll', onScroll, true)
    window.removeEventListener('resize', hide)
    onClose?.()
  }
  onBeforeUnmount(hide)
  return { open, pos, style, place, show, hide }
}

/** Lower case without accents: “Koiné” matches “koine”. */
export const fold = (s) => String(s ?? '').normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
