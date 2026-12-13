// Set-of-Mark overlay. Injected before every screenshot.
// Finds visible interactive elements, draws a numbered box on each,
// tags each element with data-som-id and returns the id -> element map.
// Pass {draw:false} to only build the map.
(opts) => {
  const ATTR = 'data-som-id';
  const OVERLAY_ID = '__som_overlay__';
  const draw = !opts || opts.draw !== false;

  document.getElementById(OVERLAY_ID)?.remove();
  document.querySelectorAll('[' + ATTR + ']').forEach(el => el.removeAttribute(ATTR));

  const SELECTOR = [
    'a[href]', 'button', 'input:not([type=hidden])', 'select', 'textarea', 'summary',
    '[role=button]', '[role=link]', '[role=checkbox]', '[role=tab]', '[role=menuitem]',
    '[onclick]', '[contenteditable=true]'
  ].join(',');

  const vw = window.innerWidth, vh = window.innerHeight;

  const isVisible = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return false;
    if (r.bottom < 0 || r.right < 0 || r.top > vh || r.left > vw) return false; // outside viewport
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || parseFloat(st.opacity) < 0.05) return false;
    if (el.disabled) return false;
    // Topmost check at the element's visible centre (skips elements hidden under modals).
    const cx = Math.min(Math.max(r.left + r.width / 2, 0), vw - 1);
    const cy = Math.min(Math.max(r.top + r.height / 2, 0), vh - 1);
    const top = document.elementFromPoint(cx, cy);
    if (!top) return false;
    return top === el || el.contains(top) || top.contains(el) || (top.closest('label') && top.closest('label').control === el);
  };

  const cssPath = (el) => {
    if (el.id) return '#' + CSS.escape(el.id);
    const parts = [];
    let node = el;
    while (node && node.nodeType === 1 && node !== document.body && parts.length < 6) {
      let part = node.tagName.toLowerCase();
      if (node.id) { parts.unshift('#' + CSS.escape(node.id)); break; }
      const parent = node.parentElement;
      if (parent) {
        const same = Array.from(parent.children).filter(c => c.tagName === node.tagName);
        if (same.length > 1) part += ':nth-of-type(' + (same.indexOf(node) + 1) + ')';
      }
      parts.unshift(part);
      node = parent;
    }
    return parts.join(' > ');
  };

  const label = (el) => {
    const pick = (s) => (s || '').replace(/\s+/g, ' ').trim();
    let t = pick(el.getAttribute('aria-label')) || pick(el.innerText) || pick(el.value) ||
            pick(el.getAttribute('placeholder')) || pick(el.getAttribute('title')) || pick(el.getAttribute('alt'));
    if (!t && el.labels && el.labels.length) {
      // Sites sometimes point two <label for> at one field (demoblaze: "Total:" and "Name:").
      // Prefer a label that wraps the field or sits in the same parent, else the last one.
      const ls = Array.from(el.labels);
      const near = ls.find(l => l.contains(el)) || ls.find(l => l.parentElement === el.parentElement) || ls[ls.length - 1];
      t = pick(near.innerText);
    }
    if (!t) { const img = el.querySelector('img[alt]'); if (img) t = pick(img.alt); }
    return t.slice(0, 80);
  };

  // Keep the outermost interactive element when they nest (e.g. <a><button>).
  const candidates = Array.from(document.querySelectorAll(SELECTOR)).filter(isVisible);
  const elements = candidates.filter(el => !candidates.some(o => o !== el && o.contains(el) && o.matches('a[href],button')));

  let overlay = null;
  if (draw) {
    overlay = document.createElement('div');
    overlay.id = OVERLAY_ID;
    overlay.style.cssText = 'position:fixed;inset:0;pointer-events:none;z-index:2147483647;';
    document.documentElement.appendChild(overlay);
  }
  const COLORS = ['#e6194b', '#3cb44b', '#4363d8', '#f58231', '#911eb4', '#008080', '#9a6324', '#800000'];

  const map = [];
  elements.forEach((el, i) => {
    const id = i + 1;
    el.setAttribute(ATTR, String(id));
    const r = el.getBoundingClientRect();
    map.push({
      id,
      selector: '[' + ATTR + '="' + id + '"]',
      cssPath: cssPath(el),
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || null,
      role: el.getAttribute('role') || null,
      text: label(el),
      href: el.getAttribute('href') || null,
      bbox: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)]
    });
    if (draw) {
      const c = COLORS[i % COLORS.length];
      const box = document.createElement('div');
      box.style.cssText = `position:fixed;left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;` +
        `border:2px solid ${c};box-sizing:border-box;`;
      const tag = document.createElement('div');
      tag.textContent = String(id);
      tag.style.cssText = `position:absolute;left:-2px;top:-2px;transform:translateY(-100%);background:${c};color:#fff;` +
        'font:bold 12px/14px Arial,sans-serif;padding:1px 4px;border-radius:2px;direction:ltr;';
      if (r.top < 16) tag.style.transform = 'none';
      box.appendChild(tag);
      overlay.appendChild(box);
    }
  });
  return map;
}
