'use strict';
const test = require('node:test');
const assert = require('node:assert');
const B = require('../web/boxedit.js');

const BOX = [100, 100, 200, 150, 3];
const BOUNDS = {w: 1000, h: 800};

test('handleAt: corners, edges, inside, outside', () => {
  assert.deepStrictEqual(B.handleAt(BOX, [100, 100], 8).edges, {l: true, r: false, t: true, b: false});
  assert.deepStrictEqual(B.handleAt(BOX, [300, 250], 8).edges, {l: false, r: true, t: false, b: true});
  assert.deepStrictEqual(B.handleAt(BOX, [200, 103], 8).edges, {l: false, r: false, t: true, b: false});
  assert.strictEqual(B.handleAt(BOX, [200, 175], 8), 'move');
  assert.strictEqual(B.handleAt(BOX, [20, 20], 8), null);
  assert.strictEqual(B.handleAt(BOX, [307, 175], 8).edges.r, true);      // just outside the border still grabs it
});

test('handleAt: a narrow box grabs the nearer side', () => {
  const narrow = [100, 100, 10, 100];
  assert.deepStrictEqual(B.handleAt(narrow, [102, 150], 8).edges, {l: true, r: false, t: false, b: false});
  assert.deepStrictEqual(B.handleAt(narrow, [108, 150], 8).edges, {l: false, r: true, t: false, b: false});
});

test('applyDrag resizes by the grabbed edges and keeps the character number', () => {
  const r = B.applyDrag(BOX, B.handleAt(BOX, [300, 250], 8), 50, -20, BOUNDS);
  assert.deepStrictEqual(r, [100, 100, 250, 130, 3]);
  const l = B.applyDrag(BOX, B.handleAt(BOX, [100, 175], 8), -30, 999, BOUNDS);      // a left-edge drag ignores dy
  assert.deepStrictEqual(l, [70, 100, 230, 150, 3]);
});

test('applyDrag cannot invert, shrink below the minimum, or leave the image', () => {
  const squash = B.applyDrag(BOX, B.handleAt(BOX, [300, 175], 8), -500, 0, BOUNDS);
  assert.strictEqual(squash[2], B.MIN);
  assert.strictEqual(squash[0], 100);
  const out = B.applyDrag(BOX, B.handleAt(BOX, [100, 100], 8), -999, -999, BOUNDS);
  assert.deepStrictEqual(out.slice(0, 2), [0, 0]);
  const big = B.applyDrag(BOX, B.handleAt(BOX, [300, 250], 8), 5000, 5000, BOUNDS);
  assert.deepStrictEqual([big[0] + big[2], big[1] + big[3]], [1000, 800]);
});

test('applyDrag move keeps the size and stays inside', () => {
  assert.deepStrictEqual(B.applyDrag(BOX, 'move', 40, 10, BOUNDS), [140, 110, 200, 150, 3]);
  assert.deepStrictEqual(B.applyDrag(BOX, 'move', 9999, 9999, BOUNDS), [800, 650, 200, 150, 3]);
  assert.deepStrictEqual(B.applyDrag(BOX, 'move', -9999, -9999, BOUNDS), [0, 0, 200, 150, 3]);
});

test('cursorFor', () => {
  assert.strictEqual(B.cursorFor(null), 'crosshair');
  assert.strictEqual(B.cursorFor('move'), 'move');
  assert.strictEqual(B.cursorFor({edges: {l: true, t: true}}), 'nwse-resize');
  assert.strictEqual(B.cursorFor({edges: {r: true, t: true}}), 'nesw-resize');
  assert.strictEqual(B.cursorFor({edges: {l: true}}), 'ew-resize');
  assert.strictEqual(B.cursorFor({edges: {b: true}}), 'ns-resize');
});
