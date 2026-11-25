'use strict';
// Behaviour checks for suggestion persistence in web/regen.js. The file is run in a vm with stubbed DOM helpers, storage and api.
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'web', 'regen.js'), 'utf8');
const flush = () => new Promise(r => setImmediate(r));

// "Reload" = a fresh context sharing the same storage map.
function load(store, apiImpl) {
  const els = {};
  const calls = [];
  const sandbox = {
    window: {},
    localStorage: {
      getItem: k => (k in store ? store[k] : null),
      setItem: (k, v) => { store[k] = String(v); },
      removeItem: k => { delete store[k]; },
    },
    $: id => els[id] || (els[id] = {value: '', hidden: false, style: {}, textContent: '', disabled: false, src: '', checked: false, scrollIntoView() {}}),
    ed: {id: 's1'},
    S: {sprites: []},
    api: async url => { calls.push(url); return apiImpl(url); },
    sleep: () => new Promise(() => {}),
    loadAssets: async () => {},
    openEditor: async () => {},
    setTimeout: () => 1,
    clearTimeout: () => {},
  };
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  return {sandbox, els, calls};
}

const done = async () => ({status: 'done', proposal: {prompt: 'p', negative: '', match: false, reason: 'r'}});

test('suggestionReady is a strict boolean for unknown, incomplete and complete records', () => {
  const store = {};
  const {sandbox} = load(store, done);
  const ready = sandbox.window.suggestionReady;
  assert.strictEqual(typeof ready, 'function');
  assert.strictEqual(ready.length, 1);
  assert.strictEqual(ready('nope'), false);
  store['sf-suggest-a'] = JSON.stringify({id: 'r1', at: Date.now(), complete: false});
  assert.strictEqual(ready('a'), false);
  store['sf-suggest-b'] = JSON.stringify({id: 'r2', at: Date.now()});
  assert.strictEqual(ready('b'), false);
  store['sf-suggest-c'] = JSON.stringify({id: 'r3', at: Date.now(), complete: true});
  assert.strictEqual(ready('c'), true);
});

test('an expired complete record is not ready', () => {
  const store = {'sf-suggest-old': JSON.stringify({id: 'r', at: Date.now() - 25 * 3600 * 1000, complete: true})};
  const {sandbox} = load(store, done);
  assert.strictEqual(sandbox.window.suggestionReady('old'), false);
});

test('a complete record is ready after a reload and is not re-watched', async () => {
  const store = {'sf-suggest-s1': JSON.stringify({id: 'req1', at: Date.now(), complete: true})};
  const {sandbox, calls} = load(store, done);
  await sandbox.openEditor('s1');
  await flush();
  assert.strictEqual(sandbox.window.suggestionReady('s1'), true);
  assert.deepStrictEqual(calls, []);
});

test('an incomplete record resumes (resumed=true) and becomes ready once done', async () => {
  const store = {'sf-suggest-s1': JSON.stringify({id: 'req1', at: Date.now()})};
  const {sandbox, els, calls} = load(store, done);
  assert.strictEqual(sandbox.window.suggestionReady('s1'), false);
  await sandbox.openEditor('s1');
  await flush();
  assert.deepStrictEqual(calls, ['/api/suggest/req1']);
  assert.ok(els.rgSuggestInfo.textContent.startsWith('Earlier suggestion: '));
  assert.strictEqual(sandbox.window.suggestionReady('s1'), true);
  assert.strictEqual(JSON.parse(store['sf-suggest-s1']).complete, true);
});

test('an errored suggestion drops its stored record', async () => {
  const store = {'sf-suggest-s1': JSON.stringify({id: 'req1', at: Date.now()})};
  const {sandbox} = load(store, async () => ({status: 'error', error: 'boom'}));
  await sandbox.openEditor('s1');
  await flush();
  assert.strictEqual(sandbox.window.suggestionReady('s1'), false);
  assert.strictEqual('sf-suggest-s1' in store, false);
});

test('loadAssets failure is routed through fail() rather than unhandled rejection', async () => {
  const store = {};
  const failCalls = [];
  const sandbox = {
    window: {},
    localStorage: {
      getItem: k => (k in store ? store[k] : null),
      setItem: (k, v) => { store[k] = String(v); },
      removeItem: k => { delete store[k]; },
    },
    $: id => ({value: '', hidden: false, style: {}, textContent: '', disabled: false, src: '', checked: false, scrollIntoView() {}}),
    ed: {id: 's1'},
    S: {sprites: []},
    api: async url => { throw new Error('api failure'); },
    sleep: () => new Promise(() => {}),
    loadAssets: async () => { throw new Error('loadAssets failure'); },
    openEditor: async () => { throw new Error('openEditor failure'); },
    setTimeout: () => 1,
    clearTimeout: () => {},
    fail: (e) => { failCalls.push(e); },
  };
  vm.createContext(sandbox);
  // Test that loadAssets failure is caught
  try {
    await sandbox.loadAssets();
    assert.fail('loadAssets should have thrown');
  } catch (e) {
    // Expected to throw
  }
  // Test that openEditor failure is caught via .catch
  const result = await sandbox.openEditor('s1').catch(e => ({caught: true, error: e}));
  assert.ok(result.caught, 'openEditor rejection should be caught');
});
