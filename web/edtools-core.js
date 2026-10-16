'use strict';
// Pure pixel logic for the sprite editor's lasso / polygon / magic wand / slice / undo, free of DOM code so
// node --test covers it (test/edtools.test.js). Images are {data: Uint8ClampedArray RGBA, w, h}; a mask is a
// Uint8Array of w*h, 1 = selected. Loaded as a plain <script> (window.SFEdit) and with require() in the tests.
(function (root) {
  const MAX_UNDO = 25;

  // Magic wand: pixels within `tol` (0..255, largest per-channel difference incl. alpha) of the clicked one,
  // reached through 4-neighbour steps (contiguous) or anywhere in the image. Two see-through pixels always match.
  function floodSelect(img, x, y, tol, contiguous) {
    const {data, w, h} = img, mask = new Uint8Array(w * h);
    x = Math.floor(x); y = Math.floor(y);
    if (x < 0 || y < 0 || x >= w || y >= h) return mask;
    const s = (y * w + x) * 4, r = data[s], g = data[s + 1], b = data[s + 2], a = data[s + 3];
    const match = i => {
      const o = i * 4, pa = data[o + 3];
      if (a < 8 && pa < 8) return true;
      return Math.max(Math.abs(data[o] - r), Math.abs(data[o + 1] - g), Math.abs(data[o + 2] - b), Math.abs(pa - a)) <= tol;
    };
    if (!contiguous) { for (let i = 0; i < w * h; i++) if (match(i)) mask[i] = 1; return mask; }
    const stack = [y * w + x]; mask[stack[0]] = 1;
    while (stack.length) {
      const i = stack.pop(), px = i % w, py = (i - px) / w;
      for (const j of [px > 0 ? i - 1 : -1, px < w - 1 ? i + 1 : -1, py > 0 ? i - w : -1, py < h - 1 ? i + w : -1]) {
        if (j >= 0 && !mask[j] && match(j)) { mask[j] = 1; stack.push(j); }
      }
    }
    return mask;
  }

  // Inside of a closed polygon (even-odd rule), sampled at pixel centres. points: [[x, y], ...] in image pixels.
  function polygonMask(points, w, h) {
    const mask = new Uint8Array(w * h), n = points.length;
    if (n < 3) return mask;
    for (let y = 0; y < h; y++) {
      const cy = y + 0.5, xs = [];
      for (let i = 0, j = n - 1; i < n; j = i++) {
        const [x1, y1] = points[j], [x2, y2] = points[i];
        if ((y1 <= cy) !== (y2 <= cy)) xs.push(x1 + (cy - y1) * (x2 - x1) / (y2 - y1));
      }
      xs.sort((p, q) => p - q);
      for (let k = 0; k + 1 < xs.length; k += 2) {
        for (let x = Math.max(0, Math.ceil(xs[k] - 0.5)); x < Math.min(w, Math.ceil(xs[k + 1] - 0.5)); x++) mask[y * w + x] = 1;
      }
    }
    return mask;
  }

  // The half-plane on the RIGHT-hand side of the line p -> q as seen on screen (y down): "cut off the right side".
  function sideMask(p, q, w, h) {
    const mask = new Uint8Array(w * h), dx = q[0] - p[0], dy = q[1] - p[1];
    if (!dx && !dy) return mask;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (dx * (y + 0.5 - p[1]) - dy * (x + 0.5 - p[0]) > 0) mask[y * w + x] = 1;
    return mask;
  }

  const sameSize = (m, img) => m.length === img.w * img.h;

  // op 'erase' = selected pixels go transparent; 'keep' = everything NOT selected goes; 'restore' = selected pixels
  // come back from `orig` (same size, or null: nothing happens). Returns how many pixels changed.
  function applyMask(img, mask, op, orig) {
    if (!sameSize(mask, img)) throw new Error('mask does not fit the image');
    let n = 0;
    for (let i = 0; i < mask.length; i++) {
      const o = i * 4;
      if (op === 'restore') {
        if (!mask[i] || !orig) continue;
        for (let k = 0; k < 4; k++) if (img.data[o + k] !== orig.data[o + k]) { n++; break; }
        for (let k = 0; k < 4; k++) img.data[o + k] = orig.data[o + k];
      } else if ((op === 'erase') === !!mask[i]) {
        if (img.data[o + 3]) n++;
        img.data[o + 3] = 0;
      }
    }
    return n;
  }

  // A copy holding only the selected pixels (the rest transparent), plus its tight bounding box or null if empty.
  function extract(img, mask) {
    const out = {data: new Uint8ClampedArray(img.data.length), w: img.w, h: img.h};
    let x0 = img.w, y0 = img.h, x1 = -1, y1 = -1;
    for (let i = 0; i < mask.length; i++) {
      const o = i * 4;
      if (!mask[i] || !img.data[o + 3]) continue;
      for (let k = 0; k < 4; k++) out.data[o + k] = img.data[o + k];
      const x = i % img.w, y = (i - x) / img.w;
      if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
    }
    return {img: out, box: x1 < 0 ? null : [x0, y0, x1 - x0 + 1, y1 - y0 + 1]};
  }

  // Undo / redo of whole-image snapshots (ImageData-like). push() BEFORE a change; undo/redo take the CURRENT state.
  class History {
    constructor(limit) { this.limit = limit || MAX_UNDO; this.past = []; this.future = []; }
    push(snap) { this.past.push(snap); if (this.past.length > this.limit) this.past.shift(); this.future = []; }
    undo(current) { if (!this.past.length) return null; this.future.push(current); return this.past.pop(); }
    redo(current) { if (!this.future.length) return null; this.past.push(current); return this.future.pop(); }
    clear() { this.past = []; this.future = []; }
  }

  const api = {floodSelect, polygonMask, sideMask, applyMask, extract, History, MAX_UNDO};
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SFEdit = api;
})(typeof window !== 'undefined' ? window : this);
