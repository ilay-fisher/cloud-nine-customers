import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ProductVisual } from '../components/ProductVisual'
import { products } from '../data/products'
import { usePageTitle } from '../hooks/usePageTitle'

export function CatalogPage() {
  usePageTitle('CloudShop - מוצרים')
  const [menuOpen, setMenuOpen] = useState(false)
  const [maxPrice, setMaxPrice] = useState('')
  const max = Number(maxPrice) || Infinity
  const visible = products.filter((product) => product.price <= max)

  return (
    <>
      <h1 className="text-2xl font-bold text-[#16305e] sm:text-3xl">כל המוצרים</h1>
      <p className="mt-1.5 text-sm text-slate-500">
        אביזרים מקוריים לבית ולמשרד, עם אחריות יצרן ומשלוח עד הבית
      </p>
      {/* Planted issue: the price filter sits in a secondary menu, not a visible top bar. */}
      <div className="relative mb-4 inline-block">
        <button
          type="button"
          className="cursor-pointer border-0 bg-transparent p-0 text-xs text-[#999]"
          aria-expanded={menuOpen}
          aria-controls="more-options"
          onClick={() => setMenuOpen((open) => !open)}
        >
          אפשרויות נוספות
        </button>
        {menuOpen && (
          <div
            id="more-options"
            className="absolute z-10 mt-1 min-w-52 rounded-md border border-[#e2e2e2] bg-white p-3 shadow-md"
          >
            <label htmlFor="maxPrice" className="block text-sm">
              מחיר מקסימלי
            </label>
            <select
              id="maxPrice"
              className="mt-1 w-full px-2 py-2 text-[15px]"
              value={maxPrice}
              onChange={(event) => setMaxPrice(event.target.value)}
            >
              <option value="">הכל</option>
              <option value="100">עד 100 ₪</option>
              <option value="200">עד 200 ₪</option>
              <option value="350">עד 350 ₪</option>
            </select>
          </div>
        )}
      </div>
      <div className="grid grid-cols-[repeat(auto-fill,minmax(240px,1fr))] gap-5">
        {visible.map((product) => (
          <Link
            key={product.id}
            to={`/product/${product.id}`}
            className="group block overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-[0_1px_8px_rgba(15,23,42,0.05)] no-underline transition-all duration-200 hover:-translate-y-0.5 hover:border-slate-300 hover:shadow-[0_12px_28px_rgba(15,23,42,0.12)]"
          >
            <ProductVisual product={product} />
            <span className="block p-4">
              <span className="block font-bold text-[#16305e] group-hover:text-[#1a4fd6]">
                {product.name}
                <span className="mt-1 flex items-center gap-1.5 text-xs font-normal text-slate-500">
                  <span aria-hidden="true" className="tracking-tight text-amber-500">
                    {'★'.repeat(product.rating)}
                    {'☆'.repeat(5 - product.rating)}
                  </span>
                  <span>({product.reviews} ביקורות)</span>
                </span>
              </span>
              <span className="mt-2 line-clamp-2 block min-h-10 text-sm leading-5 text-slate-500">
                {product.description}
              </span>
              <span className="mt-3 flex items-baseline justify-between">
                <span className="text-lg font-extrabold text-[#16305e]">{product.price} ₪</span>
                <span className="text-xs font-medium text-[#1a4fd6]">לפרטים נוספים ←</span>
              </span>
            </span>
          </Link>
        ))}
      </div>
      {visible.length === 0 && <p>אין מוצרים בטווח המחיר שנבחר.</p>}
    </>
  )
}
