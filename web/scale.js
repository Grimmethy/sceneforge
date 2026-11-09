'use strict';
// A sprite's size factor, kept free of DOM code so node --test can cover it (test/scale.test.js).
// The server (PATCH /api/sprites/<id> {scale}, cut.composite) draws a layer at h * scale; the preview must do the same.
// Loaded as a plain <script> in the page (attaches to window.SFScale) and with require() in the tests.
(function (root) {
  const MIN = 0.2, MAX = 5;     // the server rejects anything outside this

  function spriteScale(sprites, id) {
    const m = (sprites || []).find(s => s.id === id);
    const v = m && m.scale;
    return typeof v === 'number' && Number.isFinite(v) && v >= MIN && v <= MAX ? v : 1;
  }

  const api = {MIN, MAX, spriteScale};
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.SFScale = api;
})(typeof window !== 'undefined' ? window : this);
