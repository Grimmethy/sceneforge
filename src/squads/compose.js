// compose.js — Composite squad members into a single PNG with layout metadata.
// Pure JS implementation using png-util. No node-canvas required.
// Contract: compose(layoutMetadata, members, borderPx?) => Promise<{imagePath, layoutMetadata}>

const fs = require('fs');
const path = require('path');
const { writePng, readPng } = require('./png-util');
const { removeBackground } = require('./background-removal');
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

// Minimal integer-aware draw: blend src RGBA onto dst RGBA at (dx, dy) with given width/height
function blendRect(dst, dw, dh, src, sw, sh, dx, dy) {
  for (let sy = 0; sy < sh; sy++) {
    for (let sx = 0; sx < sw; sx++) {
      const ax = dx + sx, ay = dy + sy;
      if (ax < 0 || ax >= dw || ay < 0 || ay >= dh) continue;
      const si = (sy * sw + sx) * 4;
      const di = (ay * dw + ax) * 4;
      const sa = src[si + 3] / 255;
      if (sa === 0) continue;
      if (sa === 1) {
        dst[di] = src[si];
        dst[di + 1] = src[si + 1];
        dst[di + 2] = src[si + 2];
        dst[di + 3] = src[si + 3];
      } else {
        const da = 1 - sa;
        dst[di] = Math.round(src[si] * sa + dst[di] * da);
        dst[di + 1] = Math.round(src[si + 1] * sa + dst[di + 1] * da);
        dst[di + 2] = Math.round(src[si + 2] * sa + dst[di + 2] * da);
        dst[di + 3] = 255;
      }
    }
  }
}

async function compose(layoutMetadata, members, borderPx = 0) {
  if (!fs.existsSync(OUTPUT_DIR)) fs.mkdirSync(OUTPUT_DIR, { recursive: true });

  const { positions, scales, zOrder, preset } = layoutMetadata;
  const baseName = `squad-${Date.now()}`;
  const transparentPath = path.join(OUTPUT_DIR, `${baseName}.png`);
  const whitePath = path.join(OUTPUT_DIR, `${baseName}-white.png`);
  const metaPath = path.join(OUTPUT_DIR, `${baseName}.json`);

  // Process each member: remove background and get RGBA buffer
  const rgbas = await Promise.all(
    members.map(async (m) => {
      const pngBuf = await removeBackground(m.image, 30);
      return readPng(pngBuf).rgba;
    })
  );

  // Sort member indices by zOrder (ascending = back to front)
  const sortedIndices = members.map((_, i) => i);
  sortedIndices.sort((a, b) => zOrder[a] - zOrder[b]);

  // Compute canvas size from layout bounds
  const bounds = computeBounds(positions, scales);
  const canvasW = Math.ceil(bounds.maxX - bounds.minX) + borderPx * 2;
  const canvasH = Math.ceil(bounds.maxY - bounds.minY) + borderPx * 2;

  // Create transparent canvas (RGBA, all alpha=0)
  const mainRgba = new Uint8Array(canvasW * canvasH * 4);

  // Composite members in z-order
  sortedIndices.forEach((memberIdx) => {
    const pos = positions[memberIdx];
    const scale = scales[memberIdx] || 100;
    const imgW = scale;
    const imgH = scale * 0.75;
    const x = Math.round(pos.x - bounds.minX + borderPx);
    const y = Math.round(pos.y - bounds.minY + borderPx);
    blendRect(mainRgba, canvasW, canvasH, rgbas[memberIdx], imgW, imgH, x, y);
  });

  // Write transparent PNG
  fs.writeFileSync(transparentPath, writePng(canvasW, canvasH, mainRgba));

  // Create white-background variant
  const whiteRgba = new Uint8Array(canvasW * canvasH * 4);
  for (let i = 0; i < whiteRgba.length; i += 4) {
    whiteRgba[i] = 255;
    whiteRgba[i + 1] = 255;
    whiteRgba[i + 2] = 255;
    whiteRgba[i + 3] = 255;
  }
  blendRect(whiteRgba, canvasW, canvasH, mainRgba, canvasW, canvasH, 0, 0);
  fs.writeFileSync(whitePath, writePng(canvasW, canvasH, whiteRgba));

  // Save metadata as JSON
  const outputMetadata = {
    preset,
    positions,
    scales,
    zOrder,
    transparentPath,
    whitePath,
    borderPx,
    dimensions: { width: canvasW, height: canvasH },
  };
  fs.writeFileSync(metaPath, JSON.stringify(outputMetadata, null, 2));

  return { imagePath: transparentPath, layoutMetadata: outputMetadata };
}

module.exports = { compose };
