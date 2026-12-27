'use strict';
// Tests for the regenerate loop in web/regen.js (rgGo.onclick). The module runs in a vm context with stubbed globals;
// api and sleep are stubbed, so no network call is made and no real timer waits.
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const SRC = fs.readFileSync(path.join(__dirname, '..', 'web', 'regen.js'), 'utf8');
const tick = () => new Promise(r => setImmediate(r));

function makeEnv({ startReply, startError, jobs }) {
  const els = new Map();
  const $ = id => {
    if (!els.has(id)) {
      els.set(id, { value: '', textContent: '', hidden: false, disabled: false, checked: false, style: {}, src: '', onclick: null, oninput: null, scrollIntoView() {} });
    }
    return els.get(id);
  };
  const env = { calls: [], jobCalls: [], sleeps: 0, inFlight: 0, maxInFlight: 0, $, els };
  const queue = jobs.slice();
  const ctx = {
    console, Date, JSON, Math, Promise, Error,
    setTimeout: () => 0,
    clearTimeout: () => {},
    localStorage: { getItem: () => null, setItem() {}, removeItem() {} },
    S: { sprites: [{ id: 's1', name: 'Hero', prompt: 'p' }] },
    ed: { id: 's1' },
    $,
    loadAssets: async () => {},
    openEditor: async () => {},
    sleep: async () => { env.sleeps++; },
    api: async (p) => {
      env.calls.push(p);
      if (p.includes('/regenerate')) {
        if (startError) throw startError;
        return startReply;
      }
      if (p.startsWith('/api/jobs/')) {
        env.jobCalls.push(p);
        env.inFlight++;
        env.maxInFlight = Math.max(env.maxInFlight, env.inFlight);
        await tick();
        env.inFlight--;
        return queue.length > 1 ? queue.shift() : queue[0];
      }
      throw new Error('unexpected api call: ' + p);
    },
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(SRC, ctx);
  env.ctx = ctx;
  return env;
}

test('status polls run one at a time: running, running, done gives three status requests', async () => {
  const env = makeEnv({
    startReply: { job_id: 'J1' },
    jobs: [
      { status: 'running', stage: 'a' },
      { status: 'running', stage: 'b' },
      { status: 'done', id: 'J1', w: 8, h: 8 },
    ],
  });
  await env.$('rgGo').onclick();
  assert.equal(env.jobCalls.length, 3);
  assert.ok(env.jobCalls.every(p => p === '/api/jobs/J1'));
  assert.equal(env.maxInFlight, 1, 'at most one status request in flight');
  assert.equal(env.sleeps, 2, 'one wait between each pair of status checks');
  assert.equal(env.$('rgStatus').textContent, '8×8');
  assert.equal(env.$('rgGo').disabled, false);
});

test('job error stops polling, shows the ComfyUI hint, and leaves rgGo enabled', async () => {
  const env = makeEnv({
    startReply: { job_id: 'J2' },
    jobs: [{ status: 'error', error: 'boom' }],
  });
  await env.$('rgGo').onclick();
  assert.equal(env.jobCalls.length, 1, 'no further status requests after error');
  assert.match(env.$('rgStatus').textContent, /PromptForge and ComfyUI must be running/);
  assert.equal(env.$('rgGo').disabled, false);
});

test('a start response with no job_id never requests an undefined URL and shows an error', async () => {
  const env = makeEnv({ startReply: {}, jobs: [{ status: 'done', id: 'x', w: 1, h: 1 }] });
  await env.$('rgGo').onclick();
  assert.equal(env.jobCalls.length, 0);
  assert.ok(!env.calls.some(p => p.includes('undefined')), 'no URL containing undefined');
  assert.match(env.$('rgStatus').textContent, /regenerate did not return a job id/);
  assert.equal(env.$('rgGo').disabled, false);
});

test('a rejected start call shows the error and leaves rgGo enabled', async () => {
  const env = makeEnv({ startError: new Error('network down'), jobs: [] });
  await env.$('rgGo').onclick();
  assert.equal(env.jobCalls.length, 0);
  assert.equal(env.$('rgStatus').textContent, 'failed: network down');
  assert.equal(env.$('rgGo').disabled, false);
});
