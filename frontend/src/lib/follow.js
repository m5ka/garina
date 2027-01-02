// Where the editor's preview scrolls to, so that it shows what is being written. All heights are
// on the screen, except those in the preview (`to`), which are from the top of its contents.

/** A height in the text → that in the preview. points: [{ from, to }], the heights that belong
 * together; between two of them, as far along as in the text. */
export function across(points, y) {
  let a = points[0]
  for (const b of points) {
    if (b.from > y) return b.from > a.from && y > a.from ? a.to + (b.to - a.to) * (y - a.from) / (b.from - a.from) : a.to
    a = b
  }
  return a.to
}

/**
 * The height at which text and preview are level: the middle of what is seen of the text, but
 * towards its beginning the top and towards its end the bottom, so that the preview gets to both ends.
 * text: { top, bottom } of all of it, seen: of the part on the screen.
 */
export function levelAt(text, seen) {
  const half = (seen.bottom - seen.top) / 2
  const above = Math.max(0, seen.top - text.top)
  const below = Math.max(0, text.bottom - seen.bottom)
  const ramp = Math.min(half, (above + below) / 2)
  if (!ramp) return seen.top
  if (above < ramp) return seen.top + half * above / ramp
  if (below < ramp) return seen.bottom - half * below / ramp
  return seen.top + half
}

/** The preview's scrollTop. pane: { top, bottom } of the part of it on the screen; cursor: the
 * height of the text cursor, if it is on the screen: what it is in stays in view. */
export function followTo({ points, text, seen, pane, cursor = null }) {
  const level = levelAt(text, seen)
  const top = across(points, level) - (level - pane.top)
  if (cursor == null) return Math.max(0, top)
  const height = pane.bottom - pane.top
  const margin = Math.min(64, height / 4)
  const at = across(points, cursor)
  return Math.max(0, Math.min(Math.max(top, at - height + margin), at - margin))
}
