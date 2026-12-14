import type { Product } from '../data/products'

const DARK = '#26324a'
const STEEL = '#94a3b8'
const LIGHT = '#e2e8f0'

function Illustration({ product }: { product: Product }) {
  const a = product.accent
  switch (product.icon) {
    case 'headphones':
      return (
        <g>
          <path d="M92 168 V128 a68 68 0 0 1 136 0 v40" fill="none" stroke={DARK} strokeWidth="15" strokeLinecap="round" />
          <path d="M92 132 a68 68 0 0 1 136 0" fill="none" stroke={a} strokeWidth="5" strokeLinecap="round" opacity=".85" transform="translate(0 -8)" />
          <rect x="74" y="126" width="38" height="68" rx="17" fill={a} />
          <rect x="208" y="126" width="38" height="68" rx="17" fill={a} />
          <rect x="84" y="140" width="18" height="40" rx="9" fill="#ffffff" opacity=".35" />
          <rect x="218" y="140" width="18" height="40" rx="9" fill="#ffffff" opacity=".35" />
        </g>
      )
    case 'cable':
      return (
        <g>
          <path d="M88 62 C88 158 232 92 232 168" fill="none" stroke={a} strokeWidth="13" strokeLinecap="round" />
          <path d="M110 84 C132 132 196 118 210 146" fill="none" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" opacity=".45" />
          <rect x="64" y="44" width="40" height="26" rx="9" fill={DARK} transform="rotate(-18 84 57)" />
          <rect x="70" y="36" width="28" height="14" rx="7" fill={STEEL} transform="rotate(-18 84 43)" />
          <rect x="216" y="160" width="40" height="26" rx="9" fill={DARK} transform="rotate(-18 236 173)" />
          <rect x="222" y="178" width="28" height="14" rx="7" fill={STEEL} transform="rotate(-18 236 185)" />
          <circle cx="88" cy="62" r="8" fill="#ffffff" />
          <circle cx="232" cy="168" r="8" fill="#ffffff" />
        </g>
      )
    case 'charger':
      return (
        <g>
          <rect x="150" y="52" width="9" height="30" rx="4" fill={STEEL} />
          <rect x="171" y="52" width="9" height="30" rx="4" fill={STEEL} />
          <rect x="124" y="78" width="82" height="112" rx="20" fill={DARK} />
          <rect x="140" y="94" width="50" height="58" rx="12" fill={a} opacity=".18" />
          <path d="M172 98 l-18 30 h13 l-8 26 24-32 h-14 l10-24 z" fill={a} />
          <rect x="150" y="166" width="30" height="11" rx="5.5" fill={STEEL} />
        </g>
      )
    case 'speaker':
      return (
        <g>
          <path d="M104 88 Q78 120 104 152" fill="none" stroke={a} strokeWidth="7" strokeLinecap="round" opacity=".55" />
          <path d="M222 88 Q248 120 222 152" fill="none" stroke={a} strokeWidth="7" strokeLinecap="round" opacity=".55" />
          <rect x="122" y="42" width="82" height="156" rx="26" fill={DARK} />
          <circle cx="163" cy="72" r="9" fill={a} />
          <circle cx="163" cy="134" r="34" fill={LIGHT} />
          <circle cx="163" cy="134" r="24" fill={a} opacity=".9" />
          <circle cx="163" cy="134" r="12" fill={DARK} />
          <rect x="146" y="182" width="34" height="6" rx="3" fill={STEEL} />
        </g>
      )
    case 'stand':
      return (
        <g>
          <path d="M128 200 L198 200 L180 158 L146 158 Z" fill={a} />
          <rect x="112" y="194" width="102" height="12" rx="6" fill={DARK} />
          <rect x="133" y="48" width="60" height="118" rx="12" fill={DARK} />
          <rect x="141" y="60" width="44" height="94" rx="7" fill={product.tint} />
          <circle cx="163" cy="101" r="11" fill={a} />
          <rect x="150" y="130" width="26" height="5" rx="2.5" fill={STEEL} />
          <rect x="156" y="72" width="14" height="5" rx="2.5" fill={STEEL} />
        </g>
      )
    case 'watch':
      return (
        <g>
          <rect x="143" y="30" width="40" height="180" rx="14" fill={a} opacity=".75" />
          <rect x="143" y="86" width="40" height="10" rx="5" fill={DARK} opacity=".3" />
          <rect x="143" y="138" width="40" height="10" rx="5" fill={DARK} opacity=".3" />
          <rect x="118" y="82" width="90" height="82" rx="26" fill={DARK} />
          <rect x="130" y="94" width="66" height="58" rx="18" fill="#0f172a" />
          <polyline points="140,124 152,124 158,112 166,134 172,124 186,124" fill="none" stroke={a} strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
          <rect x="208" y="112" width="7" height="20" rx="3.5" fill={STEEL} />
        </g>
      )
    case 'shield':
      return (
        <g>
          <rect x="116" y="38" width="92" height="170" rx="17" fill={DARK} />
          <rect x="126" y="52" width="72" height="142" rx="11" fill="#f8fafc" />
          <rect x="153" y="60" width="18" height="5" rx="2.5" fill={STEEL} />
          <path d="M162 82 l30 11 v29 c0 24-13 36-30 45-17-9-30-21-30-45V93 z" fill={a} />
          <path d="M148 120 l10 10 20-20" fill="none" stroke="#ffffff" strokeWidth="6" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )
    case 'mouse':
      return (
        <g>
          <rect x="122" y="48" width="82" height="150" rx="41" fill={DARK} />
          <path d="M163 48 v58" stroke={STEEL} strokeWidth="4" />
          <rect x="155" y="72" width="16" height="32" rx="8" fill={a} />
          <path d="M136 132 a30 30 0 0 0 54 0" fill="none" stroke={STEEL} strokeWidth="4" strokeLinecap="round" opacity=".7" />
          <circle cx="163" cy="176" r="6" fill={a} />
        </g>
      )
    case 'keyboard':
      return (
        <g>
          <rect x="48" y="82" width="230" height="98" rx="17" fill={DARK} />
          {[0, 1, 2].map((row) =>
            [0, 1, 2, 3, 4, 5, 6, 7, 8, 9].map((col) => (
              <rect
                key={`${row}-${col}`}
                x={66 + col * 21}
                y={98 + row * 19}
                width="15"
                height="12"
                rx="3.5"
                fill={row === 0 && col === 3 ? a : LIGHT}
                opacity={row === 0 && col === 3 ? 1 : 0.92}
              />
            )),
          )}
          <rect x="118" y="158" width="92" height="12" rx="4" fill={a} opacity=".85" />
        </g>
      )
    case 'webcam':
      return (
        <g>
          <rect x="154" y="136" width="18" height="34" fill={STEEL} />
          <rect x="104" y="166" width="118" height="15" rx="7.5" fill={a} />
          <rect x="92" y="66" width="142" height="74" rx="20" fill={DARK} />
          <circle cx="163" cy="103" r="26" fill={LIGHT} />
          <circle cx="163" cy="103" r="17" fill={a} />
          <circle cx="163" cy="103" r="8" fill="#0f172a" />
          <circle cx="157" cy="97" r="3" fill="#ffffff" opacity=".8" />
          <circle cx="112" cy="82" r="4" fill="#22c55e" />
          <circle cx="214" cy="82" r="4" fill={STEEL} />
          <rect x="142" y="126" width="42" height="5" rx="2.5" fill={STEEL} />
        </g>
      )
  }
}

