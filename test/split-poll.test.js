'use strict';
// Tests for spWait in web/split.js (the job-status poll loop).
// Runner: node:test. Run: node --test test/split-poll.test.js
// spWait only touches `api` and `spNap`, so its source is lifted out of web/split.js and run with mocks for both.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');

const js = fs.readFileSync(path.join(__dirname, '..', 'web', 'split.js'), 'utf8');

const m = js.match(/async function spWait\(([^)]*)\)\s*\{([\s\S]*?)\n\}/);
assert.ok(m, 'async function spWait not found in web/split.js');

// Build spWait with injected api and spNap.
function makeSpWait(api, spNap) {
  return new Function('api', 'spNap', 'return (async function spWait(' + m[1] + ') {' + m[2] + '\n});')(api, spNap);
}

test('spWait: one api call per tick to /api/work/<jid>, returns the done result', async () => {
  const calls = [];
  const responses = [{status: 'running'}, {status: 'running'}, {status: 'done', result: 'R'}];
  const api = async (p) => { calls.push(p); return responses.shift(); };
  const spWait = makeSpWait(api, async () => {});
  const out = await spWait('J1', 'lbl', null);
  assert.strictEqual(out, 'R');
  assert.deepStrictEqual(calls, ['/api/work/J1', '/api/work/J1', '/api/work/J1']);
});

test('spWait: never has more than one api call in flight', async () => {
  let inFlight = 0, maxInFlight = 0;
  const responses = [{status: 'running'}, {status: 'running'}, {status: 'done', result: 1}];
  const api = async () => {
    inFlight++; maxInFlight = Math.max(maxInFlight, inFlight);
    await new Promise(r => setTimeout(r, 5));
    inFlight--;
    return responses.shift();
  };
  const spWait = makeSpWait(api, async () => {});
  await spWait('J2', 'lbl', null);
  assert.strictEqual(maxInFlight, 1);
});

test('spWait: source keeps the poll-ok marker and adds no Promise.all or setInterval', () => {
  assert.match(js, /\/\/ poll-ok: pre-existing job-status poll/);
  assert.doesNotMatch(m[2], /Promise\.all/);
  assert.doesNotMatch(js, /setInterval/);
});
