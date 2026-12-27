import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

// Load the real spWait from web/split.js (browser code, so pull just that function out of the source).
const here = path.dirname(fileURLToPath(import.meta.url));
const src = readFileSync(path.join(here, '..', 'web', 'split.js'), 'utf8');
const start = src.indexOf('async function spWait(');
assert.ok(start >= 0, 'spWait not found in web/split.js');
const end = src.indexOf('\n}\n', start) + 3;
const body = src.slice(start, end);

// api and spNap are the only outside names spWait uses; stub them.
function load(api, spNap) {
  return new Function('api', 'spNap', body + '\nreturn spWait;')(api, spNap);
}

test('spWait polls one job in order and resolves on done', async () => {
  const calls = [];
  const replies = [{ status: 'running', elapsed: 1 }, { status: 'done', result: { boxes: [] } }];
  const api = async p => { calls.push(p); return replies.shift(); };
  const naps = [];
  const spNap = async ms => { naps.push(ms); };
  const spWait = load(api, spNap);
  const ticks = [];
  const r = await spWait('job1', 'finding figures', j => ticks.push(j.status));
  assert.deepEqual(r, { boxes: [] });
  assert.deepEqual(calls, ['/api/work/job1', '/api/work/job1']);
  assert.deepEqual(ticks, ['running']);
  assert.deepEqual(naps, [3000]);
});

test('spWait throws when the job reports error', async () => {
  const api = async () => ({ status: 'error', error: 'boom' });
  const spWait = load(api, async () => {});
  await assert.rejects(spWait('job2', 'finding figures'), /boom/);
});
