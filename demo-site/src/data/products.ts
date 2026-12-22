export type ProductIcon =
  | 'headphones'
  | 'cable'
  | 'charger'
  | 'speaker'
  | 'stand'
  | 'watch'
  | 'shield'
  | 'mouse'
  | 'keyboard'
  | 'webcam'

export type Product = {
  id: number
  name: string
  price: number
  description: string
  icon: ProductIcon
  /** Accent colour used by the product illustration. */
  accent: string
  /** Soft background tint for the illustration card. */
  tint: string
  badge?: string
  rating: number
  reviews: number
}

/** Prices run from 49 to 350 NIS. Several are clearly under 100. */
export const products: Product[] = [
  {
    id: 1,
    name: 'אוזניות אלחוטיות',
    price: 249,
    description: 'אוזניות בלוטות׳ עם כיסוי רעשים קל וסוללה לעד 20 שעות.',
    icon: 'headphones',
    accent: '#2563eb',
    tint: '#dbeafe',
    badge: 'רב מכר',
    rating: 5,
    reviews: 128,
  },
  {
    id: 2,
    name: 'כבל טעינה USB-C',
    price: 49,
    description: 'כבל באורך מטר, תומך בטעינה מהירה.',
    icon: 'cable',
    accent: '#0d9488',
    tint: '#ccfbf1',
    badge: 'מבצע',
    rating: 4,
    reviews: 342,
  },
  {
    id: 3,
    name: 'מטען קיר מהיר',
    price: 89,
    description: 'מטען 20W עם יציאת USB-C.',
    icon: 'charger',
    accent: '#d97706',
    tint: '#fef3c7',
    rating: 4,
    reviews: 86,
  },
  {
    id: 4,
    name: 'רמקול בלוטות׳',
    price: 199,
    description: 'רמקול נייד, סוללה לכ-10 שעות.',
    icon: 'speaker',
    accent: '#7c3aed',
    tint: '#ede9fe',
    rating: 5,
    reviews: 57,
  },
  {
    id: 5,
    name: 'מעמד לטלפון',
    price: 59,
    description: 'מעמד מתכוונן לשולחן.',
    icon: 'stand',
    accent: '#db2777',
    tint: '#fce7f3',
    rating: 4,
    reviews: 203,
  },
  {
    id: 6,
    name: 'שעון חכם',
    price: 350,
    description: 'מסך מגע, מעקב צעדים והתראות.',
    icon: 'watch',
    accent: '#0891b2',
    tint: '#cffafe',
    badge: 'חדש',
    rating: 5,
    reviews: 41,
  },
  {
    id: 7,
    name: 'מגן מסך זכוכית',
    price: 69,
    description: 'שתי יחידות, התקנה בלי בועות.',
    icon: 'shield',
    accent: '#059669',
    tint: '#d1fae5',
    rating: 4,
    reviews: 518,
  },
  {
    id: 8,
    name: 'עכבר אלחוטי',
    price: 119,
    description: 'עכבר שקט עם מקלט USB.',
    icon: 'mouse',
    accent: '#4f46e5',
    tint: '#e0e7ff',
    rating: 5,
    reviews: 164,
  },
  {
    id: 9,
    name: 'מקלדת קומפקטית',
    price: 149,
    description: 'פריסה קצרה בעברית ובאנגלית.',
    icon: 'keyboard',
    accent: '#ea580c',
    tint: '#ffedd5',
    rating: 4,
    reviews: 92,
  },
  {
    id: 10,
    name: 'מצלמת רשת',
    price: 299,
    description: 'מצלמת Full HD לשיחות וידאו.',
    icon: 'webcam',
    accent: '#0284c7',
    tint: '#e0f2fe',
    badge: 'Full HD',
    rating: 5,
    reviews: 73,
  },
]

export function findProduct(id: string | undefined): Product {
  const numeric = Number(id)
  return products.find((product) => product.id === numeric) ?? products[0]
}
