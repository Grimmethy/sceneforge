'use strict';

// A sprite's size factor in the editor preview (web/scale.js). The server draws a layer at h * scale; the preview must agree.

const test = require('node:test');
const assert = require('node:assert/strict');
const {spriteScale, MIN, MAX} = require('../web/scale.js');

const lib = [{id: 'a', scale: 1.5}, {id: 'b'}, {id: 'c', scale: 'big'}, {id: 'd', scale: 0.1}, {id: 'e', scale: 6},
             {id: 'f', scale: NaN}, {id: 'g', scale: true}, {id: 'h', scale: 0.2}, {id: 'i', scale: 5}, {id: 'ab', scale: 2}, {id: 'n', scale: null}];

test('a set, valid scale is used', () => {
  assert.equal(spriteScale(lib, 'a'), 1.5);
  assert.equal(spriteScale(lib, 'h'), 0.2);
  assert.equal(spriteScale(lib, 'i'), 5);
});

test('anything missing or invalid means 1, the same as the server', () => {
  for (const id of ['b', 'c', 'd', 'e', 'f', 'g', 'n', 'nope']) assert.equal(spriteScale(lib, id), 1, id);
  assert.equal(spriteScale(undefined, 'a'), 1);
  assert.equal(spriteScale([], 'a'), 1);
});

test('ids match exactly, not by prefix', () => {
  assert.equal(spriteScale(lib, 'a'), 1.5);
  assert.equal(spriteScale(lib, 'ab'), 2);
  assert.equal(spriteScale([{id: 'ab', scale: 2}], 'a'), 1);
});

test('the bounds are the server\'s', () => {
  assert.equal(MIN, 0.2);
  assert.equal(MAX, 5);
});
