// Features: F06 Report & Media. The replay screenshot, in a frame whose height is
// reserved before the image arrives.
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { frameSize, noticeVisible, pictureKey, type Size } from './replayFrame.ts'

/** An image that arrives faster than this shows no notice, so cached ones do not flash. */
const NOTICE_DELAY_MS = 150

const OVERLAY = 'absolute inset-0 flex items-center justify-center'

function Picture({
  src,
  alt,
  onError,
  onSize,
}: {
  src: string | undefined
  alt: string
  onError: () => void
  onSize: (size: Size) => void
}) {
  const ref = useRef<HTMLImageElement>(null)
  const [loaded, setLoaded] = useState(false)
  const [slow, setSlow] = useState(false)

  useEffect(() => {
    const timer = window.setTimeout(() => setSlow(!ref.current?.complete), NOTICE_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [])

  return (
    <>
      <img
        ref={ref}
        src={src}
        alt={alt}
        className="absolute inset-0 w-full h-full object-contain"
        onLoad={(e) => {
          setLoaded(true)
          onSize({ width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight })
        }}
        onError={onError}
      />
      {noticeVisible(slow, loaded) && (
        <div className={`${OVERLAY} p-8 text-center text-sm text-slate-300 pointer-events-none`} role="status">
          Loading screenshot…
        </div>
      )}
    </>
  )
}

/**
 * Keeps one height for the loading, loaded and fallback states. `fallback`, when
 * given, is shown instead of the image. Must sit inside a positioned panel.
 */
export function ScreenshotImage({
  screenshotKey,
  attempt,
  viewport,
  fallback,
  ...picture
}: {
  screenshotKey: string
  attempt: number | undefined
  /** The audit's viewport, used until a screenshot has loaded. */
  viewport: string | undefined
  fallback?: ReactNode
  src: string | undefined
  alt: string
  onError: () => void
}) {
  const [seen, setSeen] = useState<Size>()
  const size = frameSize(seen, viewport)
  return (
    <>
      <div className="relative w-full max-h-[520px]" style={{ aspectRatio: `${size.width} / ${size.height}` }}>
        {!fallback && <Picture key={pictureKey(screenshotKey, attempt)} {...picture} onSize={setSeen} />}
      </div>
      {fallback && <div className={OVERLAY}>{fallback}</div>}
    </>
  )
}
