'use strict';
// Phone width: the Scenes editor stacks to one column (backdrop picker, then canvas, then layers).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

const css = fs.readFileSync(path.join(__dirname, '..', 'web', 'style.css'), 'utf8');

// The phone-width rules this file guards, as literal CSS text.
const PHONE_RULES = [
  '.editor{grid-template-columns:1fr}',
  '.editor>.panel:first-child{order:1}',
  '#stageWrap{order:2}',
  '.editor>.panel:last-child{order:3}',
];

// Body of every `@media (max-width:Npx){...}` block in `text`, found by brace depth.
function mediaBlocks(query, text) {
  const out = [];
  const head = '@media (' + query + '){';
  let i = text.indexOf(head);
  while (i !== -1) {
    let depth = 1, j = i + head.length;
    while (j < text.length && depth) {
      if (text[j] === '{') depth++;
      else if (text[j] === '}') depth--;
      j++;
    }
    out.push(text.slice(i + head.length, j - 1));
    i = text.indexOf(head, j);
  }
  return out;
}

// Throws unless `text` carries the phone-width Scenes rules in a max-width: 600px block.
function assertPhoneEditor(text) {
  const block = mediaBlocks('max-width: 600px', text).find(b => b.includes('.editor{grid-template-columns:1fr}'));
  assert.ok(block, 'no max-width: 600px block sets .editor to one column');
  assert.ok(block.includes('.editor>.panel:first-child{order:1}'), 'backdrop picker must be order 1');
  assert.ok(block.includes('#stageWrap{order:2}'), 'canvas (#stageWrap) must be order 2');
  assert.ok(block.includes('.editor>.panel:last-child{order:3}'), 'layers must be order 3');
}

test('phone width (under 600px) makes the Scenes editor one column', () => {
  const block = mediaBlocks('max-width: 600px', css).find(b => b.includes('.editor{grid-template-columns:1fr}'));
  assert.ok(block, 'no max-width: 600px block sets .editor to one column');
});

test('phone width stacks backdrop picker, then canvas, then layers', () => {
  assertPhoneEditor(css);
});

for (const rule of PHONE_RULES) {
  test(`removing ${rule} makes the phone check throw`, () => {
    assert.ok(css.includes(rule), `${rule} must exist in web/style.css`);
    // Remove every copy: the same order rules also sit in the 700px block, which comes first.
    assert.throws(() => assertPhoneEditor(css.replaceAll(rule, '')));
  });
}

test('changing the breakpoint from 600px to 48px makes the phone check throw', () => {
  const mutated = css.replace('@media (max-width: 600px){', '@media (max-width: 48px){');
  assert.notEqual(mutated, css);
  assert.throws(() => assertPhoneEditor(mutated));
});
