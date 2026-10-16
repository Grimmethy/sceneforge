'use strict';
// Pure geometry for dragging, resizing and nudging the split panel's boxes, kept free of DOM code so node --test covers
// it (test/boxedit.test.js). A box is [x, y, w, h(, character)] in IMAGE pixels; `tol` is the grab distance in the same
// pixels. Loaded as a plain <script> (window.SFBoxEdit) and with require() in the tests.
(function (root) {
  const MIN = 12;

  // What a press at point p grabs on `box`: {edges: {l, r, t, b}} when it is on the border (two edges = a corner),
  // 'move' when it is inside, or null when it is outside.
  function handleAt(box, p, tol) {
    const [x, y, w, h] = box, inX = p[0] >= x - tol && p[0] <= x + w + tol, inY = p[1] >= y - tol && p[1] <= y + h + tol;
    if (!inX || !inY) return null;
    const l = Math.abs(p[0] - x) <= tol, r = Math.abs(p[0] - (x + w)) <= tol, t = Math.abs(p[1] - y) <= tol, b = Math.abs(p[1] - (y + h)) <= tol;
    // on a narrow box both side handles can match: take the nearer one
    const edges = {l: l && (!r || Math.abs(p[0] - x) <= Math.abs(p[0] - (x + w))), r: r && (!l || Math.abs(p[0] - (x + w)) < Math.abs(p[0] - x)),
                   t: t && (!b || Math.abs(p[1] - y) <= Math.abs(p[1] - (y + h))), b: b && (!t || Math.abs(p[1] - (y + h)) < Math.abs(p[1] - y))};
    if (edges.l || edges.r || edges.t || edges.b) return {edges};
    return p[0] > x && p[0] < x + w && p[1] > y && p[1] < y + h ? 'move' : null;
  }

  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

  // The box after dragging `handle` by (dx, dy) from its `orig` state, kept inside bounds {w, h} and at least MIN big.
  function applyDrag(orig, handle, dx, dy, bounds) {
    let [x, y, w, h] = orig;
    if (handle === 'move') {
      x = clamp(x + dx, 0, bounds.w - w); y = clamp(y + dy, 0, bounds.h - h);
    } else {
      let x0 = x, y0 = y, x1 = x + w, y1 = y + h;
      if (handle.edges.l) x0 = clamp(x0 + dx, 0, x1 - MIN);
      if (handle.edges.r) x1 = clamp(x1 + dx, x0 + MIN, bounds.w);
      if (handle.edges.t) y0 = clamp(y0 + dy, 0, y1 - MIN);
      if (handle.edges.b) y1 = clamp(y1 + dy, y0 + MIN, bounds.h);
      x = x0; y = y0; w = x1 - x0; h = y1 - y0;
    }
    return [Math.round(x), Math.round(y), Math.round(w), Math.round(h)].concat(orig.slice(4));
  }

  // CSS cursor for a handle.
  function cursorFor(handle) {
    if (!handle) return 'crosshair';
    if (handle === 'move') return 'move';
    const {l, r, t, b} = handle.edges;
    if ((l && t) || (r && b)) return 'nwse-resize';
    if ((r && t) || (l && b)) return 'nesw-resize';
    return l || r ? 'ew-resize' : 'ns-resize';
  }

  const api = {MIN, handleAt, applyDrag, cursorFor};
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SFBoxEdit = api;
})(typeof window !== 'undefined' ? window : this);
