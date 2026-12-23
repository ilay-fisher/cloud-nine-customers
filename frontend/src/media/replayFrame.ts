// Features: F06 Report & Media. The decisions behind the replay screenshot frame:
// the space it reserves, when the picture on screen is kept and when to say it is loading.

export interface Size {
  width: number
  height: number
}

/** The sizes of the worker's screenshots, one viewport per audit. */
export const DESKTOP_SHOT: Size = { width: 1280, height: 800 }
export const MOBILE_SHOT: Size = { width: 390, height: 664 }

/** The shape to reserve: that of a screenshot already seen, else the audit viewport's. */
export function frameSize(seen: Size | undefined, viewport: string | undefined): Size {
  return seen ?? (viewport === 'mobile' ? MOBILE_SHOT : DESKTOP_SHOT)
}

/**
 * Identifies the <img> element. The signed URL is left out on purpose: a re-signed
 * URL then only changes `src`, and the browser keeps the old picture until the new
 * one is ready. Another step, or a refresh of a failed item, gets a new element.
 */
export function pictureKey(screenshotKey: string, attempt: number | undefined): string {
  return `${screenshotKey}:${attempt ?? 0}`
}

/** The notice is for a picture that is slow and has never loaded in this element. */
export function noticeVisible(slow: boolean, loaded: boolean): boolean {
  return slow && !loaded
}
