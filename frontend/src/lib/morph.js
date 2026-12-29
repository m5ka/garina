// Things on the page turn into others while the rest cross-fades (a view transition): the word of
// a row into the head of its entry, a thumbnail into the picture. `kind` is what the styles know
// the movement by, as [data-morph] on the page for as long as it lasts.
const named = new Set()
let latest = null

function clear() {
  for (const el of named) el.style.viewTransitionName = ''
  named.clear()
}
function mark(elements) {
  for (const [name, el] of Object.entries(elements || {})) {
    if (!el) continue
    el.style.viewTransitionName = name
    named.add(el)
  }
}

export const canMorph = () => !!document.startViewTransition && !matchMedia('(prefers-reduced-motion: reduce)').matches

/** `change` updates the page (it may be async). `from` and `to` say what moves, before and after it:
 * () → { name: element }, the same name for what turns into each other. What has no counterpart fades. */
export async function morph(kind, change, from, to) {
  if (!canMorph()) return change()
  clear() // of a movement this one interrupts
  document.documentElement.dataset.morph = kind
  mark(from())
  const transition = latest = document.startViewTransition(async () => {
    clear()
    await change()
    mark(to())
  })
  transition.ready.catch(() => {}) // interrupted by another: that one goes on from here
  await transition.finished.catch(() => {})
  if (latest !== transition) return
  clear()
  delete document.documentElement.dataset.morph
}
