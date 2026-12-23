// Tests for presigned media URL recovery (R1-R3).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, readdirSync } from 'node:fs'
import { createMediaRefresher, mediaView, mergeReports, RETRY_WINDOW_MS } from '../src/media/mediaRefresh.ts'
import type { MediaSnapshot } from '../src/media/mediaRefresh.ts'
import type { Report } from '../src/types.ts'

const report = (personaId: string, url: string): Report => ({
  jobId: 'j1',
  personaId,
  status: 'COMPLETED',
  uxScore: 50,
  videoKey: null,
  summary: '',
  steps: [
    {
      stepNumber: 1,
      screenshotKey: `reports/j1/${personaId}/step_1.png`,
      screenshotUrl: url,
      thought: '',
      action: { type: 'click', elementId: 1 },
      frictionSeverity: 'LOW',
      issueDescription: '',
      recommendation: '',
    },
  ],
})

function harness() {
  const calls: string[] = []
  const applied: Report[][] = []
  const errors: unknown[] = []
  let snapshot: MediaSnapshot = {}
  let pending: { resolve: (r: Report[]) => void; reject: (e: unknown) => void } | null = null
  let time = 0
  const refresher = createMediaRefresher({
    fetchReports: (jobId) => {
      calls.push(jobId)
      return new Promise<Report[]>((resolve, reject) => {
        pending = { resolve, reject }
      })
    },
    apply: (r) => applied.push(r),
    onChange: (s) => {
      snapshot = s
    },
    onError: (e) => errors.push(e),
    now: () => time,
  })
  const settle = () => new Promise((r) => setImmediate(r))
  return {
    refresher,
    calls,
    applied,
    errors,
    state: (key: string) => snapshot[key],
    advance: (ms: number) => {
      time += ms
    },
    resolve: async (r: Report[]) => {
      pending!.resolve(r)
      await settle()
    },
    reject: async (e: unknown) => {
      pending!.reject(e)
      await settle()
    },
  }
}

test('R1: no source file builds a direct S3 URL', () => {
  const root = new URL('../src/', import.meta.url)
  for (const name of readdirSync(root, { recursive: true, encoding: 'utf8' })) {
    if (!/\.tsx?$/.test(name)) continue
    const source = readFileSync(new URL(name, root), 'utf8')
    assert.doesNotMatch(source, /REPORTS_BASE_URL|s3[.-][a-z0-9-]*\.?amazonaws\.com\/?\$\{|cloud-nine-reports/, name)
  }
})

test('R2: a load error refetches once and remounts the failed media', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  assert.equal(h.state('a')?.status, 'refreshing')
  await h.resolve([report('p', 'fresh')])
  assert.deepEqual(h.calls, ['j1'])
  assert.equal(h.applied.length, 1)
  assert.deepEqual(h.state('a'), { status: 'ok', attempt: 1 })
})

test('R2: simultaneous failures share one refetch', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  h.refresher.fail('j1', 'b')
  h.refresher.fail('j1', 'a')
  await h.resolve([])
  assert.equal(h.calls.length, 1)
  assert.equal(h.state('a')?.status, 'ok')
  assert.equal(h.state('b')?.status, 'ok')
})

test('R2: failing again after a refresh is final, with no further requests', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  await h.resolve([])
  h.refresher.fail('j1', 'a')
  h.refresher.fail('j1', 'a')
  assert.equal(h.state('a')?.status, 'failed')
  assert.equal(h.calls.length, 1)
})

test('R2: Retry asks for one more refetch', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  await h.resolve([])
  h.refresher.fail('j1', 'a')
  h.refresher.retry('j1', 'a')
  assert.equal(h.state('a')?.status, 'refreshing')
  await h.resolve([])
  assert.equal(h.calls.length, 2)
  h.refresher.fail('j1', 'a')
  assert.equal(h.state('a')?.status, 'failed')
  assert.equal(h.calls.length, 2)
})

test('R2: a link that expires again much later is refreshed again', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  await h.resolve([])
  h.advance(RETRY_WINDOW_MS + 1)
  h.refresher.fail('j1', 'a')
  assert.equal(h.state('a')?.status, 'refreshing')
  assert.equal(h.calls.length, 2)
})

test('R2: a response that arrives after a job switch is ignored', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  h.refresher.reset()
  await h.resolve([report('p', 'stale')])
  assert.equal(h.applied.length, 0)
  assert.equal(h.state('a'), undefined)
})

test('R2: a failed refetch shows unavailable and reports the error, even after a job switch', async () => {
  const h = harness()
  h.refresher.fail('j1', 'a')
  await h.reject(new Error('boom'))
  assert.equal(h.state('a')?.status, 'failed')
  h.refresher.retry('j1', 'a')
  h.refresher.reset()
  await h.reject(new Error('Session expired. Please sign in again.'))
  assert.equal(h.errors.length, 2)
})

test('R2: merging fresh reports keeps order and personas missing from the response', () => {
  const merged = mergeReports([report('one', 'old1'), report('two', 'old2')], [report('two', 'new2')])
  assert.deepEqual(
    merged.map((r) => [r.personaId, r.steps[0].screenshotUrl]),
    [
      ['one', 'old1'],
      ['two', 'new2'],
    ],
  )
})

test('R3: a key without a URL is unavailable, never a broken image', () => {
  assert.equal(mediaView(undefined, undefined), 'unavailable')
  assert.equal(mediaView('', { status: 'ok', attempt: 1 }), 'unavailable')
  assert.equal(mediaView('https://x', undefined), 'media')
  assert.equal(mediaView('https://x', { status: 'failed', attempt: 1 }), 'unavailable')
  assert.equal(mediaView(undefined, { status: 'refreshing', attempt: 0 }), 'refreshing')
})
