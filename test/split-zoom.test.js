'use strict';
// Tests for the split zoom overlay in web/index.html and web/split.js.
// Runner: node:test (repo convention for web/ tests, see test/boxedit.test.js). Run: node --test test/split-zoom.test.js
// MODE: STATIC CHECKS ONLY. No JS harness exists for web/split.js (it needs browser globals: $, document, Image, window),
// so the "opening the overlay with a 4-box list draws 4 boxes" check is NOT asserted here; it stays a manual check.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const webDir = path.join(__dirname, '..', 'web');
const html = fs.readFileSync(path.join(webDir, 'index.html'), 'utf8');
const js = fs.readFileSync(path.join(webDir, 'split.js'), 'utf8');

// Body text of a top-level function declaration, from its header to the closing brace at column 0.
function fnBody(src, name) {
  const m = src.match(new RegExp('function ' + name + '\\([^)]*\\)\\s*\\{([\\s\\S]*?)\\n\\}'));
  assert.ok(m, 'function ' + name + ' not found in web/split.js');
  return m[1];
}

test('index.html: overlay container and second canvas exist', () => {
  assert.match(html, /id="split-zoom"/);
  assert.match(html, /id="split-zoom-canvas"/);
});

test('index.html: overlay starts hidden', () => {
  assert.match(html, /<div id="split-zoom" hidden/);
});

test('index.html: Enlarge control sits next to the split canvas', () => {
  assert.match(html, /<button[^>]*id="splitEnlarge"[^>]*>Enlarge<\/button>/);
});

test('index.html: close button is inside the overlay', () => {
  const overlay = html.indexOf('id="split-zoom"');
  const close = html.indexOf('id="split-zoom-close"');
  const canvas = html.indexOf('id="split-zoom-canvas"');
  assert.ok(overlay >= 0 && close > overlay, 'split-zoom-close must come after the split-zoom container opens');
  assert.ok(close < canvas, 'split-zoom-close must sit before the overlay canvas, inside the overlay');
});

test('split.js: open handler shows the overlay and paints it', () => {
  const body = fnBody(js, 'splitZoomOpen');
  assert.match(body, /\$\('split-zoom'\)/);
  assert.match(body, /z\.hidden = false/);
  assert.match(body, /spZoomPaint\(\)/);
});

test('split.js: close handler hides the overlay', () => {
  const body = fnBody(js, 'splitZoomClose');
  assert.match(body, /\$\('split-zoom'\)/);
  assert.match(body, /z\.hidden = true/);
});

test('split.js: Enlarge button is wired to the open handler', () => {
  assert.match(js, /spEnlarge\.onclick = splitZoomOpen;/);
});

test('split.js: close handler is called from the overlay click handler', () => {
  assert.match(js, /splitZoomClose\(\);/);
});

test('split.js: spZoomPaint draws the shared splitDraw into split-zoom-canvas', () => {
  const body = fnBody(js, 'spZoomPaint');
  assert.match(body, /\$\('split-zoom-canvas'\)/);
  assert.match(body, /splitDraw\(zc, scale\)/);
});

test('split.js: splitDraw is the shared draw routine (defined once)', () => {
  const defs = js.match(/function splitDraw\(/g) || [];
  assert.strictEqual(defs.length, 1);
});
