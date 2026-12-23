// Features: F05 History scores, F06 Report outcome. A failed audit never has a score.
import type { Report } from '../types.ts'

interface ScoredJob {
  status: string
  overallUxScore?: number
  uxScore?: number
}

/** A job's score, or undefined when there is none to show. A FAILED job is stored as 0. */
export function jobScore(job: ScoredJob): number | undefined {
  return job.status === 'FAILED' ? undefined : (job.overallUxScore ?? job.uxScore)
}

/** Mean score of the jobs that have one; null when none does. */
export function averageScore(jobs: ScoredJob[]): number | null {
  const scores = jobs.map(jobScore).filter((v): v is number => typeof v === 'number')
  return scores.length ? scores.reduce((a, b) => a + b, 0) / scores.length : null
}

/** Personas whose own run failed. The worker writes these with a score of 0. */
export function failedPersonas(reports: Report[]): string[] {
  return reports.filter((r) => r.status === 'FAILED').map((r) => r.personaId)
}

/** True when no persona completed, including when there are no reports at all. */
export function isAuditFailed(reports: Report[]): boolean {
  return reports.every((r) => r.status === 'FAILED')
}

/** The report to open first: a completed one if there is any. */
export function initialReport(reports: Report[]): Report | undefined {
  return reports.find((r) => r.status !== 'FAILED') ?? reports[0]
}
