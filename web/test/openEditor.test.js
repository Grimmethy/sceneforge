'use strict';
// Regression test: openEditor(id) must not crash when it is opened before the
// sprite library has loaded. We load only the openEditor slice of web/app.js
// into a vm sandbox with stubbed globals, so the real page never runs.
const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const appSrc = fs.readFileSync(path.join(__dirname, '..', 'app.js'), 'utf8');
const start = appSrc.indexOf('async function openEditor(id)');
const end = appSrc.indexOf("\n$('edErase')", start);
assert.ok(start >= 0, 'openEditor declaration not found in web/app.js');
assert.ok(end > start, 'end of openEditor/setMode slice not found in web/app.js');
const slice = appSrc.slice(start, end);

function makeEl() {
  return { classList: { toggle() {} }, disabled: false, hidden: true, textContent: '' };
}

function makeContext() {
  const elements = {};
  const ctx = {
    console,
    S: { sprites: [], imgs: {} },
    fail: null,
    loadAssets: null,
    loadImg: null,
    ed: { id: null, mode: 'erase', down: false, orig: null },
    edC: { width: 0, height: 0 },
    edX: { clearRect() {}, drawImage() {} },
    $: id => (elements[id] ||= makeEl()),
  };
  ctx.failCalls = [];
  ctx.loadCalls = 0;
  ctx.fail = err => { ctx.failCalls.push(err); };
  ctx.loadImg = () => { ctx.loadCalls++; return Promise.resolve({ naturalWidth: 1, naturalHeight: 1 }); };
  ctx.loadAssets = async () => {};
  vm.createContext(ctx);
  vm.runInContext(slice + '\n;globalThis.openEditor = openEditor;', ctx);
  return ctx;
}

test('openEditor opened before library load completes after loadAssets populates the sprite', async () => {
  const ctx = makeContext();
  ctx.S.sprites = [];
  ctx.loadAssets = async () => { ctx.S.sprites.push({ id: 'hero', name: 'Hero' }); };

  await assert.doesNotReject(() => ctx.openEditor('hero'));

  assert.equal(ctx.failCalls.length, 0, 'fail must not be called when the sprite loads');
  assert.equal(ctx.ed.id, 'hero');
  assert.equal(ctx.$('edName').textContent, 'Hero');
  assert.ok(ctx.loadCalls >= 1, 'editor images should be loaded');
});

test('openEditor calls fail and returns without throwing when the id is still absent after reload', async () => {
  const ctx = makeContext();
  ctx.S.sprites = [];
  let reloads = 0;
  ctx.loadAssets = async () => { reloads++; }; // library still lacks the id

  await assert.doesNotReject(() => ctx.openEditor('ghost'));

  assert.equal(reloads, 1, 'library must be reloaded exactly once before giving up');
  assert.equal(ctx.failCalls.length, 1, 'fail must be called exactly once');
  assert.equal(ctx.failCalls[0].message, 'sprite not in library');
  assert.equal(ctx.ed.id, null, 'editor state must not be set');
  assert.equal(ctx.$('edName').textContent, '', 'no DOM work after the guard');
  assert.equal(ctx.loadCalls, 0, 'no image loads after the guard');
});
