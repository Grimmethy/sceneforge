'use strict';
// Tests for web/regen.js suggest polling. The module is loaded into a vm context with stubbed globals;
// the suggest loop is reached through the public entry points (rgSuggest.onclick and the wrapped openEditor).
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const fs = require('node:fs');
const path = require('node:path');

const SRC = fs.readFileSync(path.join(__dirname, '..', 'web', 'regen.js'), 'utf8');
const tick = () => new Promise(r => setImmediate(r));
// Waits (bounded) until cond() holds, so the stubbed async chain has reached the expected point.
const settle = async (cond) => { for (let i = 0; i < 50 && !cond(); i++) await tick(); };

function makeEnv({ statuses, autoSleep = false, suggestId = 'r1' }) {
  const els = new Map();
  const $ = id => {
    if (!els.has(id)) {
      els.set(id, { value: '', textContent: '', hidden: false, disabled: false, checked: false, style: {}, src: '', onclick: null, oninput: null, scrollIntoView() {} });
    }
    return els.get(id);
  };
  const store = new Map();
  const env = { statusCalls: 0, inFlight: 0, maxInFlight: 0, calls: [], releases: [], store, $, els };
  const queue = statuses.slice();
  const ctx = {
    console, Date, JSON, Math, Promise, Error,
    setTimeout: () => 0,          // hint timer: never fires in these tests
    clearTimeout: () => {},
    localStorage: {
      getItem: k => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => { store.set(k, String(v)); },
      removeItem: k => { store.delete(k); },
    },
    S: { sprites: [{ id: 's1', name: 'Hero', prompt: 'p' }] },
    ed: { id: 's1' },
    $,
    loadAssets: async () => {},
    openEditor: async () => {},
    api: async (p) => {
      env.calls.push(p);
      if (p.endsWith('/suggest')) return { id: suggestId };
      env.statusCalls++;
      env.inFlight++;
      env.maxInFlight = Math.max(env.maxInFlight, env.inFlight);
      await tick();
      env.inFlight--;
      return queue.length > 1 ? queue.shift() : queue[0];
    },
    sleep: autoSleep ? async () => {} : () => new Promise(r => env.releases.push(r)),
  };
  ctx.window = ctx;
  vm.createContext(ctx);
  vm.runInContext(SRC, ctx);
  env.ctx = ctx;
  return env;
}

test('superseded: no further status calls after watching changes', async () => {
  const env = makeEnv({ statuses: [{ status: 'queued' }] });
  const p = env.$('rgSuggest').onclick();
  await settle(() => env.releases.length === 1);
  assert.equal(env.statusCalls, 1);
  assert.equal(env.releases.length, 1);
  await env.ctx.openEditor('s2');     // wrapper bumps the watch token
  env.releases[0]();                  // let the pending sleep finish
  await p;
  assert.equal(env.statusCalls, 1, 'no status call after the token changed');
  assert.doesNotMatch(env.$('rgSuggestInfo').textContent, /suggest failed/);
});

test('error status makes the loop fail and re-enables the button', async () => {
  const env = makeEnv({ statuses: [{ status: 'error', error: 'boom' }], autoSleep: true });
  await env.$('rgSuggest').onclick();
  assert.equal(env.statusCalls, 1);
  assert.match(env.$('rgSuggestInfo').textContent, /suggest failed: boom/);
  assert.equal(env.$('rgSuggest').disabled, false);
  assert.equal(env.store.has('sf-suggest-s1'), false, 'failed suggestion is removed from the stash');
});

test('done status fills the prompt, stores completion and returns', async () => {
  const env = makeEnv({
    statuses: [
      { status: 'writing', description: 'a red hat' },
      { status: 'done', description: 'a red hat', proposal: { prompt: 'P', negative: 'N', match: false, reason: 'why', confidence: 0 } },
    ],
    autoSleep: true,
  });
  await env.$('rgSuggest').onclick();
  assert.equal(env.statusCalls, 2);
  assert.equal(env.$('rgPrompt').value, 'P');
  assert.equal(env.$('rgNeg').value, 'N');
  assert.match(env.$('rgSuggestInfo').textContent, /No existing character matches\./);
  assert.equal(env.ctx.suggestionReady('s1'), true);
  assert.equal(env.$('rgSuggest').disabled, false);
});

test('status requests never overlap', async () => {
  const env = makeEnv({
    statuses: [
      { status: 'queued' },
      { status: 'writing' },
      { status: 'done', proposal: { prompt: 'P', negative: '', match: false, reason: '' } },
    ],
    autoSleep: true,
  });
  await env.$('rgSuggest').onclick();
  assert.equal(env.statusCalls, 3);
  assert.equal(env.maxInFlight, 1, 'at most one status request in flight');
});
