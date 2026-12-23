// Features: F06 Report & Media. Keeps the viewer's place when a video link is replaced.

/** Where playback was when a video failed. */
export interface ResumePoint {
  key: string
  time: number
  playing: boolean
}

/** Reads the playback position of a failing video; null if it never started. */
export function captureResume(key: string, video: { currentTime: number; paused: boolean }): ResumePoint | null {
  return video.currentTime > 0 ? { key, time: video.currentTime, playing: !video.paused } : null
}

/** Restores a saved position on the replacement element for the same video. */
export function applyResume(
  point: ResumePoint | null,
  key: string,
  video: { currentTime: number; play: () => Promise<unknown> },
): void {
  if (point?.key !== key) return
  video.currentTime = point.time
  if (point.playing) {
    // The browser may refuse to start playback; the video then stays paused at the position.
    video.play().catch((error: Error) => console.warn('Could not resume the video:', error.name))
  }
}
