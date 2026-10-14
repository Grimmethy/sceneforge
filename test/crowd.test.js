'use strict';

// The crowd-set text box: one sprite per line as `pose | action | expression`. Pure functions, no DOM (web/crowd.js).

const test = require('node:test');
const assert = require('node:assert/strict');
const {parseCrowd, failureSummary, MAX_VARIANTS} = require('../web/crowd.js');

test('parseCrowd: one variant per line, fields split on |, trimmed', () => {
  assert.deepStrictEqual(parseCrowd('club_swing | swinging a heavy club | angry\nkick | kicking something on the ground'), [
    {pose: 'club_swing', action: 'swinging a heavy club', expression: 'angry'},
    {pose: 'kick', action: 'kicking something on the ground'},
  ]);
});

test('parseCrowd: blank lines and surrounding whitespace are dropped; empty fields are omitted so they inherit', () => {
  assert.deepStrictEqual(parseCrowd('\n   \n  fist_raised  \n | jeering | smug\nkick |  | angry\n'), [
    {pose: 'fist_raised'},
    {action: 'jeering', expression: 'smug'},
    {pose: 'kick', expression: 'angry'},
  ]);
});

test('parseCrowd: nothing typed means no crowd (the form falls back to the single/batch behaviour)', () => {
  assert.deepStrictEqual(parseCrowd(''), []);
  assert.deepStrictEqual(parseCrowd('  \n \n'), []);
  assert.deepStrictEqual(parseCrowd(undefined), []);
});

test('parseCrowd: capped at 8 lines (the server limit) and extra | fields are ignored', () => {
  const ten = Array.from({length: 10}, (_, i) => `stand | action ${i}`).join('\n');
  assert.equal(MAX_VARIANTS, 8);
  assert.equal(parseCrowd(ten).length, 8);
  assert.deepStrictEqual(parseCrowd('kick | a | b | ignored | also ignored'), [{pose: 'kick', action: 'a', expression: 'b'}]);
});

test('failureSummary: nothing to say when no item failed; otherwise N of M made, F failed and the first error', () => {
  assert.equal(failureSummary({total: 3, done: ['a', 'b', 'c'], failed: 0, items: []}), '');
  assert.equal(failureSummary({total: 3, done: ['a'], failed: 1, status: 'done',
    items: [{status: 'ok'}, {status: 'error', error: 'the cut-out is empty'}, {status: 'ok'}]}), '2 of 3 made, 1 failed: the cut-out is empty');
  assert.equal(failureSummary({total: 3, done: ['a'], failed: 1, status: 'error', error: 'connection refused',
    items: [{status: 'ok'}, {status: 'error', error: 'connection refused'}, {status: 'skipped'}]}), '1 of 3 made, 1 failed, 1 skipped: connection refused');
  assert.equal(failureSummary(undefined), '');
  // a job that STOPPED reports why it stopped, not the first item's (unrelated) error
  assert.equal(failureSummary({total: 4, done: ['b'], failed: 2, status: 'error', error: 'PromptForge refused the job',
    items: [{status: 'error', error: 'the cut-out is empty'}, {status: 'ok'}, {status: 'error', error: 'PromptForge refused the job'}, {status: 'skipped'}]}),
    '1 of 4 made, 2 failed, 1 skipped: PromptForge refused the job');
});
