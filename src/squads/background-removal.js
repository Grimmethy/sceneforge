// background-removal.js — Remove plain light backgrounds via flood-fill from borders.
// Pure JS implementation. No node-canvas or numpy required.
// Contract: removeBackground(imagePath, tolerance) => Promise<Buffer> (RGBA PNG)

const fs = require('fs');
const { readPng, writePng } = require('./png-util');

async function removeBackground(imagePath, tolerance = 30) {
  if (!fs.existsSync(imagePath)) throw new Error(`Image not found: ${imagePath}`);
  const buf = fs.readFileSync(imagePath);
  const { width, height, rgba } = readPng(buf);
  return floodFillRemoveBg(rgba, width, height, tolerance);
}

function floodFillRemoveBg(rgba, w, h, tolerance) {
  const tolSq = tolerance * tolerance;
  // Sample background from top-left pixel
  const bgR = rgba[0], bgG = rgba[1], bgB = rgba[2];
  const tolSqF = tolSq;

  const removed = new Uint8Array(w * h); // 1 = remove (alpha=0)
  const stack = [];

  // Seed from all four borders
  for (let x = 0; x < w; x++) { stack.push(x, 0); stack.push(x, h - 1); }
  for (let y = 0; y < h; y++) { stack.push(0, y); stack.push(w - 1, y); }

  while (stack.length > 0) {
    const y = stack.pop();
    const x = stack.pop();
    const idx = y * w + x;
    if (removed[idx]) continue;
    const p = idx * 4;
    const dr = rgba[p] - bgR, dg = rgba[p + 1] - bgG, db = rgba[p + 2] - bgB;
    if (dr * dr + dg * dg + db * db <= tolSqF) {
      removed[idx] = 1;
      if (x > 0) { stack.push(x - 1, y); }
      if (x < w - 1) { stack.push(x + 1, y); }
      if (y > 0) { stack.push(x, y - 1); }
      if (y < h - 1) { stack.push(x, y + 1); }
    }
  }

  // Apply: set alpha to 0 where removed
  for (let i = 0; i < w * h; i++) {
    if (removed[i]) rgba[i * 4 + 3] = 0;
  }
  return writePng(w, h, rgba);
}

module.exports = { removeBackground };
