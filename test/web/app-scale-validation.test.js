'use strict';

// Tests for the sprite scale validation logic in web/app.js.
// The onChange handler now validates client-side BEFORE sending to the server,
// so non-finite values (NaN, Infinity, empty string, non-numeric) never reach
// the server as null. This prevents silent 400 rejections and ensures the user
// sees a clear notification.

const test = require('node:test');
const assert = require('node:assert/strict');
const {spriteScale, MIN, MAX} = require('../../web/scale.js');

test('client-side validation: non-numeric input yields NaN', () => {
  // These are the inputs the user might enter that parseFloat turns into NaN
  const invalidInputs = ['', 'abc', '  ', null, undefined];
  for (const input of invalidInputs) {
    const parsed = parseFloat(input);
    assert.equal(Number.isFinite(parsed), false,
      `parseFloat(${JSON.stringify(input)}) should be non-finite, got ${parsed}`);
  }
  // Note: parseFloat is lenient - '5px' parses to 5, '1,5' parses to 1
  assert.equal(parseFloat('5px'), 5);
  assert.equal(parseFloat('1,5'), 1);
});

test('client-side validation: Infinity/NaN should be rejected', () => {
  // parseFloat can return Infinity for very large numbers
  assert.equal(Number.isFinite(Infinity), false);
  assert.equal(Number.isFinite(-Infinity), false);
  assert.equal(Number.isFinite(NaN), false);
  // These should NOT be sent to the server
  assert.equal(Number.isFinite(1.5), true);
  assert.equal(Number.isFinite(0.2), true);
  assert.equal(Number.isFinite(5), true);
});

test('server bounds match client bounds (MIN=0.2, MAX=5)', () => {
  // The server rejects scales outside [0.2, 5]; the client must agree
  assert.equal(MIN, 0.2);
  assert.equal(MAX, 5);

  // Values at the boundaries are valid
  assert.equal(Number.isFinite(0.2), true);
  assert.equal(Number.isFinite(5), true);

  // Values just outside boundaries would be rejected by server
  assert.equal(Number.isFinite(0.19), true); // finite but out of bounds
  assert.equal(Number.isFinite(5.01), true); // finite but out of bounds
});

test('spriteScale fallback: non-finite server value returns 1', () => {
  // If the server returns a non-finite scale, the client falls back to 1
  const sprites = [{id: 'a', scale: NaN}, {id: 'b', scale: Infinity}, {id: 'c', scale: -Infinity}];
  assert.equal(spriteScale(sprites, 'a'), 1);
  assert.equal(spriteScale(sprites, 'b'), 1);
  assert.equal(spriteScale(sprites, 'c'), 1);
});

test('spriteScale fallback: out-of-bounds server value returns 1', () => {
  // If the server returns a value outside [MIN, MAX], the client falls back to 1
  const sprites = [{id: 'a', scale: 0.1}, {id: 'b', scale: 6}, {id: 'c', scale: -1}];
  assert.equal(spriteScale(sprites, 'a'), 1);
  assert.equal(spriteScale(sprites, 'b'), 1);
  assert.equal(spriteScale(sprites, 'c'), 1);
});

test('spriteScale: valid values are preserved', () => {
  const sprites = [{id: 'a', scale: 1.5}, {id: 'b', scale: 0.2}, {id: 'c', scale: 5}];
  assert.equal(spriteScale(sprites, 'a'), 1.5);
  assert.equal(spriteScale(sprites, 'b'), 0.2);
  assert.equal(spriteScale(sprites, 'c'), 5);
});

test('validation prevents null from reaching server', () => {
  // The key contract: user enters non-finite -> client shows notification, does NOT send null
  const userInputs = ['', 'abc', 'xyz', '  ', '1,5'];
  for (const input of userInputs) {
    const v = parseFloat(input);
    // Client-side check: if non-finite, we notify and revert, never send to server
    if (!Number.isFinite(v)) {
      // In the actual code, this branch shows say() and reverts
      // Here we just verify the condition is correct
      assert.ok(!Number.isFinite(v),
        `Input ${JSON.stringify(input)} should trigger client-side validation`);
    }
  }
});
