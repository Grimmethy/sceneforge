'use strict';
// Pure geometry for a layer's tilt, kept free of DOM code so node --test can cover it (test/tilt.test.js).
// A tilt is in DEGREES, clockwise positive as seen on screen (y points down), about the layer's feet (the x,y anchor).
// The server export (server/core/cut.py composite) uses the same convention; test/test_tilt.py pins the same facts.
// Loaded as a plain <script> in the page (attaches to window.SFTilt) and with require() in the tests.
(function (root) {
  const LIMIT = 180;   // the server clamps the stored value to -180..180

  function clampTilt(deg) {
    const v = Number(deg);
    return Number.isFinite(v) ? Math.max(-LIMIT, Math.min(LIMIT, v)) : 0;
  }

  function nudgeTilt(deg, step) { return clampTilt(clampTilt(deg) + step); }

  // Where a screen point lands in the layer's own, untilted space: the inverse of tilting about `pivot`.
  function toLayerSpace(p, pivot, deg) {
    const t = clampTilt(deg) * Math.PI / 180, c = Math.cos(t), s = Math.sin(t), dx = p.x - pivot.x, dy = p.y - pivot.y;
    return {x: pivot.x + dx * c + dy * s, y: pivot.y - dx * s + dy * c};
  }

  // The four corners (top-left, top-right, bottom-right, bottom-left) of rect {l, t, w, h} tilted about `pivot`.
  function rotatedCorners(rect, pivot, deg) {
    const t = clampTilt(deg) * Math.PI / 180, c = Math.cos(t), s = Math.sin(t);
    return [[rect.l, rect.t], [rect.l + rect.w, rect.t], [rect.l + rect.w, rect.t + rect.h], [rect.l, rect.t + rect.h]].map(([x, y]) => {
      const dx = x - pivot.x, dy = y - pivot.y;
      return {x: pivot.x + dx * c - dy * s, y: pivot.y + dx * s + dy * c};
    });
  }

  const api = {LIMIT, clampTilt, nudgeTilt, toLayerSpace, rotatedCorners};
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SFTilt = api;
})(typeof window !== 'undefined' ? window : this);
