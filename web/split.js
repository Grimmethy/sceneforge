'use strict';
// "Split an image into characters": draw a box per character on an uploaded image, the server cuts each out
// (POST /api/sprites/split) and the new sprites appear in the library. Needs app.js's $, api, say-style helpers.
const SP = {file: null, img: null, boxes: [], sel: -1, drag: null, scale: 1};
const spCv = () => $('splitCanvas');

function splitDraw() {
  const cv = spCv(), x = cv.getContext('2d');
  if (!SP.img) return;
  x.drawImage(SP.img, 0, 0, cv.width, cv.height);
  SP.boxes.concat(SP.drag ? [SP.drag] : []).forEach((b, i) => {
    const on = i === SP.sel;
    x.lineWidth = on ? 3 : 2; x.strokeStyle = on ? '#ffd23f' : '#3fd2ff';
    x.strokeRect(b[0] * SP.scale, b[1] * SP.scale, b[2] * SP.scale, b[3] * SP.scale);
    x.fillStyle = x.strokeStyle; x.font = '14px sans-serif'; x.fillText(String(i + 1), b[0] * SP.scale + 4, b[1] * SP.scale + 16);
  });
  const has = SP.boxes.length > 0;
  $('splitGo').disabled = !has; $('splitClear').disabled = !has; $('splitDel').disabled = SP.sel < 0;
}

function splitLoad(file) {
  const img = new Image();
  img.onload = () => {
    SP.img = img; SP.file = file; SP.boxes = []; SP.sel = -1; SP.drag = null;
    SP.scale = Math.min(1, 1100 / img.naturalWidth);
    const cv = spCv(); cv.width = Math.round(img.naturalWidth * SP.scale); cv.height = Math.round(img.naturalHeight * SP.scale); cv.style.display = 'block';
    $('splitAuto').disabled = false; splitDraw();
  };
  img.src = URL.createObjectURL(file);
}

const splitPos = e => { const r = spCv().getBoundingClientRect(); return [(e.clientX - r.left) * spCv().width / r.width / SP.scale, (e.clientY - r.top) * spCv().height / r.height / SP.scale]; };
const splitHit = p => SP.boxes.findIndex(b => p[0] >= b[0] && p[0] <= b[0] + b[2] && p[1] >= b[1] && p[1] <= b[1] + b[3]);

spCv().onmousedown = e => { const p = splitPos(e); SP.drag = [p[0], p[1], 0, 0]; SP.start = p; };
spCv().onmousemove = e => {
  if (!SP.drag) return;
  const p = splitPos(e), s = SP.start;
  SP.drag = [Math.min(s[0], p[0]), Math.min(s[1], p[1]), Math.abs(p[0] - s[0]), Math.abs(p[1] - s[1])]; splitDraw();
};
window.addEventListener('mouseup', e => {
  if (!SP.drag) return;
  const d = SP.drag.map(Math.round); SP.drag = null;
  if (d[2] > 12 && d[3] > 12) { SP.boxes.push(d); SP.sel = SP.boxes.length - 1; }
  else SP.sel = splitHit(SP.start);          // a click, not a drag: select the box under it
  splitDraw();
});

$('splitFile').onchange = e => { if (e.target.files[0]) splitLoad(e.target.files[0]); };
$('splitDel').onclick = () => { if (SP.sel >= 0) { SP.boxes.splice(SP.sel, 1); SP.sel = -1; splitDraw(); } };
$('splitClear').onclick = () => { SP.boxes = []; SP.sel = -1; splitDraw(); };
$('splitAuto').onclick = async () => {
  $('splitStatus').textContent = 'finding figures…';
  try { SP.boxes = (await api('/api/sprites/detect', SP.file)).boxes; SP.sel = -1; $('splitStatus').textContent = SP.boxes.length + ' found, adjust if needed'; splitDraw(); }
  catch (e) { $('splitStatus').textContent = ''; alert(e.message); }
};
$('splitGo').onclick = async () => {
  $('splitStatus').textContent = 'cutting ' + SP.boxes.length + ' characters…'; $('splitGo').disabled = true;
  const name = encodeURIComponent(SP.file.name.replace(/\.[^.]+$/, ''));
  try {
    const r = await api(`/api/sprites/split?name=${name}&photocraft=${$('splitPc').checked ? 1 : 0}&boxes=${encodeURIComponent(JSON.stringify(SP.boxes))}`, SP.file);
    $('splitStatus').textContent = r.sprites.length + ' sprites saved' + (r.photocraft ? ' (overlaps trimmed)' : '');
    if (typeof loadAssets === 'function') await loadAssets();
  } catch (e) { $('splitStatus').textContent = ''; alert(e.message); }
  splitDraw();
};
