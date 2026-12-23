// Tests for report polling and partial-result detection (R4).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { MAX_CONSECUTIVE_FAILURES, missingPersonas, pollForReports, POLL_INTERVAL_MS, POLL_MAX_ATTEMPTS } from '../src/api/polling.ts'
import type { PollResult } from '../src/api/polling.ts'
import { SessionExpiredError } from '../src/api/session.ts'
import type { Report } from '../src/types.ts'

const reports = (...ids: string[]) => ids.map((personaId) => ({ personaId }) as Report)

function poll(answer: (attempt: number) => PollResult | null, expected = 4) {
  let attempt = 0
  let waited = 0
  const done = pollForReports(async () => answer(++attempt), expected, async (ms) => {
    waited += ms
  })
  return { done, stats: () => ({ attempt, waited }) }
}

test('R4: the ceiling covers two 420 s rounds plus finalising', () => {
  assert.ok(POLL_INTERVAL_MS * POLL_MAX_ATTEMPTS >= 15 * 60 * 1000)
})

test('R4: a job finishing after 860 s is still picked up', async () => {
  const run = poll((n) => ({ status: n * 4 >= 860 ? 'COMPLETED' : 'RUNNING', reports: reports('a') }))
  assert.equal((await run.done).length, 1)
  assert.equal(run.stats().waited, 860_000)
})

test('R4: polling gives up at the ceiling', async () => {
  const run = poll(() => ({ status: 'RUNNING', reports: [] }))
  await assert.rejects(run.done, /timed out/)
  assert.equal(run.stats().attempt, POLL_MAX_ATTEMPTS)
})

test('R4: non-OK responses are skipped and all reports end the poll early', async () => {
  const run = poll((n) => (n < 3 ? null : { status: 'RUNNING', reports: reports('a', 'b') }), 2)
  assert.equal((await run.done).length, 2)
  assert.equal(run.stats().attempt, 3)
})

test('R4: a partial result names the missing personas', () => {
  assert.deepEqual(missingPersonas(['a', 'b', 'c'], reports('b')), ['a', 'c'])
  assert.deepEqual(missingPersonas(['a'], reports('a')), [])
  assert.deepEqual(missingPersonas(undefined, reports('a')), [])
})

test('R4: isolated failures do not end the poll', async () => {
  const run = poll((n) => {
    if (n % 2) throw new TypeError('Failed to fetch')
    return { status: n >= 20 ? 'COMPLETED' : 'RUNNING', reports: [] }
  })
  assert.deepEqual(await run.done, [])
  assert.equal(run.stats().attempt, 20)
})

test('R4: several consecutive failures stop with a clear error', async () => {
  const run = poll(() => {
    throw new SyntaxError('Unexpected token <')
  })
  await assert.rejects(run.done, /Lost contact with the server/)
  assert.equal(run.stats().attempt, MAX_CONSECUTIVE_FAILURES)
})

test('R4: an expired session ends the poll at once', async () => {
  const run = poll(() => {
    throw new SessionExpiredError()
  })
  await assert.rejects(run.done, /Session expired/)
  assert.equal(run.stats().attempt, 1)
})

test('R4: a cancelled poll sends no further requests', async () => {
  let calls = 0
  const done = pollForReports(
    async () => {
      calls++
      return { status: 'RUNNING', reports: [] }
    },
    1,
    async () => {},
    () => calls >= 2,
  )
  await assert.rejects(done, /cancelled/)
  assert.equal(calls, 2)
})
