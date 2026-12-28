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

const START = 1000000;

function load(apiImpl) {
  let now = START;
  const warns = [];
  const warnAt = [];
  const naps = [];
  let timerCalls = 0;
  let apiCalls = 0;
  const ctx = {
    document: {hidden: false, addEventListener() {}, removeEventListener() {}},
    setTimeout(fn, ms) { timerCalls++; naps.push(ms); now += ms; Promise.resolve().then(fn); return 1; },
    clearTimeout() {},
    Date: {now: () => now},
    console: {warn: m => { warns.push(m); warnAt.push(now); }},
    api: p => { apiCalls++; return apiImpl(p, apiCalls); },
    JSON, Promise,
  };
  vm.createContext(ctx);
  const {spWait} = vm.runInContext(block + '\n;({spWait})', ctx);
  return {spWait, warns, warnAt, naps, timerCalls: () => timerCalls, apiCalls: () => apiCalls};
}

// A job that reports running for the first k polls, then done with the given result.
function runningThen(k, result) {
  return (p, n) => (n > k ? {status: 'done', result} : {status: 'running'});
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

test('each poll waits exactly 3000 ms of fake time before the next (naps recorded by the fake clock)', async () => {
  const h = load(runningThen(3, 'R'));          // polls 1-3 running (3 naps), poll 4 done
  const r = await h.spWait('j4', 'Find people', () => {});
  assert.strictEqual(r, 'R');
  assert.deepStrictEqual(h.naps, [3000, 3000, 3000]);
  assert.strictEqual(h.timerCalls(), h.naps.length);
});

test('no stall warning when the job finishes on the poll where the elapsed time first reaches 5 minutes', async () => {
  // poll n sees elapsed (n-1)*3000 ms; poll 101 sees exactly 300000 ms, which is not past the threshold
  const h = load(runningThen(101, 'R'));       // poll 101 is the last running poll (warning check runs at 300000 ms and must stay silent); poll 102 is done
  await h.spWait('j5', 'Find people', () => {});
  assert.strictEqual(h.warns.length, 0, 'no warning at exactly 5 minutes');
});

test('the stall warning fires on the first poll past 5 minutes (303 s), not at the boundary', async () => {
  // poll 102 is the first running poll with elapsed 303000 ms > 300000 ms
  const h = load((p, n) => (n >= 103 ? {status: 'done', result: 'R'} : {status: 'running'}));
  await h.spWait('j6', 'Find people', () => {});
  assert.strictEqual(h.warns.length, 1, 'exactly one stall warning');
  assert.strictEqual(h.warnAt[0] - START, 303000, 'warning fired at 303 s of fake time');
});

test('the stall warning names the step label and the job id', async () => {
  const h = load((p, n) => (n >= 103 ? {status: 'done', result: 'R'} : {status: 'running'}));
  await h.spWait('j7', 'Find people', () => {});
  assert.strictEqual(h.warns[0], 'Find people: job j7 still running after 303 s');
});

test('a transient poll error (not unknown job) is retried after a 3000 ms nap and returns the result', async () => {
  const h = load((p, n) => {
    if (n === 1) throw new Error('network down');
    return {status: 'done', result: 'R'};
  });
  const r = await h.spWait('j8', 'Find people', () => {});
  assert.strictEqual(r, 'R');
  assert.strictEqual(h.apiCalls(), 2, 'asked again after the blip');
  assert.deepStrictEqual(h.naps, [3000]);
});

test('a job in error status rejects with its error message and is not polled again', async () => {
  const h = load((p, n) => {
    if (n >= 5) throw new Error('unknown job');      // bound the loop so a broken block fails instead of hanging
    return {status: 'error', error: 'boom'};
  });
  await assert.rejects(h.spWait('j9', 'Find people', () => {}), /boom/);
  assert.strictEqual(h.apiCalls(), 1);
});
