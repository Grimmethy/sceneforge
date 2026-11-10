// src/utils/compose.js — Composite squad members into a single PNG.
// Contract: compose(layoutMetadata, members, borderPx?) => Buffer (PNG with alpha)
// layoutMetadata: { positions, scales, zOrder } from layout engine
// members: [{image: Buffer}] array of background-removed PNGs
// borderPx: optional white border in pixels (default 0)
// Side effects: saves white variant and JSON metadata alongside output.
const fs = require('fs');
const path = require('path');
const zlib = require('zlib');
const OUTPUT_DIR = '/tmp/squads-output';

// PNG encoder: RGBA buffer -> PNG buffer
function encodePNG(w, h, rgba) {
  const sig = Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]);
  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(w, 0); ihdr.writeUInt32BE(h, 4);
  ihdr[8] = 8; ihdr[9] = 6; // bit depth 8, RGBA
  const ihdrChunk = createChunk('IHDR', ihdr);
  const raw = Buffer.alloc((w * 4 + 1) * h);
  for (let y = 0; y < h; y++) {
    raw[y * (w * 4 + 1)] = 0;
    for (let x = 0; x < w * 4; x++) raw[y * (w * 4 + 1) + 1 + x] = rgba[y * w * 4 + x];
  }
  const idatChunk = createChunk('IDAT', zlib.deflateSync(raw));
  return Buffer.concat([sig, ihdrChunk, idatChunk, createChunk('IEND', Buffer.alloc(0))]);
}

function createChunk(type, data) {
  const len = Buffer.alloc(4); len.writeUInt32BE(data.length, 0);
  const t = Buffer.from(type, 'ascii');
  const crc = Buffer.alloc(4); crc.writeUInt32BE(crc32(Buffer.concat([t, data])), 0);
  return Buffer.concat([len, t, data, crc]);
}

function crc32(b) {
  let c = 0xFFFFFFFF;
  for (let i = 0; i < b.length; i++) { c ^= b[i]; for (let j = 0; j < 8; j++) c = (c >>> 1) ^ (c & 1 ? 0xEDB88320 : 0); }
  return (c ^ 0xFFFFFFFF) >>> 0;
}

// PNG decoder: PNG buffer -> {width, height, rgba}
function decodePNG(buf) {
  if (buf[0] === 137 && buf[1] === 80 && buf[2] === 78 && buf[3] === 71) {
    let off = 8, w, h, rgba;
    while (off < buf.length) {
      const len = buf.readUInt32BE(off), type = buf.toString('ascii', off + 4, off + 8);
      const data = buf.subarray(off + 8, off + 8 + len); off += 12 + len;
      if (type === 'IHDR') { w = data.readUInt32BE(0); h = data.readUInt32BE(4); }
      else if (type === 'IDAT') {
        const raw = zlib.inflateSync(data);
        rgba = Buffer.alloc(w * h * 4);
        for (let y = 0; y < h; y++) { const r = raw.subarray(y * (w * 4 + 1) + 1, y * (w * 4 + 1) + 1 + w * 4); r.copy(rgba, y * w * 4); }
      }
    }
    return { width: w, height: h, rgba };
  }
  const size = Math.sqrt(buf.length / 4), width = Math.floor(size), height = Math.ceil(buf.length / (width * 4));
  const rgba = Buffer.alloc(width * height * 4, 0);
  buf.copy(rgba, 0, 0, Math.min(buf.length, width * height * 4));
  return { width, height, rgba };
}

function computeBounds(positions, scales) {
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  positions.forEach((p, i) => {
    const w = scales[i] || 100, hh = scales[i] ? scales[i] * 0.75 : 75;
    minX = Math.min(minX, p.x); minY = Math.min(minY, p.y);
    maxX = Math.max(maxX, p.x + w); maxY = Math.max(maxY, p.y + hh);
  });
  return { minX, minY, maxX, maxY };
}

