'use strict';
// "Split an image into characters": draw a box per character on an uploaded image, the server cuts each out
// (POST /api/sprites/split) and the new sprites appear in the library. Needs app.js's $, api, say-style helpers.
const SP = {file: null, img: null, boxes: [], sel: -1, drag: null, scale: 1, partOf: null, zoomOpen: false};   // box = [x, y, w, h, character #]
const SP_COLORS = ['#3fd2ff', '#ff7a3f', '#7dff6b', '#ff4fd8', '#ffe14a', '#9b7bff', '#4ff0c0', '#ff6b6b', '#c0c0c0', '#8fb0ff', '#ffb36b', '#b6ff6b'];
const spColor = g => SP_COLORS[(g - 1) % SP_COLORS.length];
const spNextGroup = () => SP.boxes.reduce((m, b) => Math.max(m, b[4]), 0) + 1;
const spIsPart = i => SP.boxes.findIndex(b => b[4] === SP.boxes[i][4]) !== i;   // not the first box of its character
const spCv = () => $('splitCanvas');

function splitDraw(cv = spCv(), scale = SP.scale) {
  const x = cv.getContext('2d');
  if (!SP.img) { const t = $('splitThumb'); if (t) { t.removeAttribute('src'); t.style.display = 'none'; } return; }
  x.drawImage(SP.img, 0, 0, cv.width, cv.height);
  SP.boxes.concat(SP.drag ? [SP.drag] : []).forEach((b, i) => {
    const on = i === SP.sel, g = b[4] || (SP.partOf || spNextGroup());
    x.lineWidth = on ? 4 : 2; x.strokeStyle = spColor(g); x.setLineDash(i < SP.boxes.length && spIsPart(i) ? [6, 4] : []);
    x.strokeRect(b[0] * scale, b[1] * scale, b[2] * scale, b[3] * scale);
    x.fillStyle = x.strokeStyle; x.font = '14px sans-serif'; x.fillText(String(g) + (i < SP.boxes.length && spIsPart(i) ? ' (part)' : ''), b[0] * scale + 4, b[1] * scale + 16);
  });
  if (SP.sel >= 0 && SP.boxes[SP.sel]) {                       // handles: 4 corners + 4 edge midpoints
    const [bx, by, bw, bh] = SP.boxes[SP.sel].map(v => v * scale);
    x.setLineDash([]); x.fillStyle = '#fff'; x.strokeStyle = '#000'; x.lineWidth = 1.5;
    for (const [hx, hy] of [[bx, by], [bx + bw / 2, by], [bx + bw, by], [bx, by + bh / 2], [bx + bw, by + bh / 2], [bx, by + bh], [bx + bw / 2, by + bh], [bx + bw, by + bh]]) {
      x.fillRect(hx - 4, hy - 4, 8, 8); x.strokeRect(hx - 4, hy - 4, 8, 8);
    }
  }
  const has = SP.boxes.length > 0;
  $('splitGo').disabled = !has; $('splitClear').disabled = !has; $('splitDel').disabled = SP.sel < 0;
  $('splitPart').disabled = SP.sel < 0; $('splitGroup').disabled = SP.sel < 0; $('splitGroup').value = SP.sel >= 0 ? SP.boxes[SP.sel][4] : '';
}

function splitLoad(file) {
  const img = new Image();
  img.onload = () => {
    spClearPreview(); SP.img = img; SP.file = file; const thumb = $('splitThumb'); if (thumb) { thumb.src = img.src; thumb.style.display = ''; } SP.boxes = []; SP.sel = -1; SP.drag = null; SP.op = null; SP.partOf = null;
    SP.scale = Math.min(1, 1100 / img.naturalWidth);
    const cv = spCv(); cv.width = Math.round(img.naturalWidth * SP.scale); cv.height = Math.round(img.naturalHeight * SP.scale); cv.style.display = 'block';
    $('splitAuto').disabled = false; $('splitPeople').disabled = false; splitDraw();
    const kept = spLS.get(SPB);                                      // a detect step that finished while this page was away
    if (kept && kept.file && kept.file[0] === file.name && kept.file[1] === file.size) { spLS.del(SPB); spApplyBoxes(kept.boxes, ' found while you were away (restored)'); }
    $('splitBox').open = true; cv.scrollIntoView({behavior: 'smooth', block: 'start'});      // the image sits below the hint text: bring its top edge on screen
  };
  img.src = URL.createObjectURL(file);
}

