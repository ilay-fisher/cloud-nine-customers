// Features: F06 Report polling and partial-result detection.
import type { Report } from '../types.ts'
import { describeError, SessionExpiredError } from './session.ts'

export const POLL_INTERVAL_MS = 4000
/**
 * 15 minutes. The state machine runs at most 3 personas at once with a 420 s
 * timeout each, so a 4-persona job can take 840 s plus finalising.
 */
export const POLL_MAX_ATTEMPTS = 225
/** Rejected requests or unreadable responses in a row before polling gives up. */
export const MAX_CONSECUTIVE_FAILURES = 5

/** The part of GET /jobs/{id} that decides whether to keep polling. */
export interface PollResult {
  status?: string
  reports: Report[]
}

/**
 * Polls until the job finishes or every persona has reported. `fetchOnce` returns
 * null for a non-OK response. A thrown error is tolerated unless it repeats; an
 * expired session or `isCancelled` ends the poll at once.
 */
export async function pollForReports(
  fetchOnce: () => Promise<PollResult | null>,
  expected: number,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)),
  isCancelled: () => boolean = () => false,
): Promise<Report[]> {
  let failures = 0
  for (let attempt = 0; attempt < POLL_MAX_ATTEMPTS; attempt++) {
    await sleep(POLL_INTERVAL_MS)
    if (isCancelled()) throw new Error('Polling cancelled')
    let result: PollResult | null
    try {
      result = await fetchOnce()
    } catch (error) {
      if (error instanceof SessionExpiredError) throw error
      console.warn(`Report poll failed: ${describeError(error)}`)
      if (++failures >= MAX_CONSECUTIVE_FAILURES) {
        throw new Error('Lost contact with the server while waiting for the audit. Check Status & History later.', {
          cause: error,
        })
      }
      continue
    }
    if (!result) continue
    failures = 0
    if (result.status === 'COMPLETED' || result.status === 'FAILED' || result.reports.length >= expected) {
      return result.reports
    }
  }
  throw new Error('Audit timed out while waiting for Fargate workers')
}

/** Requested personas that have no report. */
export function missingPersonas(requested: readonly string[] | undefined, reports: Report[]): string[] {
  return (requested ?? []).filter((id) => !reports.some((r) => r.personaId === id))
}

/** Message for a history job whose report list is empty. */
export function noReportsMessage(status: string, jobId: string, missingNames: string[]): string {
  if (status !== 'COMPLETED' && status !== 'FAILED') return `No reports available yet for ${jobId}.`
  const outcome = status === 'FAILED' ? 'failed' : 'finished'
  const names = missingNames.length ? ` No report from: ${missingNames.join(', ')}.` : ''
  return `Audit ${jobId} ${outcome} with no reports.${names}`
}
