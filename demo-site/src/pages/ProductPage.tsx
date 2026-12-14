import { Link, useNavigate, useParams } from 'react-router-dom'
import { useCart } from '../cart/CartContext'
import { ProductVisual } from '../components/ProductVisual'
import { findProduct } from '../data/products'
import { usePageTitle } from '../hooks/usePageTitle'

export function ProductPage() {
  const { id } = useParams()
  const product = findProduct(id)
  const { add } = useCart()
  const navigate = useNavigate()
  usePageTitle(`CloudShop - ${product.name}`)

  return (
    <>
      <Link to="/" className="mb-4 inline-block text-sm font-medium text-[#1a4fd6] no-underline hover:underline">
        ← חזרה לכל המוצרים
      </Link>
      <article className="grid items-start gap-6 md:grid-cols-2 md:gap-10">
        <div className="overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_1px_12px_rgba(15,23,42,0.06)]">
          <ProductVisual product={product} large />
        </div>
        <div>
          <h1 className="text-2xl font-bold text-[#16305e] sm:text-3xl">{product.name}</h1>
          <p className="mt-2 flex items-center gap-1.5 text-sm text-slate-500">
            <span aria-hidden="true" className="tracking-tight text-amber-500">
              {'★'.repeat(product.rating)}
              {'☆'.repeat(5 - product.rating)}
            </span>
            <span>({product.reviews} ביקורות)</span>
          </p>
          <p className="mt-4 text-[28px] font-extrabold leading-none text-[#16305e]">{product.price} ₪</p>
          <p className="mt-4 leading-7 text-slate-600">{product.description}</p>
          <p className="mt-3 text-sm text-slate-500">משלוח: יחושב בקופה.</p>
          <ul className="mt-5 grid gap-2 text-sm text-slate-600">
            <li className="flex items-center gap-2">
              <span aria-hidden="true" className="grid h-5 w-5 place-items-center rounded-full bg-emerald-100 text-[11px] font-bold text-emerald-700">✓</span>
              אחריות יצרן לשנה
            </li>
            <li className="flex items-center gap-2">
              <span aria-hidden="true" className="grid h-5 w-5 place-items-center rounded-full bg-emerald-100 text-[11px] font-bold text-emerald-700">✓</span>
              משלוח מהיר עד הבית
            </li>
            <li className="flex items-center gap-2">
              <span aria-hidden="true" className="grid h-5 w-5 place-items-center rounded-full bg-emerald-100 text-[11px] font-bold text-emerald-700">✓</span>
              מוצר מקורי מהיבואן הרשמי
            </li>
          </ul>
          <button
            type="button"
            id="add"
            className="mt-6 cursor-pointer rounded-xl border-0 bg-[#1a4fd6] px-6 py-3 text-base font-bold text-white shadow-sm transition-colors hover:bg-[#1742b4]"
            onClick={() => {
              add(product.id)
              navigate('/cart')
            }}
          >
            הוסף לסל
          </button>
        </div>
      </article>
    </>
  )
}
