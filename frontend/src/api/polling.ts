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

/** A non-OK answer from the jobs API, other than 401. */
export class HttpError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'HttpError'
    this.status = status
  }
}

/** The part of GET /jobs/{id} that decides whether to keep polling. */
export interface PollResult {
  status?: string
  reports: Report[]
}

/**
 * Polls until the job finishes or every persona has reported. An error thrown by
 * `fetchOnce` (network, unreadable response, HttpError such as 429 or 5xx) is
 * tolerated unless it repeats. An expired session, 403, 404 or `isCancelled`
 * ends the poll at once.
 */
export async function pollForReports(
  fetchOnce: () => Promise<PollResult>,
  expected: number,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)),
  isCancelled: () => boolean = () => false,
): Promise<Report[]> {
  let failures = 0
  for (let attempt = 0; attempt < POLL_MAX_ATTEMPTS; attempt++) {
    await sleep(POLL_INTERVAL_MS)
    if (isCancelled()) throw new Error('Polling cancelled')
    let result: PollResult
    try {
      result = await fetchOnce()
    } catch (error) {
      if (error instanceof SessionExpiredError) throw error
      const status = error instanceof HttpError ? error.status : undefined
      if (status === 403 || status === 404) throw error
      console.warn(`Report poll failed: ${describeError(error)}`)
      if (++failures >= MAX_CONSECUTIVE_FAILURES) {
        const what = status ? `The server kept returning an error (HTTP ${status})` : 'Lost contact with the server'
        throw new Error(`${what} while waiting for the audit. Check Status & History later.`, { cause: error })
      }
      continue
    }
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
