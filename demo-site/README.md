# /demo-site

Hebrew (RTL) demo shop for Part 3: React, Vite, TypeScript, and Tailwind.

Four views: catalog, product details, cart, and checkout. Ten products, 49–350 NIS, including several under 100 NIS.

Interactive controls are native `<button>`, `<a>`, `<input>`, and `<select>` so Playwright Set-of-Mark can mark them. The shopping path matches the worker mock: a product link whose text includes ₪, then "הוסף לסל", then "המשך לתשלום". Checkout lives at `/checkout` and the page title contains "תשלום".

## Planted UX issues

1. The price filter is inside the secondary "אפשרויות נוספות" menu, not a visible top bar.
2. On the cart, "המשך לתשלום" uses the pale `btn-pale` style and blends into the page.
3. A large coupon field (placeholder "חיפוש...", button "אישור") sits directly above that button and looks like the main action. Any code is rejected.
4. "מדיניות החזרות" is a 9px low-contrast link in the footer. The 14-day policy appears only after the link is opened.

Worker tests still use `worker/demo_stub/` until they are pointed at this app.

## Run

```bash
cd demo-site
npm install
npm run dev
```

Open http://localhost:5173 . `npm run build` typechecks and produces `dist/`.
