import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useCart } from '../cart/CartContext'
import { products } from '../data/products'
import { usePageTitle } from '../hooks/usePageTitle'

export function CartPage() {
  usePageTitle('CloudShop - סל קניות')
  const { ids, remove } = useCart()
  const navigate = useNavigate()
  const [coupon, setCoupon] = useState('')
  const [couponMessage, setCouponMessage] = useState('')

  const lines = products
    .map((product) => ({
      product,
      qty: ids.filter((id) => id === product.id).length,
    }))
    .filter((line) => line.qty > 0)
  const total = lines.reduce((sum, line) => sum + line.product.price * line.qty, 0)

  return (
    <>
      <h1 className="text-2xl font-bold">סל הקניות</h1>
      {lines.length === 0 && <p className="mt-4">הסל ריק</p>}
      <div className="mt-4 grid gap-3">
        {lines.map((line) => (
          <div
            key={line.product.id}
            className="flex items-center justify-between rounded-lg border border-[#e2e2e2] bg-white p-3.5"
          >
            <span>
              {line.product.name} - {line.product.price} ₪
              {line.qty > 1 ? ` × ${line.qty}` : ''}
            </span>
            <button
              type="button"
              className="cursor-pointer rounded-md border border-[#ccc] bg-white px-3 py-1.5 text-sm"
              onClick={() => remove(line.product.id)}
            >
              הסר
            </button>
          </div>
        ))}
      </div>
      <p className="mt-4 font-bold">סה&quot;כ: {total} ₪</p>

      {/* Planted issue: a loud coupon field sits directly above the real checkout button. */}
      <div className="mt-5 rounded-lg border-2 border-[#1a4fd6] bg-white p-4 shadow-md">
        <label htmlFor="coupon" className="block text-lg font-bold text-[#1a4fd6]">
          קוד קופון
        </label>
        <p className="mt-1 mb-3 text-sm">הזינו קוד כדי להמשיך. זה השדה המרכזי בעמוד.</p>
        <div className="flex flex-wrap gap-2">
          <input
            id="coupon"
            value={coupon}
            placeholder="חיפוש..."
            autoComplete="off"
            className="min-w-48 flex-1 rounded-md border-2 border-[#1a4fd6] px-3 py-3 text-lg"
            onChange={(event) => setCoupon(event.target.value)}
          />
          <button
            type="button"
            id="apply"
            className="cursor-pointer rounded-md border-0 bg-[#1a4fd6] px-5 py-3 text-lg font-bold text-white"
            onClick={() => setCouponMessage('קוד לא תקין')}
          >
            אישור
          </button>
        </div>
        {couponMessage && (
          <p id="cmsg" className="mt-2 text-sm text-[#9b1c1c]">
            {couponMessage}
          </p>
        )}
      </div>

      <p className="mt-3">
        <button type="button" id="go" className="btn-pale" onClick={() => navigate('/checkout')}>
          המשך לתשלום
        </button>
      </p>
    </>
  )
}
