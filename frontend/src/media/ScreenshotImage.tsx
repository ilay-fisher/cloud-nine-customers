// Features: F06 Report & Media. The replay screenshot, with a loading notice for
// an image that has not arrived yet.
import { useEffect, useRef, useState } from 'react'

/** An image that arrives faster than this shows no notice, so cached ones do not flash. */
const NOTICE_DELAY_MS = 150

interface Size {
  width: number
  height: number
}

interface Props {
  /** Identifies the element: a new value loads the image again, even for the same URL. */
  imageKey: string
  src: string | undefined
  alt: string
  onError: () => void
}

function PendingImage({
  src,
  alt,
  onError,
  size,
  onSize,
}: Omit<Props, 'imageKey'> & { size: Size | undefined; onSize: (size: Size) => void }) {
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
        className="w-full max-h-[520px] object-contain"
        // Until it loads, hold the shape of the previous screenshot so the panel keeps its height.
        style={!loaded && size ? { aspectRatio: `${size.width} / ${size.height}` } : undefined}
        onLoad={(e) => {
          setLoaded(true)
          onSize({ width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight })
        }}
        onError={onError}
      />
      {slow && !loaded && (
        <div
          className="absolute inset-0 flex items-center justify-center p-8 text-center text-sm text-slate-300 pointer-events-none"
          role="status"
        >
          Loading screenshot…
        </div>
      )}
    </>
  )
}

/** Fills a positioned panel; shows "Loading screenshot…" while the image is on its way. */
export function ScreenshotImage({ imageKey, ...props }: Props) {
  const [size, setSize] = useState<Size>()
  return <PendingImage key={`${imageKey}:${props.src}`} {...props} size={size} onSize={setSize} />
}
