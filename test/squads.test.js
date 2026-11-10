'use strict';
const test = require('node:test');
const assert = require('node:assert');
const fs = require('fs');
const path = require('path');
const { removeBackground } = require('../src/squads/background-removal');
const { layoutEngine } = require('../src/squads/layoutEngine');
const { compose } = require('../src/squads/compose');
const { writePng, readPng } = require('../src/squads/png-util');

// Create a synthetic 32x32 PNG: white background with a red 16x16 square in the center.
// The flood-fill from borders will remove the white background, leaving the red square.
function makeSyntheticImage() {
  const w = 32, h = 32;
  const rgba = new Uint8Array(w * h * 4);
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4;
      if (x >= 8 && x < 24 && y >= 8 && y < 24) {
        rgba[i] = 255; rgba[i + 1] = 0; rgba[i + 2] = 0; rgba[i + 3] = 255; // red
      } else {
        rgba[i] = 255; rgba[i + 1] = 255; rgba[i + 2] = 255; rgba[i + 3] = 255; // white
      }
    }
  }
  const tmpPath = path.join('/tmp', `synth-${Date.now()}-${Math.random()}.png`);
  fs.writeFileSync(tmpPath, writePng(w, h, rgba));
  return tmpPath;
}

test('layoutEngine: row preset returns positions, scales, zOrder', () => {
  const members = [{ image: 'a.png', count: 2 }, { image: 'b.png', count: 1 }];
  const result = layoutEngine('row', members, { spacing: 10 });
  assert.ok(Array.isArray(result.positions));
  assert.ok(Array.isArray(result.scales));
  assert.ok(Array.isArray(result.zOrder));
  assert.strictEqual(result.positions.length, 2);
  assert.strictEqual(result.scales.length, 2);
  assert.strictEqual(result.zOrder.length, 2);
  assert.strictEqual(result.positions[0].y, 0);
  assert.strictEqual(result.positions[1].y, 0);
});

test('layoutEngine: stagger preset returns positions with sin offset', () => {
  const members = [{ image: 'a.png', count: 3 }, { image: 'b.png', count: 2 }, { image: 'c.png', count: 1 }];
  const result = layoutEngine('stagger', members);
  assert.strictEqual(result.positions.length, 3);
  assert.notStrictEqual(result.positions[1].y, 0); // staggered y offset
  assert.strictEqual(result.zOrder[2], 0); // last member (smallest count) is in front
});

test('layoutEngine: triangle preset returns positions in triangular arrangement', () => {
  const members = [{ image: 'a.png', count: 4 }, { image: 'b.png', count: 3 }, { image: 'c.png', count: 2 }, { image: 'd.png', count: 1 }];
  const result = layoutEngine('triangle', members);
  assert.strictEqual(result.positions.length, 4);
  assert.notStrictEqual(result.positions[1].y, result.positions[0].y); // different rows
  assert.strictEqual(result.zOrder[3], 0); // smallest count in front
});

test('layoutEngine: unknown preset throws', () => {
  assert.throws(() => layoutEngine('hexagon', []), /Unknown layout preset/);
});

test('removeBackground: returns RGBA buffer with alpha channel', async () => {
  const imgPath = makeSyntheticImage();
  const buf = await removeBackground(imgPath, 30);
  assert.ok(Buffer.isBuffer(buf));
  const { width, height, rgba } = readPng(buf);
  assert.strictEqual(width, 32);
  assert.strictEqual(height, 32);
  // Check that some pixels have alpha=0 (removed background)
  let hasTransparent = false;
  for (let i = 0; i < rgba.length; i += 4) {
    if (rgba[i + 3] === 0) { hasTransparent = true; break; }
  }
  assert.ok(hasTransparent, 'Expected some pixels to have alpha=0 (removed background)');
  // Check that the red square center has alpha=255 (kept)
  const centerIdx = (16 * 32 + 16) * 4;
  assert.strictEqual(rgba[centerIdx + 3], 255, 'Center pixel should have alpha=255');
  fs.unlinkSync(imgPath);
});

test('compose: generates PNG with transparent background and border', async () => {
  const imgPath = makeSyntheticImage();
  const members = [{ image: imgPath, count: 2 }];
  const layoutMeta = layoutEngine('row', members, { spacing: 10 });
  const result = await compose(layoutMeta, members, 20);
  assert.ok(result.imagePath);
  assert.ok(fs.existsSync(result.imagePath));
  assert.ok(fs.existsSync(result.layoutMetadata.transparentPath));
  assert.ok(fs.existsSync(result.layoutMetadata.whitePath));
  assert.ok(fs.existsSync(result.layoutMetadata.transparentPath.replace(/\.png$/, '.json')));
  // Check border thickness in metadata
  assert.strictEqual(result.layoutMetadata.borderPx, 20);
  fs.unlinkSync(imgPath);
});

test('compose: deterministic output across runs', async () => {
  const imgPath = makeSyntheticImage();
  const members = [{ image: imgPath, count: 2 }];
  const layoutMeta = layoutEngine('row', members, { spacing: 10 });
  const result1 = await compose(layoutMeta, members, 10);
  const result2 = await compose(layoutMeta, members, 10);
  // Both should produce the same image content (ignoring timestamp in filename)
  const buf1 = fs.readFileSync(result1.imagePath);
  const buf2 = fs.readFileSync(result2.imagePath);
  assert.strictEqual(buf1.length, buf2.length, 'Output buffers should have same length');
  assert.deepStrictEqual([...buf1], [...buf2], 'Output buffers should be byte-identical');
  fs.unlinkSync(imgPath);
});

test('compose: layoutMetadata contains expected structure', async () => {
  const imgPath = makeSyntheticImage();
  const members = [{ image: imgPath, count: 2 }];
  const layoutMeta = layoutEngine('row', members, { spacing: 10 });
  const result = await compose(layoutMeta, members, 0);
  const meta = result.layoutMetadata;
  assert.ok(Array.isArray(meta.positions));
  assert.ok(Array.isArray(meta.scales));
  assert.ok(Array.isArray(meta.zOrder));
  assert.ok(meta.dimensions && typeof meta.dimensions.width === 'number');
  assert.ok(meta.dimensions && typeof meta.dimensions.height === 'number');
  fs.unlinkSync(imgPath);
});
