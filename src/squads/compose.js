// compose.js — Composite squad members into a single PNG with layout metadata.
// Contract: compose(layoutMetadata, members, borderPx?) => Promise<{imagePath, layoutMetadata}>
// layoutMetadata: { preset, positions, scales, zOrder } from layoutEngine
// members: [{image, count}] array (same order as original, not sorted)
// borderPx: optional white border in pixels (default 0)

const fs = require('fs');
const path = require('path');
const canvas = require('canvas');
const { removeBackground } = require('./removeBackground');
const { layoutEngine } = require('./layoutEngine');

const OUTPUT_DIR = '/tmp/squads-output';

function computeBounds(positions, scales) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  positions.forEach((p, i) => {
    const w = scales[i] || 100;
    const h = scales[i] ? (scales[i] * 0.75) : 75;
    minX = Math.min(minX, p.x);
    minY = Math.min(minY, p.y);
    maxX = Math.max(maxX, p.x + w);
    maxY = Math.max(maxY, p.y + h);
  });
  return { minX, minY, maxX, maxY };
}

async function compose(layoutMetadata, members, borderPx = 0) {
  if (!fs.existsSync(OUTPUT_DIR)) fs.mkdirSync(OUTPUT_DIR, { recursive: true });

  const { positions, scales, zOrder, preset } = layoutMetadata;
  const baseName = `squad-${Date.now()}`;
  const transparentPath = path.join(OUTPUT_DIR, `${baseName}.png`);
  const whitePath = path.join(OUTPUT_DIR, `${baseName}-white.png`);
  const metaPath = path.join(OUTPUT_DIR, `${baseName}.json`);

  // Process each member: remove background and get RGBA buffer
  const buffers = await Promise.all(
    members.map(async (m) => removeBackground(m.image, 30))
  );

  // Sort member indices by zOrder (ascending = back to front)
  const sortedIndices = members.map((_, i) => i);
  sortedIndices.sort((a, b) => zOrder[a] - zOrder[b]);

  // Compute canvas size from layout bounds
  const bounds = computeBounds(positions, scales);
  const canvasW = Math.ceil(bounds.maxX - bounds.minX) + borderPx * 2;
  const canvasH = Math.ceil(bounds.maxY - bounds.minY) + borderPx * 2;

  // Create transparent canvas and composite members in z-order
  const mainCanvas = canvas.createCanvas(canvasW, canvasH);
  const mainCtx = mainCanvas.getContext('2d');

  sortedIndices.forEach((memberIdx) => {
    const pos = positions[memberIdx];
    const scale = scales[memberIdx] || 100;
    const imgW = scale;
    const imgH = scale * 0.75;
    const x = pos.x - bounds.minX + borderPx;
    const y = pos.y - bounds.minY + borderPx;
    // Load PNG buffer back into an image for drawing
    const img = canvas.loadImageSync(buffers[memberIdx]);
    mainCtx.drawImage(img, x, y, imgW, imgH);
  });

  // Write transparent PNG using toBuffer (standard API)
  fs.writeFileSync(transparentPath, mainCanvas.toBuffer('image/png'));

  // Create white-background variant
  const whiteCanvas = canvas.createCanvas(canvasW, canvasH);
  const whiteCtx = whiteCanvas.getContext('2d');
  whiteCtx.fillStyle = '#ffffff';
  whiteCtx.fillRect(0, 0, canvasW, canvasH);
  whiteCtx.drawImage(mainCanvas, 0, 0);
  fs.writeFileSync(whitePath, whiteCanvas.toBuffer('image/png'));

  // Save metadata as JSON
  const outputMetadata = {
    preset,
    positions,
    scales,
    zOrder,
    transparentPath,
    whitePath,
    borderPx,
    dimensions: { width: canvasW, height: canvasH }
  };
  fs.writeFileSync(metaPath, JSON.stringify(outputMetadata, null, 2));

  return { imagePath: transparentPath, layoutMetadata: outputMetadata };
}

module.exports = { compose };
