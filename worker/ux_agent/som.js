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

  const AT_ATTR = 'data-som-at';
  document.querySelectorAll('[' + AT_ATTR + ']').forEach(el => el.removeAttribute(AT_ATTR));
  const GRID = 5, MIN_SIDE = 24;

  // Where the element can be seen and clicked, or null. Looks at a grid of points over its part
  // inside the viewport, so a centre under a sticky header or below the fold does not hide it.
  // box: the uncovered area (for the drawing); at: a clickable point when the centre is not one.
  const spotOf = (el) => {
    const r = el.getBoundingClientRect();
    if (r.width < 4 || r.height < 4) return null;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || parseFloat(st.opacity) < 0.05) return null;
    if (el.disabled) return null;
    const left = Math.max(r.left, 0), top = Math.max(r.top, 0);
    const w = Math.min(r.right, vw) - left, h = Math.min(r.bottom, vh) - top;
    if (w < Math.min(MIN_SIDE, r.width) || h < Math.min(MIN_SIDE, r.height)) return null;  // outside or a sliver
    const hit = (x, y) => {
      const t = document.elementFromPoint(x, y);
      return !!t && (t === el || el.contains(t) || (t.closest('label') && t.closest('label').control === el));
    };
    const points = [];
    for (let i = 0; i < GRID; i++)
      for (let j = 0; j < GRID; j++) {
        const x = left + w * (i + 0.5) / GRID, y = top + h * (j + 0.5) / GRID;
        if (hit(x, y)) points.push([x, y]);
      }
    const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    const centre = cx >= 0 && cx < vw && cy >= 0 && cy < vh && hit(cx, cy);
    if (!centre && points.length < GRID) return null;  // under a modal, clipped away, or barely showing
    const all = centre && !points.length ? [[cx, cy]] : points;
    const xs = all.map(p => p[0]), ys = all.map(p => p[1]);
    const box = [Math.max(left, Math.min(...xs) - w / GRID / 2), Math.max(top, Math.min(...ys) - h / GRID / 2),
                 Math.min(left + w, Math.max(...xs) + w / GRID / 2), Math.min(top + h, Math.max(...ys) + h / GRID / 2)];
    const mx = left + w / 2, my = top + h / 2;
    const far = (p) => (p[0] - mx) ** 2 + (p[1] - my) ** 2;
    return { box, at: centre ? null : all.reduce((a, b) => far(b) < far(a) ? b : a) };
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
      // Sites sometimes point several <label for> at one field (a total line, an error message).
      // Prefer a wrapping label, else the closest one before the field, else the closest after it.
      const ls = Array.from(el.labels);  // in document order
      const before = ls.filter(l => l.compareDocumentPosition(el) & Node.DOCUMENT_POSITION_FOLLOWING);
      const near = ls.find(l => l.contains(el)) || before[before.length - 1] || ls[0];
      t = pick(near.innerText);
    }
    if (!t) { const img = el.querySelector('img[alt]'); if (img) t = pick(img.alt); }
    return Array.from(t).slice(0, 80).join('');  // never half an emoji
  };

  // Product cards put the price after name, rating and description, so truncating the label loses
  // it. Prices are read from the whole text and returned separately (at most two: before/after sale).
  const NUM = '\\d+(?:[.,]\\d{3})*(?:[.,]\\d{1,2})?';
  const CUR = '(?:₪|ש["״]ח|\\$|€)';
  const GAP = '[\\s\\u200e\\u200f]*';
  const PRICE = new RegExp(CUR + GAP + NUM + '|' + NUM + GAP + CUR, 'g');
  const pricesOf = (el) => {
    const text = (el.innerText || el.value || el.getAttribute('aria-label') || '').replace(/\s+/g, ' ');
    return [...new Set(text.match(PRICE) || [])].slice(0, 2);
  };

  // Computed colours may be rgb(), oklab(), oklch(), color(srgb ...), so let the canvas convert
  // them: paint one pixel and read it back.
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1;
  const g = canvas.getContext('2d', { willReadFrequently: true });
  const colorCache = new Map();
  const rgba = (c) => {
    if (!colorCache.has(c)) {
      g.clearRect(0, 0, 1, 1);
      g.fillStyle = 'rgba(0,0,0,0)';  // stays if the colour cannot be parsed
      g.fillStyle = c;
      g.fillRect(0, 0, 1, 1);
      const d = g.getImageData(0, 0, 1, 1).data;
      colorCache.set(c, [d[0], d[1], d[2], d[3] / 255]);
    }
    return colorCache.get(c);
  };
  const over = ([r, g2, b, a], under) => [r, g2, b].map((v, i) => v * a + under[i] * (1 - a));
  const lum = ([r, g, b]) => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
  const opacityOf = (el) => { let o = 1;
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity);
    return o; };
  const faded = ([r, g2, b, a], el) => [r, g2, b, a * opacityOf(el)];
  // Colour actually behind an element (its own and its ancestors' backgrounds, composited), or
  // null when an image or gradient is there and the colour cannot be known.
  const bgOf = (el) => {
    const layers = [];
    for (let n = el; n && n.nodeType === 1; n = n.parentElement) {
      const st = getComputedStyle(n);
      if (st.backgroundImage !== 'none') return null;
      const c = faded(rgba(st.backgroundColor), n);
      if (c[3] > 0) layers.push(c);
      if (c[3] >= 0.99) break;
    }
    return layers.reduceRight((under, c) => over(c, under), [255, 255, 255]);
  };
  const NO_TEXT_INPUTS = ['checkbox', 'radio', 'range', 'color', 'image'];
  // The elements that really draw this element's text: often child spans, not the element itself.
  const textElements = (el) => {
    if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT')
      return !NO_TEXT_INPUTS.includes(el.type) && el.value ? [el] : [];
    const found = new Set(), range = document.createRange();
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const node = walker.currentNode, p = node.parentElement;
      if (!node.nodeValue.trim()) continue;
      const decorative = p.closest('[aria-hidden=true]');
      if (decorative && decorative !== el && el.contains(decorative)) continue;
      range.selectNodeContents(node);
      const box = range.getBoundingClientRect(), own = p.getBoundingClientRect();
      if (box.width < 2 || box.height < 2) continue;                      // display:none
      if (p !== el && (own.width <= 1 || own.height <= 1)) continue;      // screen-reader-only text
      if (getComputedStyle(p).visibility === 'hidden' || opacityOf(p) < 0.05) continue;
      found.add(p);
    }
    return [...found];
  };
  const paleText = (el) => {
    const under = bgOf(el);
    if (!under) return false;
    const fg = lum(over(faded(rgba(getComputedStyle(el).color), el), under)), bg = lum(under);
    return (Math.max(fg, bg) + 0.05) / (Math.min(fg, bg) + 0.05) < 3;
  };

  // UX hints the model cannot reliably see in a small JPEG.
  const hintsFor = (el, r) => {
    const h = [], texts = textElements(el);
    if (texts.some(paleText)) h.push('low-contrast');
    if (texts.some(t => parseFloat(getComputedStyle(t).fontSize) < 12)) h.push('tiny-text');
    if (r.width < 24 || r.height < 24) h.push('small-target');
    if (r.bottom > vh || r.top < 0 || r.left < -1 || r.right > vw + 1) h.push('partly-offscreen');
    return h;
  };

  // Keep the outermost interactive element when they nest (e.g. <a><button>).
  const spots = new Map(Array.from(document.querySelectorAll(SELECTOR), el => [el, spotOf(el)]));
  const candidates = [...spots.keys()].filter(el => spots.get(el));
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
    const { box: [bl, bt, br, bb], at } = spots.get(el);
    // browser.perform clicks here; offsets are from the padding box, as Playwright expects
    if (at) el.setAttribute(AT_ATTR, (at[0] - r.left - el.clientLeft) + ',' + (at[1] - r.top - el.clientTop));
    map.push({
      id,
      selector: '[' + ATTR + '="' + id + '"]',
      cssPath: cssPath(el),
      tag: el.tagName.toLowerCase(),
      type: el.getAttribute('type') || null,
      role: el.getAttribute('role') || null,
      text: label(el),
      prices: pricesOf(el),
      href: el.getAttribute('href') || null,
      bbox: [Math.round(r.left), Math.round(r.top), Math.round(r.width), Math.round(r.height)],
      hints: hintsFor(el, r)
    });
    if (draw) {
      const c = COLORS[i % COLORS.length];
      const box = document.createElement('div');
      box.style.cssText = `position:fixed;left:${bl}px;top:${bt}px;width:${br - bl}px;height:${bb - bt}px;` +
        `border:2px solid ${c};box-sizing:border-box;`;
      const tag = document.createElement('div');
      tag.textContent = String(id);
      tag.style.cssText = `position:absolute;left:-2px;top:-2px;transform:translateY(-100%);background:${c};color:#fff;` +
        'font:bold 12px/14px Arial,sans-serif;padding:1px 4px;border-radius:2px;direction:ltr;';
      if (bt < 16) tag.style.transform = 'none';
      box.appendChild(tag);
      overlay.appendChild(box);
    }
  });
  return map;
}
