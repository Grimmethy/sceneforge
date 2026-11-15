'use strict';
// Source-level checks for the Suggest wait state in web/regen.js. No DOM or fake clock is available in this repo's test setup,
// so these assert the shape of the code, not the rendered behaviour. The 375 px layout is not covered.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');

const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'regen.js'), 'utf8');

test('old fixed wait string is gone', () => {
  assert.ok(!src.includes('is looking at the sprite'));
});

test('queued status line shows the age in minutes', () => {
  assert.ok(src.includes('waiting for Agent Manager, '));
  assert.ok(src.includes("' min'"));
});

test('hint is armed by exactly one setTimeout of 30000 and there is no setInterval', () => {
  assert.ok(!src.includes('setInterval'));
  const calls = src.match(/setTimeout\(/g) || [];
  assert.equal(calls.length, 1);
  assert.ok(src.includes('}, 30000);'));
});

test('hint timer is cleared on done, error and cancel', () => {
  assert.ok(src.includes('finally { stopHint();'));
});