function compose(layoutMetadata, members, borderPx = 0) {
  if (!fs.existsSync(OUTPUT_DIR)) fs.mkdirSync(OUTPUT_DIR, { recursive: true });
  const { positions, scales, zOrder } = layoutMetadata;
  const baseName = `squad-${Date.now()}`;
  const transparentPath = path.join(OUTPUT_DIR, `${baseName}.png`);
  const whitePath = path.join(OUTPUT_DIR, `${baseName}-white.png`);
  const metaPath = path.join(OUTPUT_DIR, `${baseName}.json`);
  const decoded = members.map(m => decodePNG(m.image));
  const sortedIndices = members.map((_, i) => i).sort((a, b) => zOrder[a] - zOrder[b]);
  const bounds = computeBounds(positions, scales);
  const canvasW = Math.ceil(bounds.maxX - bounds.minX) + borderPx * 2;
  const canvasH = Math.ceil(bounds.maxY - bounds.minY) + borderPx * 2;
  const canvas = Buffer.alloc(canvasW * canvasH * 4, 0);
  sortedIndices.forEach((memberIdx) => {
    const pos = positions[memberIdx], scale = scales[memberIdx] || 100;
    const imgW = scale, imgH = Math.floor(scale * 0.75);
    const x = Math.floor(pos.x - bounds.minX + borderPx), y = Math.floor(pos.y - bounds.minY + borderPx);
    const src = decoded[memberIdx], srcW = src.width, srcH = src.height;
    for (let sy = 0; sy < imgH && y + sy < canvasH; sy++) {
      const srcY = Math.floor((sy / imgH) * srcH);
      for (let sx = 0; sx < imgW && x + sx < canvasW; sx++) {
        const srcX = Math.floor((sx / imgW) * srcW), srcIdx = (srcY * srcW + srcX) * 4;
        const dstIdx = ((y + sy) * canvasW + (x + sx)) * 4;
        const srcAlpha = src.rgba[srcIdx + 3];
        if (srcAlpha > 0) {
          const alpha = srcAlpha / 255;
          canvas[dstIdx] = Math.floor(canvas[dstIdx] * (1 - alpha) + src.rgba[srcIdx] * alpha);
          canvas[dstIdx + 1] = Math.floor(canvas[dstIdx + 1] * (1 - alpha) + src.rgba[srcIdx + 1] * alpha);
          canvas[dstIdx + 2] = Math.floor(canvas[dstIdx + 2] * (1 - alpha) + src.rgba[srcIdx + 2] * alpha);
          canvas[dstIdx + 3] = Math.floor(255 * (1 - (1 - alpha) * (1 - canvas[dstIdx + 3] / 255)));
        }
      }
    }
  });
  const transparentPng = encodePNG(canvasW, canvasH, canvas);
  fs.writeFileSync(transparentPath, transparentPng);
  const whiteCanvas = Buffer.alloc(canvasW * canvasH * 4);
  for (let i = 0; i < whiteCanvas.length; i += 4) { whiteCanvas[i] = whiteCanvas[i+1] = whiteCanvas[i+2] = whiteCanvas[i+3] = 255; }
  for (let i = 0; i < canvas.length; i += 4) {
    const alpha = canvas[i + 3] / 255;
    if (alpha > 0) {
      whiteCanvas[i] = Math.floor(whiteCanvas[i] * (1 - alpha) + canvas[i] * alpha);
      whiteCanvas[i + 1] = Math.floor(whiteCanvas[i + 1] * (1 - alpha) + canvas[i + 1] * alpha);
      whiteCanvas[i + 2] = Math.floor(whiteCanvas[i + 2] * (1 - alpha) + canvas[i + 2] * alpha);
      whiteCanvas[i + 3] = 255;
    }
  }
  fs.writeFileSync(whitePath, encodePNG(canvasW, canvasH, whiteCanvas));
  const outputMetadata = { positions, scales, zOrder, transparentPath, whitePath, borderPx, dimensions: { width: canvasW, height: canvasH } };
  fs.writeFileSync(metaPath, JSON.stringify(outputMetadata, null, 2));
  return transparentPng;
}

module.exports = { compose };
