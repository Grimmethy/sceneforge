'use strict';
// Sprite editor tools on top of app.js's brush editor: lasso, polygon, magic wand, slice, undo/redo. The pixel work is
// in edtools-core.js (SFEdit). Uses app.js's ed / edC / edX / openEditor / api / S / loadAssets, so it loads after it.
(() => {
  const E = SFEdit, hist = new E.History();
  const T = {tool: 'brush', pts: null, line: null, drag: false};
  const wrap = edC.parentElement; wrap.style.position = 'relative';
  const ov = document.createElement('canvas'); ov.style.cssText = 'position:absolute;pointer-events:none'; wrap.appendChild(ov);
  const octx = ov.getContext('2d');

  const snap = () => edX.getImageData(0, 0, edC.width, edC.height);
  const toImg = d => ({data: d.data, w: d.width, h: d.height});
  const refreshBtns = () => { $('edUndo').disabled = !hist.past.length; $('edRedo').disabled = !hist.future.length; };
  const checkpoint = () => { hist.push(snap()); refreshBtns(); };
  function restoreSnap(d) { if (d) { edX.putImageData(d, 0, 0); } refreshBtns(); }

  function syncOverlay() {
    ov.width = edC.width; ov.height = edC.height;
    ov.style.left = edC.offsetLeft + 'px'; ov.style.top = edC.offsetTop + 'px';
    ov.style.width = edC.clientWidth + 'px'; ov.style.height = edC.clientHeight + 'px';
  }
  const px = e => { const b = edC.getBoundingClientRect(); return [(e.clientX - b.left) * edC.width / b.width, (e.clientY - b.top) * edC.height / b.height]; };

  function drawOverlay(cursor) {
    syncOverlay(); octx.clearRect(0, 0, ov.width, ov.height);
    const k = edC.width / (edC.clientWidth || edC.width);
    octx.lineWidth = 2 * k; octx.setLineDash([6 * k, 4 * k]);
    const path = (pts, close) => { octx.beginPath(); pts.forEach((p, i) => i ? octx.lineTo(p[0], p[1]) : octx.moveTo(p[0], p[1])); if (close) octx.closePath(); octx.stroke(); };
    for (const [col, off] of [['#000', 0], ['#ffd23f', 6 * k]]) {
      octx.strokeStyle = col; octx.lineDashOffset = off;
      if (T.pts && T.pts.length > 1) path(cursor && T.tool === 'poly' ? T.pts.concat([cursor]) : T.pts, T.tool === 'lasso');
      if (T.line) { path(T.line, false); }
    }
    if (T.line) {   // arrow head: the cut-off side is to the right of this direction
      const [a, b] = T.line, ang = Math.atan2(b[1] - a[1], b[0] - a[0]), L = 14 * k;
      octx.setLineDash([]); octx.strokeStyle = '#ff4d4d'; octx.beginPath();
      octx.moveTo(b[0], b[1]); octx.lineTo(b[0] - L * Math.cos(ang - 0.45), b[1] - L * Math.sin(ang - 0.45));
      octx.moveTo(b[0], b[1]); octx.lineTo(b[0] - L * Math.cos(ang + 0.45), b[1] - L * Math.sin(ang + 0.45)); octx.stroke();
    }
  }
  const clearOverlay = () => { T.pts = null; T.line = null; T.drag = false; syncOverlay(); octx.clearRect(0, 0, ov.width, ov.height); };

  function origImg() {
    if (!ed.orig) return null;
    const c = document.createElement('canvas'); c.width = edC.width; c.height = edC.height;
    const x = c.getContext('2d', {willReadFrequently: true}); x.drawImage(ed.orig, 0, 0, c.width, c.height);
    return toImg(x.getImageData(0, 0, c.width, c.height));
  }
  function applyOp(mask) {
    const op = $('edAct').value;
    if (op === 'restore' && !ed.orig) { alert('This sprite has no original to paint back from.'); return; }
    checkpoint();
    const d = snap(); E.applyMask(toImg(d), mask, op, op === 'restore' ? origImg() : null);
    edX.putImageData(d, 0, 0);
  }

  async function sliceAway(a, b) {
    const mask = E.sideMask(a, b, edC.width, edC.height);
    if ($('edKeepCut').checked) {
      const part = E.extract(toImg(snap()), mask);
      if (part.box) {
        const [x, y, w, h] = part.box, c = document.createElement('canvas'); c.width = w; c.height = h;
        c.getContext('2d').putImageData(new ImageData(part.img.data, edC.width, edC.height), -x, -y);
        const blob = await new Promise(r => c.toBlob(r, 'image/png'));
        try { await api(`/api/sprites/upload?name=${encodeURIComponent($('edName').textContent + '-cut')}`, blob); await loadAssets(); }
        catch (e) { alert(e.message); return; }
      }
    }
    checkpoint();
    const d = snap(); E.applyMask(toImg(d), mask, 'erase'); edX.putImageData(d, 0, 0);
  }

  function closePoly() {
    const pts = T.pts; clearOverlay();
    if (pts && pts.length >= 3) applyOp(E.polygonMask(pts, edC.width, edC.height));
  }

  const brushDown = edC.onpointerdown, brushMove = edC.onpointermove, brushUp = edC.onpointerup;
  edC.onpointerdown = e => {
    if (T.tool === 'brush') { checkpoint(); return brushDown(e); }
    const p = px(e);
    if (T.tool === 'lasso') { T.pts = [p]; T.drag = true; edC.setPointerCapture(e.pointerId); }
    else if (T.tool === 'slice') { T.line = [p, p]; T.drag = true; edC.setPointerCapture(e.pointerId); }
    else if (T.tool === 'wand') applyOp(E.floodSelect(toImg(snap()), p[0], p[1], +$('edTol').value, $('edContig').checked));
    else if (T.tool === 'poly') {
      const k = edC.width / (edC.clientWidth || edC.width);
      if (T.pts && T.pts.length >= 3 && Math.hypot(p[0] - T.pts[0][0], p[1] - T.pts[0][1]) < 10 * k) return closePoly();
      (T.pts = T.pts || []).push(p); drawOverlay(p);
    }
  };
  edC.onpointermove = e => {
    if (T.tool === 'brush') return brushMove(e);
    const p = px(e);
    if (T.tool === 'lasso' && T.drag) { T.pts.push(p); drawOverlay(); }
    else if (T.tool === 'slice' && T.drag) { T.line[1] = p; drawOverlay(); }
    else if (T.tool === 'poly' && T.pts) drawOverlay(p);
  };
  edC.onpointerup = async e => {
    if (T.tool === 'brush') return brushUp(e);
    if (T.tool === 'lasso' && T.drag) { const pts = T.pts; clearOverlay(); if (pts.length >= 3) applyOp(E.polygonMask(pts, edC.width, edC.height)); }
    else if (T.tool === 'slice' && T.drag) { const l = T.line; clearOverlay(); if (Math.hypot(l[1][0] - l[0][0], l[1][1] - l[0][1]) > 4) await sliceAway(l[0], l[1]); }
  };
  edC.ondblclick = () => { if (T.tool === 'poly' && T.pts) { T.pts.pop(); closePoly(); } };   // the 2nd click of the double-click added a duplicate point

  function setTool(t) {
    T.tool = t; clearOverlay();
    document.querySelectorAll('#edTools [data-tool]').forEach(b => b.classList.toggle('primary', b.dataset.tool === t));
    edC.style.cursor = t === 'brush' ? '' : 'crosshair';
  }
  document.querySelectorAll('#edTools [data-tool]').forEach(b => b.onclick = () => setTool(b.dataset.tool));
  // the existing Erase / Paint back buttons mean "use the brush"
  for (const id of ['edErase', 'edRestore']) { const f = $(id).onclick; $(id).onclick = ev => { setTool('brush'); f(ev); }; }

  $('edUndo').onclick = () => restoreSnap(hist.undo(snap()));
  $('edRedo').onclick = () => restoreSnap(hist.redo(snap()));
  document.addEventListener('keydown', e => {
    if ($('editor').hidden) return;
    const k = e.key.toLowerCase();
    if ((e.ctrlKey || e.metaKey) && k === 'z') { e.preventDefault(); $(e.shiftKey ? 'edRedo' : 'edUndo').click(); }
    else if ((e.ctrlKey || e.metaKey) && k === 'y') { e.preventDefault(); $('edRedo').click(); }
    else if (k === 'enter' && T.tool === 'poly' && T.pts) { e.preventDefault(); closePoly(); }
    else if (k === 'escape' && (T.pts || T.line)) { e.preventDefault(); e.stopPropagation(); clearOverlay(); }
  }, true);

  const open = openEditor;   // a freshly opened sprite starts with an empty history and the brush
  openEditor = async id => { await open(id); hist.clear(); refreshBtns(); setTool('brush'); };
})();
