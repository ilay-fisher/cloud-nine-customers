// Features: F01 Session expiry and safe error text.

export const SESSION_EXPIRED = 'Session expired. Please sign in again.'

/** Thrown for every 401 from the jobs API. */
export class SessionExpiredError extends Error {
  constructor() {
    super(SESSION_EXPIRED)
    this.name = 'SessionExpiredError'
  }
}

/**
 * Handles a 401. The stored session is cleared only if it is still the one that
 * made the request, so a late response for one user cannot sign out the next.
 */
export function createExpiry(current: () => string | undefined, clear: () => void) {
  return (sent: string | undefined): SessionExpiredError => {
    if (sent === current()) clear()
    return new SessionExpiredError()
  }
}

/** Error message with URLs (which may be presigned) and tokens removed. */
export function describeError(error: unknown): string {
  const message = error instanceof Error ? error.message : String(error)
  return message
    .replace(/https?:\/\/\S+/g, '[url]')
    .replace(/X-Amz-\S+/g, '[signature]')
    .replace(/eyJ[\w-]+(\.[\w-]+)*/g, '[token]')
    .slice(0, 200)
}

/**
 * Lifetime of one signed-in dashboard. It ends at most once, and a dashboard that
 * was already replaced can no longer end anything.
 */
export function createSessionLife(onEnd: (notice: string) => void, hasSession: () => boolean) {
  let alive = true
  const end = (notice = '') => {
    if (!alive) return
    alive = false
    onEnd(notice)
  }
  return {
    end,
    endIfSignedOut() {
      if (!hasSession()) end(SESSION_EXPIRED)
    },
    isOver: () => !alive,
    /** Effect callback: marks the dashboard live until React removes it. */
    mount() {
      alive = true
      return () => {
        alive = false
      }
    },
  }
}
