// When the layout around them changes, things go smoothly from where they were to where they are now.
// Unlike a view transition (see morph), this also works below an open dialog, and the page stays live.
const TIMING = { duration: 320, easing: 'cubic-bezier(0.2, 0, 0, 1)' }
let running = []

/** Call it before the change, and what it returns after it. `find` says what moves, and is asked both
 * times: () → [{ el, size?, fade? }]. `size`: its width, height and font size change too, not only its
 * place. `fade`: its contents are others now, and appear while it moves
 * up or down. */
export function glide(find) {
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return () => {}
  const measure = () => find().filter((t) => t.el).map((t) => {
    const { left, top, bottom, width, height } = t.el.getBoundingClientRect()
    return { ...t, left, top, bottom, width, height, fontSize: getComputedStyle(t.el).fontSize }
  })
  const before = new Map(measure().map((t) => [t.el, t])) // (in the middle of a movement: where it is by now)
  return () => {
    for (const a of running) a.cancel()
    running = measure().map((now) => {
      const was = before.get(now.el)
      const from = {}
      const to = {}
      // what was out of sight does not come flying in
      const seen = was && was.bottom > 0 && was.top < innerHeight && was.top > -innerHeight
      if (seen) {
        from.translate = `${now.fade ? 0 : was.left - now.left}px ${was.top - now.top}px`
        to.translate = '0px 0px'
      }
      if (now.fade || !seen) {
        from.opacity = 0
        to.opacity = 1
      }
      if (now.size && seen) {
        // the margins make up for the difference, so that nothing around it notices
        const sized = (t) => ({
          flex: 'none',
          minHeight: '0px',
          width: `${t.width}px`,
          height: `${t.height}px`,
          marginRight: `${now.width - t.width}px`,
          marginBottom: `${now.height - t.height}px`,
          fontSize: t.fontSize,
        })
        Object.assign(from, sized(was))
        Object.assign(to, sized(now))
      }
      return now.el.animate([from, to], TIMING)
    })
  }
}