export function ProductVisual({
  product,
  large = false,
}: {
  product: Product
  large?: boolean
}) {
  return (
    <div
      role="img"
      aria-label={product.name}
      className={`relative w-full overflow-hidden ${large ? 'aspect-[4/3]' : 'aspect-[4/3]'}`}
      style={{
        background: `linear-gradient(135deg, ${product.tint} 0%, #ffffff 92%)`,
      }}
    >
      <div
        aria-hidden="true"
        className="absolute -left-8 -top-10 h-32 w-32 rounded-full opacity-25"
        style={{ background: product.accent }}
      />
      <div
        aria-hidden="true"
        className="absolute -bottom-12 -right-6 h-28 w-28 rounded-full opacity-15"
        style={{ background: product.accent }}
      />
      <svg
        viewBox="0 0 320 240"
        className="relative h-full w-full"
        aria-hidden="true"
        focusable="false"
      >
        <ellipse cx="160" cy="208" rx="86" ry="10" fill="#0f172a" opacity=".09" />
        <Illustration product={product} />
      </svg>
      {product.badge && (
        <span
          className="absolute right-3 top-3 rounded-full px-2.5 py-1 text-[11px] font-bold text-white shadow-sm"
          style={{ background: product.accent }}
        >
          {product.badge}
        </span>
      )}
    </div>
  )
}
