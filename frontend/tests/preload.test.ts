// Tests for replay screenshot preloading (R1, R2).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { createImagePreloader, screenshotUrls, MAX_IN_FLIGHT } from '../src/media/preload.ts'
import type { Report } from '../src/types.ts'

const report = (personaId: string, ...urls: (string | undefined)[]): Report => ({
  jobId: 'j1',
  personaId,
  status: 'COMPLETED',
  uxScore: 50,
  videoKey: null,
  summary: '',
  steps: urls.map((screenshotUrl, i) => ({
    stepNumber: i + 1,
    screenshotKey: `reports/j1/${personaId}/step_${i + 1}.png`,
    screenshotUrl,
    thought: '',
    action: { type: 'click', elementId: 1 },
    frictionSeverity: 'LOW',
    issueDescription: '',
    recommendation: '',
  })),
})

function harness(limit?: number) {
  const images: { src: string; onload: null | (() => void); onerror: null | (() => void) }[] = []
  const preloader = createImagePreloader(() => {
    const img = { src: '', onload: null, onerror: null }
    images.push(img)
    return img
  }, limit)
  return {
    preloader,
    images,
    requested: () => images.map((i) => i.src),
    finish: (n: number) => images[n].onload!(),
    fail: (n: number) => images[n].onerror!(),
  }
}

test('R1: the active persona comes first, then the others, with the exact step URLs', () => {
  const reports = [report('a', 'a1?sig=%2F', 'a2'), report('b', 'b1', undefined, ''), report('c', 'c1')]
  assert.deepEqual(screenshotUrls(reports, 'b'), ['b1', 'a1?sig=%2F', 'a2', 'c1'])
  assert.deepEqual(screenshotUrls(reports, undefined), ['a1?sig=%2F', 'a2', 'b1', 'c1'])
})

test('R1: a URL is never loaded twice, also after finishing or stopping', () => {
  const h = harness()
  h.preloader.load(['a', 'b', 'a'])
  h.finish(0)
  h.preloader.load(['b', 'a'])
  h.preloader.stop()
  h.preloader.load(['a', 'b'])
  assert.deepEqual(h.requested(), ['a', 'b'])
})

test('R1: refreshed URLs replace the queued old ones', () => {
  const h = harness(1)
  h.preloader.load(['old1', 'old2', 'old3'])
  h.preloader.load(['new1', 'new2'])
  h.finish(0)
  h.finish(1)
  assert.deepEqual(h.requested(), ['old1', 'new1', 'new2'])
})

test('R1: switching persona moves its queued screenshots to the front', () => {
  const h = harness(1)
  h.preloader.load(['a1', 'a2', 'b1'])
  h.preloader.load(['b1', 'a1', 'a2'])
  h.finish(0)
  assert.deepEqual(h.requested(), ['a1', 'b1'])
})

test('R1: a failed image is harmless, is not retried and frees its slot', () => {
  const h = harness(1)
  h.preloader.load(['a', 'b'])
  assert.doesNotThrow(() => h.fail(0))
  h.preloader.load(['a', 'b'])
  assert.deepEqual(h.requested(), ['a', 'b'])
})

test('R2: only a limited number of images is in flight', () => {
  const h = harness()
  const urls = Array.from({ length: MAX_IN_FLIGHT + 3 }, (_, i) => `u${i}`)
  h.preloader.load(urls)
  assert.equal(MAX_IN_FLIGHT, 4)
  assert.equal(h.images.length, MAX_IN_FLIGHT)
  h.finish(2)
  assert.equal(h.images.length, MAX_IN_FLIGHT + 1)
})

test('R2: after stop, no further image starts', () => {
  const h = harness(2)
  h.preloader.load(['a', 'b', 'c', 'd'])
  h.preloader.stop()
  h.finish(0)
  h.fail(1)
  assert.deepEqual(h.requested(), ['a', 'b'])
})

test('R2: images still loading after stop keep counting against the limit', () => {
  const h = harness(2)
  h.preloader.load(['a', 'b'])
  h.preloader.stop()
  h.preloader.load(['c'])
  assert.deepEqual(h.requested(), ['a', 'b'])
  h.finish(0)
  assert.deepEqual(h.requested(), ['a', 'b', 'c'])
})
