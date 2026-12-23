// Tests for how failed audits and failed personas are scored and selected (F1, F2).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { averageScore, failedPersonas, initialReport, isAuditFailed, jobScore } from '../src/report/outcome.ts'
import type { Report } from '../src/types.ts'

const report = (personaId: string, status: Report['status'], uxScore = 0) => ({ personaId, status, uxScore }) as Report

test('F1: a failed job has no score, a completed 0 does', () => {
  assert.equal(jobScore({ status: 'FAILED', overallUxScore: 0 }), undefined)
  assert.equal(jobScore({ status: 'COMPLETED', overallUxScore: 0 }), 0)
  assert.equal(jobScore({ status: 'COMPLETED', uxScore: 70 }), 70)
  assert.equal(jobScore({ status: 'RUNNING' }), undefined)
})

test('F1: averages leave failed jobs out and are empty without scores', () => {
  assert.equal(
    averageScore([
      { status: 'COMPLETED', overallUxScore: 80 },
      { status: 'FAILED', overallUxScore: 0 },
      { status: 'COMPLETED', overallUxScore: 0 },
    ]),
    40,
  )
  assert.equal(averageScore([{ status: 'FAILED', overallUxScore: 0 }]), null)
  assert.equal(averageScore([]), null)
})

test('F2: an audit failed when it has no reports or only failed ones', () => {
  assert.equal(isAuditFailed([]), true)
  assert.equal(isAuditFailed([report('a', 'FAILED'), report('b', 'FAILED')]), true)
  assert.equal(isAuditFailed([report('a', 'FAILED'), report('b', 'COMPLETED')]), false)
})

test('F2: failed personas are named and a completed one is selected first', () => {
  const reports = [report('a', 'FAILED'), report('b', 'COMPLETED'), report('c', 'FAILED')]
  assert.deepEqual(failedPersonas(reports), ['a', 'c'])
  assert.equal(initialReport(reports)?.personaId, 'b')
  assert.equal(initialReport([report('a', 'FAILED')])?.personaId, 'a')
  assert.equal(initialReport([]), undefined)
})
