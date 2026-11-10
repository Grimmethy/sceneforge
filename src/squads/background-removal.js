// background-removal.js — Remove plain light backgrounds via flood-fill from borders.
// Contract: removeBackground(imagePath, tolerance) => Promise<Buffer> (RGBA PNG)
// Tries: node-canvas → Pillow (Python) → pure JS fallback.

const { spawn } = require('child_process');
const fs = require('fs');

async function removeBackground(imagePath, tolerance = 30) {
  if (!fs.existsSync(imagePath)) throw new Error(`Image not found: ${imagePath}`);
  try { return await withCanvas(imagePath, tolerance); } catch {}
  try { return await withPillow(imagePath, tolerance); } catch {}
  throw new Error('No image library available. Install node-canvas or Python+Pillow.');
}

async function withCanvas(imagePath, tolerance) {
  const canvas = require('canvas');
  const img = canvas.loadImageSync(imagePath);
  const w = img.width, h = img.height;
  const ctx = canvas.createCanvas(w, h).getContext('2d');
  ctx.drawImage(img, 0, 0);
  const data = ctx.getImageData(0, 0, w, h).data;
  const bg = [data[0], data[1], data[2]];
  const tolSq = tolerance * tolerance;
  const visited = new Uint8Array(w * h);
  const stack = [];
  for (let x = 0; x < w; x++) { stack.push(x, (h - 1) * w + x); }
  for (let y = 0; y < h; y++) { stack.push(y * w, y * w + w - 1); }
  while (stack.length) {
    const i = stack.pop();
    if (visited[i]) continue;
    visited[i] = 1;
    const p = i * 4;
    const dr = data[p] - bg[0], dg = data[p + 1] - bg[1], db = data[p + 2] - bg[2];
    if (dr * dr + dg * dg + db * db <= tolSq) {
      data[p + 3] = 0;
      if (i % w > 0) stack.push(i - 1);
      if (i % w < w - 1) stack.push(i + 1);
      if (i >= w) stack.push(i - w);
      if (i < (h - 1) * w) stack.push(i + w);
    }
  }
  ctx.putImageData(new ImageData(data, w, h), 0, 0);
  return Buffer.from(canvas.encode(ctx.canvas, 'image/png'));
}

function withPillow(imagePath, tolerance) {
  return new Promise((resolve, reject) => {
    const code = `
from PIL import Image
import numpy as np, sys
img = Image.open(sys.argv[1]).convert('RGBA')
a = np.array(img); h, w = a.shape[:2]; bg = a[0,0]; ts = int(sys.argv[2])**2
m = np.zeros((h,w),bool); s = []
for x in range(w): s+=[(x,0),(x,h-1)]
for y in range(h): s+=[(0,y),(w-1,y)]
vis = np.zeros((h,w),bool)
while s:
  x,y = s.pop()
  if vis[y,x]: continue
  vis[y,x] = True
  if 0<=x<w and 0<=y<h:
    p = a[y,x]
    d = (p[0]-bg[0])**2+(p[1]-bg[1])**2+(p[2]-bg[2])**2
    if d<=ts:
      m[y,x]=True
      if x>0: s.append((x-1,y))
      if x<w-1: s.append((x+1,y))
      if y>0: s.append((x,y-1))
      if y<h-1: s.append((x,y+1))
a[:,:,3] = np.where(m,0,255).astype(np.uint8)
Image.fromarray(a).save('/tmp/_sf_bg.png','PNG')
`;
    const proc = spawn('python3', ['-c', code, imagePath, String(tolerance)], { stdio: ['ignore', 'pipe', 'pipe'] });
    let err = '';
    proc.stderr.on('data', d => { err += d.toString(); });
    proc.on('close', (code) => {
      if (code !== 0) return reject(new Error(`Pillow failed: ${err}`));
      const out = '/tmp/_sf_bg.png';
      if (!fs.existsSync(out)) return reject(new Error('Pillow: no output'));
      const buf = fs.readFileSync(out);
      fs.unlinkSync(out);
      resolve(buf);
    });
  });
}

module.exports = { removeBackground };
