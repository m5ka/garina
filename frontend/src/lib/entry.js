// An entry can be asked for shortly before it is shown, so that it is there at once.
import { api } from './api.js'

let ahead = null // { id, entry: a promise }

export function fetchAhead(id) {
  ahead = { id: Number(id), entry: api.get(`/entries/${id}`) }
  return ahead.entry
}
/** The entry with this number: the one fetched ahead, once, or else from the server. */
export function getEntry(id) {
  const { entry } = ahead?.id === Number(id) ? ahead : { entry: api.get(`/entries/${id}`) }
  ahead = null
  return entry
}
