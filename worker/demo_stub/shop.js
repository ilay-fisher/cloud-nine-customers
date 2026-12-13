// Tiny local shop stub for testing the worker. Has the 4 planted UX issues from the plan:
// 1) pale checkout button  2) hidden price filter  3) confusing coupon field  4) hard-to-find return policy
const PRODUCTS = [
  { id: 1, name: 'אוזניות אלחוטיות', price: 249 },
  { id: 2, name: 'כבל טעינה USB-C', price: 39 },
  { id: 3, name: 'מטען קיר מהיר', price: 89 },
  { id: 4, name: 'רמקול בלוטות׳', price: 179 },
  { id: 5, name: 'מעמד לטלפון', price: 59 },
  { id: 6, name: 'שעון חכם', price: 699 },
];
const cart = {
  get: () => JSON.parse(localStorage.getItem('cart') || '[]'),
  add: (id) => { const c = cart.get(); c.push(id); localStorage.setItem('cart', JSON.stringify(c)); },
};
function header() {
  document.body.insertAdjacentHTML('afterbegin',
    `<header><a href="index.html" class="logo">CloudShop</a>
     <a href="cart.html" class="cart-link" aria-label="cart">🛒 (${cart.get().length})</a></header>`);
  document.body.insertAdjacentHTML('beforeend',
    `<footer><a href="policy.html" class="tiny">מידע משפטי</a> · © CloudShop</footer>`);
}
