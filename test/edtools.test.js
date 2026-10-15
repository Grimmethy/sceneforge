'use strict';
const test = require('node:test');
const assert = require('node:assert');
const E = require('../web/edtools-core.js');

const img = (w, h, fn) => { const data = new Uint8ClampedArray(w * h * 4); for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) data.set(fn(x, y), (y * w + x) * 4); return {data, w, h}; };
const alphaAt = (im, x, y) => im.data[(y * im.w + x) * 4 + 3];
const count = m => m.reduce((a, b) => a + b, 0);

test('wand selects the contiguous colour region only', () => {
  // red | blue | red : the far red is not reached from the left red when contiguous
  const im = img(9, 3, x => x < 3 || x >= 6 ? [255, 0, 0, 255] : [0, 0, 255, 255]);
  assert.strictEqual(count(E.floodSelect(im, 1, 1, 10, true)), 9);
  assert.strictEqual(count(E.floodSelect(im, 1, 1, 10, false)), 18);
});

test('wand tolerance widens the selection and transparent pixels match each other', () => {
  const im = img(4, 1, x => [100 + x * 20, 0, 0, 255]);
  assert.strictEqual(count(E.floodSelect(im, 0, 0, 5, true)), 1);
  assert.strictEqual(count(E.floodSelect(im, 0, 0, 45, true)), 3);
  const clear = img(3, 3, () => [1, 2, 3, 0]);
  assert.strictEqual(count(E.floodSelect(clear, 1, 1, 0, true)), 9);
  assert.strictEqual(count(E.floodSelect(clear, -1, 1, 0, true)), 0);   // outside the image
});

test('polygon mask fills a square and respects concave shapes', () => {
  assert.strictEqual(count(E.polygonMask([[2, 2], [6, 2], [6, 6], [2, 6]], 10, 10)), 16);
  assert.strictEqual(count(E.polygonMask([[0, 0], [5, 0]], 10, 10)), 0);
  // a "U": the notch between the arms is outside
  const u = E.polygonMask([[0, 0], [3, 0], [3, 6], [6, 6], [6, 0], [9, 0], [9, 9], [0, 9]], 10, 10);
  assert.strictEqual(u[2 * 10 + 4], 0);
  assert.strictEqual(u[2 * 10 + 1], 1);
});

test('side mask is the right-hand side of the drawn line', () => {
  // drawn downwards at x=5: the right-hand side as seen on screen is x < 5 when travelling down? check by pixel
  const m = E.sideMask([5, 0], [5, 10], 10, 10);
  assert.strictEqual(m[3 * 10 + 2], 1);       // left on screen = the right-hand side of a downward traveller
  assert.strictEqual(m[3 * 10 + 8], 0);
  const up = E.sideMask([5, 10], [5, 0], 10, 10);
  assert.strictEqual(up[3 * 10 + 8], 1);
  assert.strictEqual(count(E.sideMask([1, 1], [1, 1], 4, 4)), 0);
});

test('applyMask: erase, keep, restore', () => {
  const orig = img(4, 1, () => [9, 9, 9, 255]);
  const cur = img(4, 1, () => [9, 9, 9, 255]);
  const mask = Uint8Array.from([1, 1, 0, 0]);
  assert.strictEqual(E.applyMask(cur, mask, 'erase'), 2);
  assert.deepStrictEqual([0, 1, 2, 3].map(x => alphaAt(cur, x, 0)), [0, 0, 255, 255]);
  assert.strictEqual(E.applyMask(cur, Uint8Array.from([1, 0, 0, 0]), 'restore', orig), 1);
  assert.strictEqual(alphaAt(cur, 0, 0), 255);
  E.applyMask(cur, mask, 'keep');   // only pixels 0 and 1 may stay; 1 was erased earlier, 0 was restored
  assert.deepStrictEqual([0, 1, 2, 3].map(x => alphaAt(cur, x, 0)), [255, 0, 0, 0]);
  assert.throws(() => E.applyMask(cur, new Uint8Array(3), 'erase'));
  assert.strictEqual(E.applyMask(cur, mask, 'restore', null), 0);
});

test('extract keeps only the selected pixels and reports their box', () => {
  const im = img(6, 4, () => [1, 1, 1, 255]);
  const mask = E.polygonMask([[2, 1], [5, 1], [5, 3], [2, 3]], 6, 4);
  const r = E.extract(im, mask);
  assert.deepStrictEqual(r.box, [2, 1, 3, 2]);
  assert.strictEqual(alphaAt(r.img, 0, 0), 0);
  assert.strictEqual(alphaAt(r.img, 3, 2), 255);
  assert.strictEqual(E.extract(im, new Uint8Array(24)).box, null);
});

test('history undoes and redoes, is capped, and a new edit drops the redo branch', () => {
  const h = new E.History(3);
  h.push('a'); h.push('b'); h.push('c'); h.push('d');
  assert.strictEqual(h.past.length, 3);
  assert.strictEqual(h.undo('e'), 'd');
  assert.strictEqual(h.redo('d'), 'e');
  assert.strictEqual(h.undo('e'), 'd');
  h.push('x');
  assert.strictEqual(h.redo('x'), null);
  const empty = new E.History();
  assert.strictEqual(empty.undo('z'), null);
});
