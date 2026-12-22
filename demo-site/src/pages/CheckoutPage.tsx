import { useState } from 'react'
import { usePageTitle } from '../hooks/usePageTitle'

export function CheckoutPage() {
  usePageTitle('CloudShop - תשלום')
  const [paid, setPaid] = useState(false)

  return (
    <>
      <h1 className="text-2xl font-bold">מסך התשלום</h1>
      <form
        className="mt-4 grid max-w-md gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          setPaid(true)
        }}
      >
        <label className="grid gap-1 text-sm">
          שם מלא
          <input name="name" className="rounded-md border border-[#ccc] px-2 py-2 text-[15px]" autoComplete="name" />
        </label>
        <label className="grid gap-1 text-sm">
          כתובת
          <input name="address" className="rounded-md border border-[#ccc] px-2 py-2 text-[15px]" autoComplete="street-address" />
        </label>
        <label className="grid gap-1 text-sm">
          מספר כרטיס (דמו, לא לשלוח)
          <input
            name="card"
            className="rounded-md border border-[#ccc] px-2 py-2 text-[15px]"
            autoComplete="off"
            inputMode="numeric"
          />
        </label>
        <button
          type="submit"
          id="pay"
          className="mt-2 w-fit cursor-pointer rounded-md border-0 bg-[#1a4fd6] px-[18px] py-2.5 text-base text-white"
        >
          שלם עכשיו
        </button>
      </form>
      {paid && <p className="mt-4">זהו אתר דמו - אין תשלום אמיתי</p>}
    </>
  )
}
