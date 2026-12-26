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

test('spWait: done on the first tick returns the result with one api call and no nap', async () => {
  const calls = [];
  let naps = 0;
  const api = async (p) => { calls.push(p); return {status: 'done', result: 'D'}; };
  const spWait = makeSpWait(api, async () => { naps++; });
  const out = await spWait('J3', 'lbl', null);
  assert.strictEqual(out, 'D');
  assert.deepStrictEqual(calls, ['/api/work/J3']);
  assert.strictEqual(naps, 0);
});

test('spWait: sleeps 3000 ms after each running tick and not after done', async () => {
  const naps = [];
  const responses = [{status: 'running'}, {status: 'running'}, {status: 'done', result: 'R'}];
  const api = async () => responses.shift();
  const spWait = makeSpWait(api, async (ms) => { naps.push(ms); });
  await spWait('J4', 'lbl', null);
  assert.deepStrictEqual(naps, [3000, 3000]);
});

test('spWait: onTick is called with each running status and not with done', async () => {
  const seen = [];
  const responses = [{status: 'running', elapsed: 1}, {status: 'running', elapsed: 2}, {status: 'done', result: 'R'}];
  const api = async () => responses.shift();
  const spWait = makeSpWait(api, async () => {});
  await spWait('J5', 'lbl', (j) => seen.push(j.elapsed));
  assert.deepStrictEqual(seen, [1, 2]);
});

test('spWait: error status throws the server message', async () => {
  const api = async () => ({status: 'error', error: 'boom'});
  const spWait = makeSpWait(api, async () => {});
  await assert.rejects(() => spWait('J6', 'lbl', null), /boom/);
});

test('spWait: error status with no message throws the fallback text', async () => {
  const api = async () => ({status: 'error'});
  const spWait = makeSpWait(api, async () => {});
  await assert.rejects(() => spWait('J7', 'lbl', null), /the step failed/);
});

test('spWait: unknown job is rethrown at once, not polled again', async () => {
  let calls = 0, naps = 0;
  const api = async () => { calls++; if (calls > 3) return {status: 'done', result: 'X'}; throw new Error('unknown job J8'); };
  const spWait = makeSpWait(api, async () => { naps++; });
  await assert.rejects(() => spWait('J8', 'lbl', null), /unknown job/);
  assert.strictEqual(calls, 1);
  assert.strictEqual(naps, 0);
});

test('spWait: a transient api error naps 3000 ms and asks again', async () => {
  const naps = [];
  const steps = [() => { throw new Error('network blip'); }, () => ({status: 'done', result: 'R'})];
  const api = async () => steps.shift()();
  const spWait = makeSpWait(api, async (ms) => { naps.push(ms); });
  const out = await spWait('J9', 'lbl', null);
  assert.strictEqual(out, 'R');
  assert.deepStrictEqual(naps, [3000]);
});
