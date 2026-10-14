'use strict';

// The editor's tilt geometry: clockwise-positive degrees about the feet. Pure functions, no DOM (web/tilt.js).
// The pinned fact is the one test/test_tilt.py pins against the server export: tilting a tall bar 90 degrees clockwise about its feet puts its top to the RIGHT.

const test = require('node:test');
const assert = require('node:assert/strict');
const {clampTilt, nudgeTilt, toLayerSpace, rotatedCorners} = require('../web/tilt.js');

const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-9, `${a} is not ${b}`);
const nearPt = (p, x, y) => { near(p.x, x); near(p.y, y); };
const pivot = {x: 200, y: 200};

test('toLayerSpace: a point right of the feet is the top of a bar tilted 90 clockwise', () => {
  nearPt(toLayerSpace({x: 250, y: 200}, pivot, 90), 200, 150);    // the bar's top (50 above the feet) is now 50 to the right
  nearPt(toLayerSpace({x: 150, y: 200}, pivot, -90), 200, 150);   // and 50 to the left for -90
  nearPt(toLayerSpace({x: 200, y: 250}, pivot, 180), 200, 150);   // 180 puts the top below the feet
});

test('toLayerSpace: the old upright spot is empty after a tilt, the feet never move, 0 is the identity', () => {
  const up = toLayerSpace({x: 200, y: 150}, pivot, 90);           // where the upright top lands in layer space: 50 left of the bar
  nearPt(up, 150, 200);
  nearPt(toLayerSpace(pivot, pivot, 37), 200, 200);
  nearPt(toLayerSpace({x: 13, y: 77}, pivot, 0), 13, 77);
});

test('toLayerSpace undoes a forward tilt of the same corner', () => {
  for (const deg of [-135, -45, 10, 90, 170]) {
    const [tl] = rotatedCorners({l: 190, t: 100, w: 20, h: 100}, pivot, deg);
    nearPt(toLayerSpace(tl, pivot, deg), 190, 100);
  }
});

test('rotatedCorners: 0 is the rectangle, 90 clockwise swings the top edge to the right of the feet', () => {
  const rect = {l: 190, t: 100, w: 20, h: 100};                   // a 20x100 bar standing on the pivot
  const c0 = rotatedCorners(rect, pivot, 0);
  nearPt(c0[0], 190, 100); nearPt(c0[2], 210, 200);
  const c = rotatedCorners(rect, pivot, 90);
  nearPt(c[0], 300, 190);   // top-left -> far end, upper side
  nearPt(c[1], 300, 210);   // top-right -> far end, lower side
  nearPt(c[2], 200, 210);   // bottom-right stays at the feet, on the lower side
  nearPt(c[3], 200, 190);
});

test('clampTilt: limits of -180..180, non-finite input is 0', () => {
  assert.equal(clampTilt(500), 180); assert.equal(clampTilt(-500), -180); assert.equal(clampTilt(12.5), 12.5);
  for (const bad of [NaN, Infinity, undefined, 'lean']) assert.equal(clampTilt(bad), 0);
});

test('nudgeTilt: adds the step and stays inside the limits', () => {
  assert.equal(nudgeTilt(0, 1), 1); assert.equal(nudgeTilt(10, -5), 5);
  assert.equal(nudgeTilt(179, 5), 180); assert.equal(nudgeTilt(-179, -5), -180); assert.equal(nudgeTilt(undefined, 1), 1);
});