// ---- zoom overlay: the same splitDraw, painted larger into #split-zoom-canvas (sized to the viewport width) ----------------
function spZoomPaint() {
  const zc = $('split-zoom-canvas');
  if (!zc || !SP.img) return;
  const scale = window.innerWidth / SP.img.naturalWidth;
  zc.width = Math.round(SP.img.naturalWidth * scale); zc.height = Math.round(SP.img.naturalHeight * scale);
  splitDraw(zc, scale);
}
function splitZoomOpen() {
  const z = $('split-zoom');
  if (!z || !SP.img) return;
  SP.zoomOpen = true; z.hidden = false; spZoomPaint();
}
function splitZoomClose() {
  const z = $('split-zoom');
  SP.zoomOpen = false; if (z) z.hidden = true;
}

const splitPos = e => { const r = spCv().getBoundingClientRect(); return [(e.clientX - r.left) * spCv().width / r.width / SP.scale, (e.clientY - r.top) * spCv().height / r.height / SP.scale]; };
const splitHit = p => SP.boxes.findIndex(b => p[0] >= b[0] && p[0] <= b[0] + b[2] && p[1] >= b[1] && p[1] <= b[1] + b[3]);

// Dragging: with a box selected, grab one of its edges/corners to resize it or drag inside it to move it (Shift, or the
// "Add part" mode, draws a NEW box instead). Anywhere else a drag draws a new box and a click selects the box under it.
const spTol = () => (SP.tolPx || 9) / SP.scale;       // grab distance in image pixels: 9 screen px for a mouse, 24 for a finger
const spBounds = () => ({w: SP.img.naturalWidth, h: SP.img.naturalHeight});
const spClampPt = p => [Math.max(0, Math.min(SP.img.naturalWidth, p[0])), Math.max(0, Math.min(SP.img.naturalHeight, p[1]))];
spCv().tabIndex = 0;
spCv().onpointerdown = e => {
  if (!SP.img) return;
  // A finger drag normally scrolls the page: it only edits boxes while "Edit boxes" is on (the canvas then has touch-action:none).
  if (e.pointerType === 'touch' && !spCv().classList.contains('edit')) return;
  SP.tolPx = e.pointerType === 'touch' ? 24 : 9;
  try { spCv().setPointerCapture(e.pointerId); } catch (err) { /* synthetic event */ }
  spCv().focus();
  const p = splitPos(e);
  if (SP.sel >= 0 && !SP.partOf && !e.shiftKey) {
    const h = SFBoxEdit.handleAt(SP.boxes[SP.sel], p, spTol());
    if (h) { SP.op = {handle: h, start: p, orig: SP.boxes[SP.sel].slice()}; e.preventDefault(); return; }
  }
  SP.drag = [p[0], p[1], 0, 0]; SP.start = p;
};
window.addEventListener('pointermove', e => {
  if (!SP.img) return;
  if (SP.op) {
    const p = splitPos(e);
    SP.boxes[SP.sel] = SFBoxEdit.applyDrag(SP.op.orig, SP.op.handle, p[0] - SP.op.start[0], p[1] - SP.op.start[1], spBounds());
    splitDraw();
  } else if (SP.drag) {
    const p = spClampPt(splitPos(e)), s = SP.start;
    SP.drag = [Math.min(s[0], p[0]), Math.min(s[1], p[1]), Math.abs(p[0] - s[0]), Math.abs(p[1] - s[1])]; splitDraw();
  } else if (e.target === spCv()) {                    // hover: show what a press here would grab
    const p = splitPos(e);
    spCv().style.cursor = SP.sel >= 0 && !SP.partOf && !e.shiftKey ? SFBoxEdit.cursorFor(SFBoxEdit.handleAt(SP.boxes[SP.sel], p, spTol())) : 'crosshair';
  }
});
const spUp = e => {
  if (SP.op) { SP.op = null; splitDraw(); return; }
  if (!SP.drag) return;
  const d = SP.drag.map(Math.round); SP.drag = null;
  if (d[2] > 12 && d[3] > 12) { SP.boxes.push(d.concat([SP.partOf || spNextGroup()])); SP.partOf = null; $('splitStatus').textContent = ''; SP.sel = SP.boxes.length - 1; }
  else SP.sel = splitHit(SP.start);          // a click, not a drag: select the box under it
  splitDraw();
};
window.addEventListener('pointerup', spUp);
window.addEventListener('pointercancel', spUp);
spCv().onkeydown = e => {                              // arrows nudge the selected box (Shift: 10 px), Delete removes it, Esc lets go
  if (e.key === 'Escape') { SP.sel = -1; SP.partOf = null; splitDraw(); e.preventDefault(); return; }
  if (SP.sel < 0) return;
  if (e.key === 'Delete' || e.key === 'Backspace') { SP.boxes.splice(SP.sel, 1); SP.sel = -1; splitDraw(); e.preventDefault(); return; }
  const step = e.shiftKey ? 10 : 1, d = {ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step]}[e.key];
  if (!d) return;
  SP.boxes[SP.sel] = SFBoxEdit.applyDrag(SP.boxes[SP.sel], 'move', d[0], d[1], spBounds()); splitDraw(); e.preventDefault();
};

