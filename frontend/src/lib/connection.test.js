import { test } from 'node:test'
import assert from 'node:assert/strict'
import { connection, reach } from './connection.js'

const settle = () => new Promise((resolve) => setImmediate(resolve))

test('the notice comes once, stays a while, and goes when the backend answers', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  const pass = async (ms) => { t.mock.timers.tick(ms); await settle() }
  let status = 502
  let pings = 0
  t.mock.method(globalThis, 'fetch', async (url) => {
    if (url === '/api/auth/session') pings++
    if (!status) throw new TypeError('Failed to fetch')
    return { status }
  })

  await Promise.all([reach('/api/a'), reach('/api/b')])
  assert.equal(connection.lost, true)
  await pass(3000)
  assert.equal(pings, 1) // two failures, one check
  assert.equal(connection.lost, true)
  status = 200
  await pass(3000)
  await pass(1)
  assert.equal(connection.lost, false)

  // a short interruption is shown for 5 seconds all the same
  status = 0
  await assert.rejects(reach('/api/a'))
  status = 200
  await pass(3000)
  assert.equal(connection.lost, true)
  await pass(2000)
  assert.equal(connection.lost, false)
})

test('errors of the backend itself and cancelled requests are not a lost connection', async (t) => {
  t.mock.method(globalThis, 'fetch', async (url, { signal } = {}) => {
    signal?.throwIfAborted()
    return { status: 500 }
  })
  await reach('/api/a')
  await assert.rejects(reach('/api/a', { signal: AbortSignal.abort() }))
  assert.equal(connection.lost, false)
})

test('a request without an answer is noticed', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout', 'Date'] })
  t.mock.method(globalThis, 'fetch', (url) => (
    url === '/api/auth/session' ? Promise.reject(new TypeError()) : new Promise(() => {})
  ))
  reach('/api/a')
  t.mock.timers.tick(8000)
  await settle()
  assert.equal(connection.lost, true)
})
