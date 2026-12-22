import { useEffect, useState } from 'react'
import { Link, Outlet } from 'react-router-dom'
import { useCart } from '../cart/CartContext'

const footerLinkClass =
  'text-sm leading-6 text-[#526179] no-underline transition-colors hover:text-[#1a4fd6] hover:underline'

export function Layout() {
  const { count } = useCart()
  const [policyOpen, setPolicyOpen] = useState(() => window.location.hash === '#returns')

  useEffect(() => {
    const sync = () => {
      const open = window.location.hash === '#returns'
      setPolicyOpen(open)
      if (open) {
        requestAnimationFrame(() => {
          document.getElementById('returns')?.scrollIntoView({ block: 'nearest' })
        })
      }
    }
    window.addEventListener('hashchange', sync)
    return () => window.removeEventListener('hashchange', sync)
  }, [])

  return (
    <div className="flex min-h-screen flex-col bg-[#f6f8fb] text-[#1e293b]">
      <header className="sticky top-0 z-40 border-b border-slate-200 bg-white/95 shadow-[0_1px_12px_rgba(15,23,42,0.06)] backdrop-blur">
        <div className="mx-auto flex w-full max-w-6xl items-center justify-between px-4 py-3 sm:px-5">
          <Link to="/" className="flex items-center gap-2.5 no-underline" aria-label="CloudShop">
            <span
              aria-hidden="true"
              className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-[#1a4fd6] to-[#0d9488] shadow-sm"
            >
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="#ffffff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M6 8h12l-1.2 11H7.2L6 8Z" />
                <path d="M9 8V6a3 3 0 0 1 6 0v2" />
              </svg>
            </span>
            <span className="text-xl font-extrabold tracking-tight text-[#16305e]">
              CloudShop
            </span>
          </Link>
          <nav aria-label="ניווט ראשי" className="flex items-center gap-2 sm:gap-3">
            <Link
              to="/"
              className="hidden rounded-full px-3 py-1.5 text-sm font-medium text-[#526179] no-underline transition-colors hover:bg-slate-100 hover:text-[#16305e] sm:inline-block"
            >
              כל המוצרים
            </Link>
            <Link
              to="/cart"
              className="flex items-center gap-1.5 rounded-full bg-[#eef3ff] px-3.5 py-1.5 text-sm font-bold text-[#1a4fd6] no-underline transition-colors hover:bg-[#dbeafe]"
            >
              <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <circle cx="9" cy="20" r="1.4" />
                <circle cx="17" cy="20" r="1.4" />
                <path d="M3 3h2l2.4 12.4a1.5 1.5 0 0 0 1.5 1.1h7.9a1.5 1.5 0 0 0 1.5-1.2L20 7H6" />
              </svg>
              סל ({count})
            </Link>
          </nav>
        </div>
      </header>

      <section
        aria-label="מבצע"
        className="bg-gradient-to-l from-[#16305e] via-[#1a4fd6] to-[#0d9488] text-white shadow-sm"
      >
        <div className="mx-auto flex w-full max-w-6xl flex-col items-center gap-1 px-4 py-5 text-center sm:px-5 sm:py-6">
          <p className="flex flex-wrap items-center justify-center gap-x-2 gap-y-1 text-base font-semibold sm:text-lg">
            <svg viewBox="0 0 24 24" className="h-5 w-5 shrink-0 opacity-90" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M3 7h11v10H3zM14 10h4l3 3v4h-7" />
              <circle cx="7" cy="17" r="1.8" />
              <circle cx="17" cy="17" r="1.8" />
            </svg>
            <strong>אביזרים חכמים לבית ולמשרד</strong>{' '}
            <span>· משלוח חינם מעל 199 ₪</span>
          </p>
          <p className="text-xs text-white/80 sm:text-sm">
            מבחר מוצרים מקורי, אספקה מהירה לכל הארץ ואחריות יצרן מלאה
          </p>
        </div>
      </section>

      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-6 sm:px-5 sm:py-8">
        <Outlet />
      </main>

      <footer className="border-t border-slate-200 bg-[#eef1f6] text-[#526179]">
        <div className="mx-auto w-full max-w-6xl px-4 py-10 sm:px-5">
          <div className="grid gap-8 text-right sm:grid-cols-3 sm:gap-6">
            <div>
              <h3 className="mb-3 text-sm font-bold text-[#16305e]">אודות</h3>
              <p className="mb-3 text-sm leading-6">
                CloudShop היא חנות אונליין ישראלית לאביזרים חכמים לבית ולמשרד, עם דגש על איכות, שירות אישי ומחירים הוגנים.
              </p>
              <ul className="grid gap-1.5">
                <li><a href="#" className={footerLinkClass}>מי אנחנו</a></li>
                <li><a href="#" className={footerLinkClass}>הסניפים שלנו</a></li>
                <li><a href="#" className={footerLinkClass}>דרושים</a></li>
                <li><a href="#" className={footerLinkClass}>צרו איתנו קשר</a></li>
              </ul>
            </div>
            <div>
              <h3 className="mb-3 text-sm font-bold text-[#16305e]">שירות לקוחות</h3>
              <ul className="grid gap-1.5">
                <li><a href="#" className={footerLinkClass}>שאלות נפוצות</a></li>
                <li><a href="#" className={footerLinkClass}>מעקב אחר הזמנה</a></li>
                <li><a href="#" className={footerLinkClass}>משלוחים ואספקה</a></li>
                <li><a href="#" className={footerLinkClass}>אפשרויות תשלום</a></li>
                <li><a href="#" className={footerLinkClass}>אחריות ושירות</a></li>
                <li><a href="#" className={footerLinkClass}>התקנת מוצרים</a></li>
              </ul>
            </div>
            <div>
              <h3 className="mb-3 text-sm font-bold text-[#16305e]">מידע משפטי</h3>
              <ul className="grid gap-1.5">
                <li><a href="#" className={footerLinkClass}>תנאי שימוש</a></li>
                <li><a href="#" className={footerLinkClass}>מדיניות פרטיות</a></li>
                {/* Planted issue: returns policy is buried in tiny low-contrast footer text. */}
                <li>
                  <a href="#returns" className="policy-link">
                    מדיניות החזרות
                  </a>
                </li>
                <li><a href="#" className={footerLinkClass}>הצהרת נגישות</a></li>
                <li><a href="#" className={footerLinkClass}>רישיון עסק</a></li>
              </ul>
            </div>
          </div>

          <div className="mt-8 border-t border-slate-200 pt-4 text-center text-xs text-[#8a97ad]">
            <span> · © CloudShop</span> · כל הזכויות שמורות
          </div>

          {policyOpen && (
            <section id="returns" className="mx-auto mt-4 max-w-md text-right text-sm text-[#333]">
              <h2 className="text-base font-semibold">מדיניות החזרות</h2>
              <p>ניתן להחזיר מוצר תוך 14 יום, באריזה המקורית ובמצב תקין.</p>
            </section>
          )}
        </div>
      </footer>
    </div>
  )
}