// ---- slow steps run as background jobs --------------------------------------------------------------------------------------
// Find people takes 1-2 minutes and a phone cuts a long request the moment its tab goes to the background ("Failed to fetch").
// So the server does the step as a job (?async=1) and this page asks "done yet?" with short requests: those survive the tab being
// backgrounded, and polling resumes when you come back. The job id is kept in localStorage so even a reloaded page re-attaches.
const SPJ = 'sf-split-job', SPB = 'sf-split-boxes';
const spLS = {
  get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* storage blocked: still works while the page stays open */ } },
  del(k) { try { localStorage.removeItem(k); } catch (e) { /* ignore */ } },
};
// Wait `ms`, or until the tab becomes visible again (then poll straight away instead of after a throttled timer).
const spNap = ms => new Promise(res => {
  const done = () => { clearTimeout(t); document.removeEventListener('visibilitychange', onVis); res(); };
  const onVis = () => { if (!document.hidden) done(); };
  const t = setTimeout(done, ms); document.addEventListener('visibilitychange', onVis);
});
async function spWait(jid, label, onTick) {
  const started = Date.now(), stallMs = 5 * 60 * 1000;      // log marker only: a job still running after 5 min is noted once, never aborted
  let stalledWarned = false;
  for (;;) {
    let j;
    // poll-ok: pre-existing job-status poll; one request per tick, only while a single job runs; idle cost unmeasured - verify
    try { j = await api('/api/work/' + jid); }
    catch (e) {
      if (/unknown job/.test(e.message || '')) throw e;           // gone for good (over an hour old, or the server restarted)
      await spNap(3000); continue;                                // a blip while the tab was in the background: ask again
    }
    if (j.status === 'done') return j.result;
    if (j.status === 'error') throw new Error(j.error || 'the step failed');
    if (onTick) onTick(j);
    if (!stalledWarned && Date.now() - started > stallMs) { stalledWarned = true; console.warn(`${label}: job ${jid} still running after ${Math.round((Date.now() - started) / 1000)} s`); }
    await spNap(3000);
  }
}
// Start a step as a job and wait for it. kind says what to do with the result if this page is reloaded meanwhile.
async function spJob(path, body, label, kind) {
  const {job_id} = await api(path + (path.includes('?') ? '&' : '?') + 'async=1', body);
  spLS.set(SPJ, {id: job_id, label, kind, at: Date.now(), file: SP.file ? [SP.file.name, SP.file.size] : null});
  try {
    return await spWait(job_id, label, j => { $('splitStatus').textContent = `${label} (working ${Math.round(j.elapsed || 0)} s${document.hidden ? ', you can switch away' : ''})…`; });
  } finally { spLS.del(SPJ); }
}

$('splitZoom').onclick = () => {                      // full size inside the scrolling wrapper, for placing boxes on a small screen
  SP.zoom = !SP.zoom; spCv().style.maxWidth = SP.zoom ? 'none' : '100%'; $('splitZoom').textContent = SP.zoom ? 'Fit' : 'Zoom';
};
// Enlarge button, plus a click (not a drag) on the small canvas that hits no box: open the zoom. Box selection keeps working.
const spEnlarge = $('splitEnlarge');
if (spEnlarge) spEnlarge.onclick = splitZoomOpen;
let spDownAt = null;
spCv().addEventListener('pointerdown', e => { spDownAt = [e.clientX, e.clientY]; });
spCv().addEventListener('click', e => {
  if (!spDownAt || Math.hypot(e.clientX - spDownAt[0], e.clientY - spDownAt[1]) > 5) return;
  if (splitHit(splitPos(e)) >= 0) return;
  splitZoomOpen();
});
// Close: the backdrop (the overlay element itself) or any button inside it. Clicks on the zoomed canvas do not close.
const spZoomEl = $('split-zoom');
if (spZoomEl) spZoomEl.addEventListener('click', e => {
  if (e.target === spZoomEl || (e.target.closest && e.target.closest('button'))) splitZoomClose();
});
// Redraw on resize only while the overlay is open (event-driven, no timers).
window.addEventListener('resize', () => { if (SP.zoomOpen) spZoomPaint(); });

