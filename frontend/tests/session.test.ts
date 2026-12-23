// Tests for session expiry handling and audits that produced no reports.
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createExpiry, createSessionLife, SESSION_EXPIRED, SessionExpiredError } from '../src/api/session.ts'
import { noReportsMessage } from '../src/api/polling.ts'

test('a 401 for the current token clears the session', () => {
  let cleared = 0
  const expired = createExpiry(() => 'a', () => cleared++)
  assert.ok(expired('a') instanceof SessionExpiredError)
  assert.equal(cleared, 1)
})

test('a late 401 for an earlier user never clears the next session', () => {
  let cleared = 0
  const expired = createExpiry(() => 'b', () => cleared++)
  assert.ok(expired('a') instanceof SessionExpiredError)
  assert.equal(cleared, 0)
})

test('a finished job with no reports says so and names the personas', () => {
  assert.equal(noReportsMessage('FAILED', 'j1', ['A', 'B']), 'Audit j1 failed with no reports. No report from: A, B.')
  assert.equal(noReportsMessage('COMPLETED', 'j1', []), 'Audit j1 finished with no reports.')
})

test('only a running job is "not available yet"', () => {
  assert.equal(noReportsMessage('RUNNING', 'j1', ['A']), 'No reports available yet for j1.')
})

test('a session ends once, with its notice', () => {
  const notices: string[] = []
  const life = createSessionLife((n) => notices.push(n), () => false)
  life.endIfSignedOut()
  life.endIfSignedOut()
  life.end()
  assert.deepEqual(notices, [SESSION_EXPIRED])
  assert.equal(life.isOver(), true)
})

test('a replaced dashboard cannot end the next session', () => {
  const notices: string[] = []
  const life = createSessionLife((n) => notices.push(n), () => false)
  life.mount()()
  life.endIfSignedOut()
  assert.deepEqual(notices, [])
  assert.equal(life.isOver(), true)
})
