// Features: F06 Report & Media. Loads the replay screenshots ahead of the viewer,
// so a step change is served from the browser cache. Best effort only: a failure
// here changes no state, and the visible <img> remains the one that reports errors.
import type { Report } from '../types.ts'

/** How many screenshots are downloaded at once. */
export const MAX_IN_FLIGHT = 4

/** The parts of an image element the preloader uses. */
export interface PreloadImage {
  src: string
  onload: ((...args: never[]) => unknown) | null
  onerror: ((...args: never[]) => unknown) | null
}

/**
 * Step screenshot URLs exactly as the <img> uses them, those of the active
 * persona first.
 */
export function screenshotUrls(reports: Report[], activePersona: string | undefined): string[] {
  const ordered = [...reports].sort((a, b) => Number(b.personaId === activePersona) - Number(a.personaId === activePersona))
  return ordered.flatMap((r) => r.steps.flatMap((s) => (s.screenshotUrl ? [s.screenshotUrl] : [])))
}

/** A queue that downloads each URL at most once, a few at a time. */
export function createImagePreloader(makeImage: () => PreloadImage, limit = MAX_IN_FLIGHT) {
  const started = new Set<string>()
  // Held until they settle, so a loading image is not garbage collected.
  const inFlight = new Set<PreloadImage>()
  let queue: string[] = []

  const pump = () => {
    while (inFlight.size < limit && queue.length > 0) {
      const url = queue.shift()!
      if (started.has(url)) continue
      started.add(url)
      const image = makeImage()
      const settle = () => {
        inFlight.delete(image)
        pump()
      }
      image.onload = settle
      image.onerror = settle
      inFlight.add(image)
      image.src = url
    }
  }

  return {
    /** Replaces what is waiting with these URLs, in this order. */
    load(urls: string[]) {
      queue = [...urls]
      pump()
    },
    /** Starts nothing further. Downloads already running are left to finish. */
    stop() {
      queue = []
    },
  }
}