$('splitEdit').onclick = () => {
  const on = spCv().classList.toggle('edit'); $('splitEdit').textContent = 'Edit boxes: ' + (on ? 'on' : 'off'); $('splitEdit').classList.toggle('primary', on);
};
// Errors go in the status line (red), never alert(). Any later status text clears the red.
let spFailing = false;
new MutationObserver(() => { if (!spFailing) $('splitStatus').classList.remove('err'); }).observe($('splitStatus'), {childList: true, characterData: true, subtree: true});
function spFail(e) { spFailing = true; const el = $('splitStatus'); el.textContent = e.message || String(e); el.classList.add('err'); queueMicrotask(() => { spFailing = false; }); }
$('splitFile').onchange = e => { if (e.target.files[0]) splitLoad(e.target.files[0]); };
$('splitDel').onclick = () => { if (SP.sel >= 0) { SP.boxes.splice(SP.sel, 1); SP.sel = -1; splitDraw(); } };
$('splitClear').onclick = () => { SP.boxes = []; SP.sel = -1; SP.partOf = null; splitDraw(); };
$('splitGroup').onchange = () => { if (SP.sel >= 0) { SP.boxes[SP.sel][4] = Math.max(1, Math.min(12, +$('splitGroup').value || 1)); splitDraw(); } };
$('splitPart').onclick = () => { if (SP.sel >= 0) { SP.partOf = SP.boxes[SP.sel][4]; $('splitStatus').textContent = 'draw the part that belongs to character ' + SP.partOf; splitDraw(); } };
$('splitAuto').onclick = async () => {
  $('splitStatus').textContent = 'finding figures…'; $('splitAuto').disabled = true; $('splitPeople').disabled = true;
  try { spApplyBoxes((await spJob('/api/sprites/detect', SP.file, 'finding figures', 'boxes')).boxes, ' found, adjust if needed'); }
  catch (e) { spFail(e); }
  $('splitAuto').disabled = false; $('splitPeople').disabled = false;
};
// New boxes from a detect step: [[x,y,w,h]...] -> numbered boxes.
function spApplyBoxes(boxes, tail) {
  SP.boxes = boxes.map((b, i) => b.slice(0, 4).concat([i + 1])); SP.sel = -1; SP.partOf = null;
  $('splitStatus').textContent = SP.boxes.length + tail; splitDraw();
}
$('splitPeople').onclick = async () => {   // OpenPose on the CPU: one box per person, for crowds that auto-detect returns as one blob
  $('splitStatus').textContent = 'finding people (a minute or two: you can switch to another app, the server keeps working)…'; $('splitPeople').disabled = true; $('splitAuto').disabled = true;
  try { spApplyBoxes((await spJob('/api/sprites/detect?people=1', SP.file, 'finding people', 'boxes')).boxes, " people found: drag the edges of a box to resize it, or its middle to move it (touch: turn on Edit boxes), set Character # to merge parts, then Preview split"); }
  catch (e) { spFail(e); }
  $('splitPeople').disabled = false; $('splitAuto').disabled = false;
};
// Preview: the server cuts the characters out and returns them WITHOUT saving; Save uploads the ones left ticked.
// The server names cards <file>-<character number>: that number and colour match the box drawn on the canvas.
const spCardNo = (name, i) => +(String(name).match(/-(\d+)$/) || [0, i + 1])[1] || i + 1;
const spCount = () => { const all = document.querySelectorAll('.spKeep'); $('splitCount').textContent = [...all].filter(c => c.checked).length + ' of ' + all.length + ' selected'; };
const spClearPreview = () => { SP.preview = null; $('splitPreview').hidden = true; $('splitPrevCards').innerHTML = ''; $('splitSaveStatus').textContent = ''; };
// Show a preview result (the same JSON whether it came straight back or from a job that finished while the page was away).
function spShowPreview(r) {
  SP.preview = r.sprites;
  $('splitPrevCards').innerHTML = r.sprites.map((s, i) => `<div class="card2 pcard" style="border-top-color:${spColor(spCardNo(s.name, i))}">
    <div class="bar"><input type="checkbox" class="spKeep" data-i="${i}" checked title="Save this one"><img class="checker" alt="${esc(s.name)}" src="${s.png}" style="width:120px;max-width:40%;height:auto;flex:0 0 auto"><input type="text" class="spName" data-i="${i}" value="${esc(s.name)}" style="flex:1;min-width:0"></div>
    <div class="muted"><span class="chip" style="background:${spColor(spCardNo(s.name, i))}">box ${spCardNo(s.name, i)}</span> ${s.w} x ${s.h}</div></div>`).join('');
  document.querySelectorAll('.spKeep').forEach(c => { c.onchange = spCount; }); spCount();
  $('splitPreview').hidden = false; $('splitPreview').scrollIntoView({block: 'nearest'});
  $('splitStatus').textContent = r.sprites.length + ' cut out' + (r.photocraft ? ' (overlaps trimmed)' : '') + (r.skipped && r.skipped.length ? '. Nothing was left of character ' + r.skipped.join(', ') + ' (its box sits inside another character: delete it or redraw)' : '') + '. Adjust the boxes and preview again, or save.';
}
$('splitGo').onclick = async () => {
  $('splitStatus').textContent = 'cutting ' + new Set(SP.boxes.map(b => b[4])).size + ' characters (a minute or two: you can switch to another app, the server keeps working)…'; $('splitGo').disabled = true; spClearPreview();
  const name = encodeURIComponent(SP.file.name.replace(/\.[^.]+$/, ''));
  try {
    spShowPreview(await spJob(`/api/sprites/split?preview=1&name=${name}&photocraft=${$('splitPc').checked ? 1 : 0}&boxes=${encodeURIComponent(JSON.stringify(SP.boxes))}`, SP.file, 'cutting', 'preview'));
  } catch (e) { spFail(e); }
  splitDraw();
};
$('splitDiscard').onclick = spClearPreview;
$('splitSave').onclick = async () => {
  const keep = [...document.querySelectorAll('.spKeep')].filter(c => c.checked).map(c => +c.dataset.i);
  if (!keep.length) { $('splitSaveStatus').textContent = 'tick at least one'; return; }
  $('splitSave').disabled = true; $('splitSaveStatus').textContent = 'saving…';
  try {
    const ids = await Promise.all(keep.map(async (i) => {
      const name = document.querySelector(`.spName[data-i="${i}"]`).value.trim() || SP.preview[i].name;
      return (await api(`/api/sprites/upload?name=${encodeURIComponent(name)}`, await (await fetch(SP.preview[i].png)).blob())).id;
    }));
    S.fresh = new Set(ids);                       // ringed + tagged "new" in the library until the page is reloaded
    if (typeof loadAssets === 'function') await loadAssets();
    const msg = keep.length + ' sprite' + (keep.length > 1 ? 's' : '') + ' saved to the library';
    spClearPreview(); $('splitStatus').textContent = msg; toast(msg, 'Show', () => showFresh(ids));
  } catch (e) { $('splitSaveStatus').textContent = ''; spFail(e); }
  $('splitSave').disabled = false;
};

// A page that was reloaded (or thrown out of memory) while a step ran re-attaches to it: a finished preview comes straight back;
// finished boxes wait until the same image is chosen again (the page cannot keep the picture itself).
(async () => {
  const k = spLS.get(SPJ);
  if (!k || Date.now() - k.at > 2 * 3600 * 1000) { spLS.del(SPJ); return; }
  $('splitStatus').textContent = 'checking on the step you started earlier…';
  try {
    const r = await spWait(k.id, k.label, j => { $('splitStatus').textContent = `${k.label} (working ${Math.round(j.elapsed || 0)} s)…`; });
    if (k.kind === 'preview') { spShowPreview(r); $('splitStatus').textContent = 'the cut-out you started finished while you were away: ' + $('splitStatus').textContent; }
    else {
      spLS.set(SPB, {file: k.file, boxes: r.boxes});
      $('splitStatus').textContent = r.boxes.length + ' found' + (k.file ? ' in ' + k.file[0] + ': choose that image again to see the boxes' : ': choose the image again to see them');
    }
  } catch (e) { $('splitStatus').textContent = 'the earlier step is gone (' + (e.message || e) + '): start it again'; }
  spLS.del(SPJ);
})();
