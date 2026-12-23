// Features: F06 Report polling and partial-result detection.
import type { Report } from '../types.ts'

export const POLL_INTERVAL_MS = 4000
/**
 * 15 minutes. The state machine runs at most 3 personas at once with a 420 s
 * timeout each, so a 4-persona job can take 840 s plus finalising.
 */
export const POLL_MAX_ATTEMPTS = 225

/** The part of GET /jobs/{id} that decides whether to keep polling. */
export interface PollResult {
  status?: string
  reports: Report[]
}

/**
 * Polls until the job finishes or every persona has reported. `fetchOnce` returns
 * null for a transient failure and throws to abort.
 */
export async function pollForReports(
  fetchOnce: () => Promise<PollResult | null>,
  expected: number,
  sleep: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)),
): Promise<Report[]> {
  for (let attempt = 0; attempt < POLL_MAX_ATTEMPTS; attempt++) {
    await sleep(POLL_INTERVAL_MS)
    const result = await fetchOnce()
    if (!result) continue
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
