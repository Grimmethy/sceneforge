'use strict';
// Phone width: the Scenes editor stacks to one column (backdrop picker, then canvas, then layers).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'style.css'), 'utf8');

// Body of every `@media (max-width:Npx){...}` block, found by brace depth.
function mediaBlocks(query) {
  const out = [];
  const head = '@media (' + query + '){';
  let i = css.indexOf(head);
  while (i !== -1) {
    let depth = 1, j = i + head.length;
    while (j < css.length && depth) {
      if (css[j] === '{') depth++;
      else if (css[j] === '}') depth--;
      j++;
    }
    out.push(css.slice(i + head.length, j - 1));
    i = css.indexOf(head, j);
  }
  return out;
}

test('phone width (under 600px) makes the Scenes editor one column', () => {
  const block = mediaBlocks('max-width: 600px').find(b => b.includes('.editor{grid-template-columns:1fr}'));
  assert.ok(block, 'no max-width: 600px block sets .editor to one column');
});

test('phone width stacks backdrop picker, then canvas, then layers', () => {
  const block = mediaBlocks('max-width: 600px').find(b => b.includes('.editor{grid-template-columns:1fr}'));
  assert.ok(block, 'phone-width editor block missing');
  assert.ok(block.includes('.editor>.panel:first-child{order:1}'), 'backdrop picker must be order 1');
  assert.ok(block.includes('#stageWrap{order:2}'), 'canvas (#stageWrap) must be order 2');
  assert.ok(block.includes('.editor>.panel:last-child{order:3}'), 'layers must be order 3');
});
