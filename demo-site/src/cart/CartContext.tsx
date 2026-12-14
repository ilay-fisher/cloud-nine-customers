import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'

const STORAGE_KEY = 'cart'

type CartContextValue = {
  ids: number[]
  count: number
  add: (id: number) => void
  remove: (id: number) => void
}

const CartContext = createContext<CartContextValue | null>(null)

function readCart(): number[] {
  try {
    const raw: unknown = JSON.parse(localStorage.getItem(STORAGE_KEY) || '[]')
    if (!Array.isArray(raw)) return []
    return raw.filter((id): id is number => typeof id === 'number')
  } catch {
    return []
  }
}

export function CartProvider({ children }: { children: ReactNode }) {
  const [ids, setIds] = useState<number[]>(readCart)

  const value = useMemo<CartContextValue>(() => {
    const persist = (next: number[]) => {
      setIds(next)
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next))
    }
    return {
      ids,
      count: ids.length,
      add: (id) => persist([...ids, id]),
      remove: (id) => {
        const index = ids.lastIndexOf(id)
        if (index === -1) return
        persist(ids.filter((_, itemIndex) => itemIndex !== index))
      },
    }
  }, [ids])

  return <CartContext.Provider value={value}>{children}</CartContext.Provider>
}

export function useCart(): CartContextValue {
  const value = useContext(CartContext)
  if (!value) throw new Error('useCart must be used within CartProvider')
  return value
}
