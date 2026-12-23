// Features: F06 Report & Media. Recovery for expired presigned media URLs.
// The reports bucket is private, so screenshots and video only load through the
// short-lived URLs returned by GET /jobs/{id}. A load error refetches them once.
import { describeError, SessionExpiredError } from '../api/session.ts'
import type { Report } from '../types.ts'

/** A second failure within this window of a refresh is treated as permanent. */
export const RETRY_WINDOW_MS = 60_000

/** Recovery state of one media item, keyed by its S3 object key. */
export interface MediaState {
  status: 'ok' | 'refreshing' | 'failed'
  /** Bumped on each refresh so the element remounts even if the URL is unchanged. */
  attempt: number
  /** Why the last refresh failed, safe to display. */
  error?: string
}

export type MediaSnapshot = Record<string, MediaState | undefined>

interface MediaRefresherDeps {
  fetchReports: (jobId: string) => Promise<Report[]>
  apply: (fresh: Report[], failedKeys: ReadonlySet<string>) => void
  onChange: (snapshot: MediaSnapshot) => void
  onError: (error: unknown) => void
  log?: (message: string) => void
  now?: () => number
}

/**
 * Coordinates URL refreshes for the report on screen: simultaneous failures share
 * one request, and responses that predate reset() are never applied.
 */
export function createMediaRefresher({ fetchReports, apply, onChange, onError, log = console.error, now = Date.now }: MediaRefresherDeps) {
  let states: MediaSnapshot = {}
  let refreshedAt: Record<string, number> = {}
  let waiting = new Set<string>()
  let inFlight = false
  let epoch = 0

  const set = (key: string, status: MediaState['status'], bump = 0, error?: string) => {
    states = { ...states, [key]: { status, attempt: (states[key]?.attempt ?? 0) + bump, ...(error ? { error } : {}) } }
    onChange(states)
  }

  const request = async (jobId: string, key: string) => {
    waiting.add(key)
    set(key, 'refreshing')
    if (inFlight) return
    inFlight = true
    const startedAt = epoch
    try {
      const fresh = await fetchReports(jobId)
      if (startedAt !== epoch) return
      apply(fresh, new Set(waiting))
      for (const k of waiting) {
        refreshedAt[k] = now()
        set(k, 'ok', 1)
      }
    } catch (error) {
      let reason: string | undefined
      if (!(error instanceof SessionExpiredError)) {
        reason = describeError(error)
        log(`Media URL refresh failed for job ${jobId}: ${reason}`)
      }
      // Reported even when stale: an expired session must still reach the login screen.
      onError(error)
      if (startedAt !== epoch) return
      for (const k of waiting) set(k, 'failed', 0, reason)
    }
    waiting = new Set()
    inFlight = false
  }

  return {
    /** Call when an image or video element fires its error event. */
    fail(jobId: string, key: string) {
      const status = states[key]?.status
      if (status === 'failed' || status === 'refreshing') return
      if (key in refreshedAt && now() - refreshedAt[key] < RETRY_WINDOW_MS) {
        set(key, 'failed')
        return
      }
      void request(jobId, key)
    },
    /** User-initiated refresh of an unavailable item. */
    retry(jobId: string, key: string) {
      delete refreshedAt[key]
      void request(jobId, key)
    },
    /** Call whenever the report on screen changes; drops state and late responses. */
    reset() {
      epoch++
      states = {}
      refreshedAt = {}
      waiting = new Set()
      inFlight = false
      onChange(states)
    },
  }
}

/**
 * Takes fresh reports by persona, keeping any persona the response did not include.
 * A video URL is replaced only if it failed, so a working player is not reloaded.
 */
export function mergeReports(previous: Report[], fresh: Report[], failedKeys: ReadonlySet<string> = new Set()): Report[] {
  const byPersona = new Map(fresh.map((r) => [r.personaId, r]))
  const kept = previous.map((old) => {
    const next = byPersona.get(old.personaId)
    if (!next) return old
    const keepVideo = old.videoUrl && old.videoKey === next.videoKey && !failedKeys.has(old.videoKey ?? '')
    return keepVideo ? { ...next, videoUrl: old.videoUrl } : next
  })
  const added = fresh.filter((r) => !previous.some((p) => p.personaId === r.personaId))
  return [...kept, ...added]
}

/** What to render for a media item that has a key. */
export function mediaView(url: string | undefined, state: MediaState | undefined): 'media' | 'refreshing' | 'unavailable' {
  if (state?.status === 'refreshing') return 'refreshing'
  if (!url || state?.status === 'failed') return 'unavailable'
  return 'media'
}
