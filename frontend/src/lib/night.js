// The Oderian day is a night, from one dusk to the next. (By itself, without the astronomy that the
// rest of the calendar needs: see calendar.js.)
import { onBeforeUnmount, onMounted, ref } from 'vue'

const DAY = 864e5 // in milliseconds
/** When one night ends and the next begins, by the visitor's clock. The calendar itself only says dusk:
 * one hour for the whole year is a simplification of this site. */
export const DUSK_HOUR = 18

/** The night it is by the visitor's clock, as a number: the days from 1970-01-01 to the common date on
 * which it began. Until dusk, that is still the day before. */
export function nightAt(date) {
  const day = Date.UTC(date.getFullYear(), date.getMonth(), date.getDate()) / DAY
  return date.getHours() < DUSK_HOUR ? day - 1 : day
}

/** That common date, as the server knows the night by: "2026-12-30". */
export const nightDate = (night) => new Date(night * DAY).toISOString().slice(0, 10)
export const nightOf = (date) => Date.parse(date) / DAY

/** The time, for a component: a ref that changes as each minute begins, so also at dusk. */
export function useNow() {
  const now = ref(new Date())
  let timer
  function tick() {
    now.value = new Date()
    timer = setTimeout(tick, 60_000 - (Date.now() % 60_000) + 20)
  }
  // (a tab in the background may be woken late)
  const onShow = () => { if (!document.hidden) { clearTimeout(timer); tick() } }
  onMounted(() => { tick(); document.addEventListener('visibilitychange', onShow) })
  onBeforeUnmount(() => { clearTimeout(timer); document.removeEventListener('visibilitychange', onShow) })
  return now
}
