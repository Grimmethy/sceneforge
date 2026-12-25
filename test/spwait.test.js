'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// Pull the spNap + spWait block out of the browser script and run it in a vm sandbox with a fake clock.
const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'split.js'), 'utf8');
const start = src.indexOf('const spNap = ');
const end = src.indexOf('// Start a step as a job');
assert.ok(start > 0 && end > start, 'spNap/spWait block not found in web/split.js');
const block = src.slice(start, end);

function load(apiImpl) {
  let now = 1000000;
  const warns = [];
  let timerCalls = 0;
  let apiCalls = 0;
  const ctx = {
    document: {hidden: false, addEventListener() {}, removeEventListener() {}},
    setTimeout(fn, ms) { timerCalls++; now += ms; Promise.resolve().then(fn); return 1; },
    clearTimeout() {},
    Date: {now: () => now},
    console: {warn: m => warns.push(m)},
    api: p => { apiCalls++; return apiImpl(p, apiCalls); },
    JSON, Promise,
  };
  vm.createContext(ctx);
  const {spWait} = vm.runInContext(block + '\n;({spWait})', ctx);
  return {spWait, warns, timerCalls: () => timerCalls, apiCalls: () => apiCalls};
}

test('a job that never finishes past the stall threshold warns once and keeps polling', async () => {
  const h = load((p, n) => {
    if (n >= 200) throw new Error('unknown job');          // stop the endless loop after 200 polls (about 600 s of fake time)
    return {status: 'running', elapsed: n * 3};
  });
  await assert.rejects(h.spWait('j1', 'Find people', () => {}), /unknown job/);
  assert.strictEqual(h.apiCalls(), 200, 'kept polling, never rejected early');
  assert.strictEqual(h.warns.length, 1, 'exactly one stall warning');
  assert.match(h.warns[0], /job j1/);
});

test('a job that completes before the threshold returns its result with no warning', async () => {
  const h = load((p, n) => (n < 3 ? {status: 'running'} : {status: 'done', result: 'R'}));
  const r = await h.spWait('j2', 'Find people', () => {});
  assert.strictEqual(r, 'R');
  assert.strictEqual(h.warns.length, 0);
});

test('an unknown job error rejects on the first failure with no retry', async () => {
  const h = load(() => { throw new Error('unknown job'); });
  await assert.rejects(h.spWait('j3', 'Find people', () => {}), /unknown job/);
  assert.strictEqual(h.apiCalls(), 1);
});

test('spWait adds no timer of its own (only spNap sleeps)', () => {
  const body = block.slice(block.indexOf('async function spWait'));
  assert.doesNotMatch(body, /setTimeout|setInterval/);
});
