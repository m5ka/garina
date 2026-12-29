// Whether the backend can be reached. Every request goes through `reach`; once one finds no backend,
// `connection.lost` is true (ConnectionNotice.vue shows it) until the backend answers again.
import { reactive } from 'vue'

const SLOW = 8000 // a request taking longer than this: is the backend still there?
const RETRY = 3000
const SHOWN = 5000 // the notice stays at least this long, so that a short interruption is not missed

export const connection = reactive({ lost: false })

// what the web server in front (Caddy, or Vite in development) answers when the backend does not
const isGateway = (status) => status >= 502 && status <= 504
const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

async function answers() {
  try {
    const res = await fetch('/api/auth/session', { cache: 'no-store', signal: AbortSignal.timeout(SLOW) })
    return !isGateway(res.status)
  } catch {
    return false
  }
}

async function lose() {
  if (connection.lost) return
  connection.lost = true
  const since = Date.now()
  do await wait(RETRY)
  while (!(await answers()))
  await wait(SHOWN - (Date.now() - since))
  connection.lost = false
}

export async function checkConnection() {
  if (!connection.lost && !(await answers())) lose()
}

// fetch, noticing when there is no connection
export async function reach(url, options) {
  const slow = setTimeout(checkConnection, SLOW)
  try {
    const res = await fetch(url, options)
    if (isGateway(res.status)) lose()
    return res
  } catch (e) {
    if (!options?.signal?.aborted) lose()
    throw e
  } finally {
    clearTimeout(slow)
  }
}

globalThis.window?.addEventListener('offline', checkConnection)
