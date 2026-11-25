'use strict';
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const $ = id => document.getElementById(id);
const sleep = ms => new Promise(r => setTimeout(r, ms));
// The one fetch helper: JSON in/out (or a raw Blob body), server error text surfaced.
async function api(path, body, method) {
  const init = {};
  if (body !== undefined) {
    init.method = method || 'POST';
    if (body instanceof Blob) { init.body = body; } else { init.headers = {'Content-Type': 'application/json'}; init.body = JSON.stringify(body); }
  } else if (method) init.method = method;
  const r = await fetch(path, init);
  let j = null; try { j = await r.json(); } catch (e) { /* not JSON */ }
  if (!r.ok) throw new Error((j && j.error) || r.statusText || 'HTTP ' + r.status);
  return j;
}
const say = t => { const s = $('status'); s.textContent = t || ''; s.className = 'muted'; };
// Errors show in the header status line, not in alert(): a modal alert hides behind the page on a phone and blocks all automation.
const fail = e => { const s = $('status'); s.textContent = '\u26a0 ' + (e.message || e); s.className = 'err'; };
// A short message at the bottom of the screen with one optional action ("4 sprites saved" / Show).
let toastTimer = null;
function toast(msg, label, fn) {
  $('toastMsg').textContent = msg; $('toastGo').hidden = !fn; $('toastGo').textContent = label || 'Show'; $('toast').hidden = false;
  $('toastGo').onclick = () => { $('toast').hidden = true; if (fn) fn(); };
  $('toastX').onclick = () => { $('toast').hidden = true; };
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { $('toast').hidden = true; }, 12000);
}

const S = {arr: {radius: 20, depth: 40, facing: 'none'}, opts: null, backgrounds: [], sprites: [], scene: null, sel: null, dirty: false, imgs: {}, boxes: {}};

// ---- tabs ---------------------------------------------------------------------------------
document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button').forEach(x => x.classList.toggle('on', x === b));
  document.querySelectorAll('.view').forEach(v => v.hidden = v.id !== 'v-' + b.dataset.view);
  if (b.dataset.view === 'scenes') draw();
});

// ---- assets -------------------------------------------------------------------------------
const imgUrl = (kind, id, v) => `/api/${kind}/${id}/image?v=${v || 0}`;
async function loadAssets() {
  [S.backgrounds, S.sprites] = await Promise.all([api('/api/backgrounds'), api('/api/sprites')]);
  renderAssets();
}
function renderAssets() {
  $('bgPick').innerHTML = S.backgrounds.map(b => `<div class="thumb bgt ${S.scene?.background?.id === b.id ? 'on' : ''}" data-bg="${esc(b.id)}" title="${esc(b.name)}"><img loading="lazy" src="${imgUrl('backgrounds', b.id)}"><span>${esc(b.name)}</span></div>`).join('') || '<span class="muted">No backdrops yet: make one in Backdrops.</span>';
  $('spPick').innerHTML = S.sprites.map(s => `<div class="thumb checker" data-sp="${esc(s.id)}" title="${esc(s.name)}"><img loading="lazy" src="${imgUrl('sprites', s.id, s.created)}"><span>${esc(s.name)}</span></div>`).join('') || '<span class="muted">No sprites yet: make one in Sprites.</span>';
  document.querySelectorAll('[data-bg]').forEach(el => el.onclick = () => { if (!S.scene) return; S.scene.background = {id: el.dataset.bg}; touch(); renderAssets(); draw(); });
  document.querySelectorAll('[data-sp]').forEach(el => el.onclick = () => addLayer(el.dataset.sp));
  const isNew = a => a.created && Date.now() / 1000 - a.created < 1800;      // made in the last half hour
  const card = (kind, a) => `<div class="card2 ${kind === 'backgrounds' ? 'bgc' : ''} ${S.fresh && S.fresh.has(a.id) ? 'fresh' : ''}" data-card="${esc(a.id)}"><div class="pic ${kind === 'sprites' ? 'checker' : ''}"><img loading="lazy" src="${imgUrl(kind, a.id, a.edited ? Date.now() : a.created)}"></div>
    <div class="meta"><b>${esc(a.name)}</b>${S.fresh && S.fresh.has(a.id) ? ' <span class="chip new">new</span>' : ''}<div class="muted">${esc(a.source || '')}${a.edited ? ' · edited' : ''}${a.seed != null ? ' · seed ' + a.seed : ''}</div>
    <div class="bar" style="margin:4px 0 0">${kind === 'sprites' ? `<button class="small" data-edit="${esc(a.id)}">Edit</button>` : ''}<button class="small" data-ren="${kind}:${esc(a.id)}">Rename</button><button class="small" data-del="${kind}:${esc(a.id)}">Delete</button></div></div></div>`;
  const q = ($('spFilter').value || '').trim().toLowerCase();
  const matches = a => !q || (a.name || '').toLowerCase().includes(q);
  const shown = S.sprites.filter(matches);
  // Non-matching cards stay in the DOM but get the hidden attribute (so their Edit/Rename/Delete handlers still bind).
  $('spCards').innerHTML = shown.length ? S.sprites.map(a => { const h = card('sprites', a); return matches(a) ? h : h.replace('class="card2 ', 'hidden class="card2 '); }).join('') : `<p class="muted">${q ? 'No sprite name contains "' + esc(q) + '".' : 'No sprites yet.'}</p>`;
  // 'N shown' count next to the filter box, recomputed on every filter pass (created on first use, so index.html is untouched).
  let cnt = $('spCount');
  if (!cnt) { cnt = document.createElement('span'); cnt.id = 'spCount'; cnt.className = 'muted'; $('spFilter').after(cnt); }
  cnt.textContent = `${shown.length} shown`;
  $('bgCards').innerHTML = S.backgrounds.map(a => card('backgrounds', a)).join('') || '<p class="muted">No backdrops yet.</p>';
  document.querySelectorAll('[data-edit]').forEach(b => b.onclick = () => openEditor(b.dataset.edit).catch(e => fail(e)));
  document.querySelectorAll('[data-ren]').forEach(b => b.onclick = async () => {
    const [k, id] = b.dataset.ren.split(':'); const cur = S[k].find(x => x.id === id);
    const n = prompt('Name', cur.name); if (!n) return;
    try { await api(`/api/${k}/${id}`, {name: n}, 'PATCH'); await loadAssets(); } catch (e) { fail(e); }
  });
  document.querySelectorAll('[data-del]').forEach(b => b.onclick = async () => {
    const [k, id] = b.dataset.del.split(':');
    if (!confirm('Delete this ' + k.slice(0, -1) + '? Scenes that use it will skip it.')) return;
    try { await api(`/api/${k}/${id}`, undefined, 'DELETE'); delete S.imgs[k + id]; await loadAssets(); draw(); } catch (e) { fail(e); }
  });
}

// ---- sprites tab: section bar + library filter ----------------------------------------------
document.querySelectorAll('#spNav [data-go]').forEach(b => b.onclick = () => {
  const t = $(b.dataset.go); const box = t.closest('details'); if (box) box.open = true;
  t.scrollIntoView({behavior: 'smooth', block: 'start'});
});
$('spFilter').oninput = () => renderAssets();
// Scroll to the first of some just-saved sprites and ring it, so "saved" is something you can see.
function showFresh(ids) {
  S.fresh = new Set(ids); renderAssets();
  if ($('spFilter').value) { $('spFilter').value = ''; renderAssets(); }
  const el = [...document.querySelectorAll('#spCards [data-card]')].find(c => S.fresh.has(c.dataset.card));
  if (el) el.scrollIntoView({behavior: 'smooth', block: 'center'});
}

// ---- generate / upload ----------------------------------------------------------------------
async function watchJob(jid, out) {
  for (;;) {
    const j = await api('/api/jobs/' + jid);
    out.textContent = j.status === 'running' ? `generating ${j.done.length + 1}/${j.total}…` : '';
    if (j.done.length) { try { await loadAssets(); } catch (e) { fail(e); } }
    if (j.status !== 'running') { if (j.error) throw new Error((SFCrowd.failureSummary(j) || j.error) + '\n(PromptForge and ComfyUI must be running.)'); return j; }
    await sleep(3000);
  }
}
async function generate(kind, params, btn, out) {
  btn.disabled = true;
  try { const {job_id} = await api(`/api/${kind}/generate`, params); const j = await watchJob(job_id, out); const note = SFCrowd.failureSummary(j); if (note) say(note); }
  catch (e) { fail(e); } finally { btn.disabled = false; out.textContent = ''; }
}
$('spGo').onclick = () => {
  const params = {character: $('spChar').value, condition: $('spCond').value, expression: $('spExpr').value, pose: $('spPose').value,
    style: $('spStyle').value, seed: $('spSeed').value, action: $('spAction').value, cutout: true, name: '', no_props: $('spNoProps').checked};
  const crowd = SFCrowd.parseCrowd($('spCrowd').value);       // a crowd set: each line is one sprite, its blanks inherit the form above
  if (crowd.length) params.variants = crowd; else params.batch = +$('spBatch').value || 1;
  generate('sprites', params, $('spGo'), $('spStatus'));
};
$('bgLoc').onchange = async () => {      // pick a saved scene template -> its text fills the box (still editable before generating)
  const name = $('bgLoc').value;
  if (!name) return;
  try { $('bgText').value = (await api('/api/locations/' + encodeURIComponent(name))).text; }
  catch (e) { $('bgStatus').textContent = 'Could not load that template: ' + e.message; }
};
$('bgGo').onclick = () => generate('backgrounds', {text: $('bgText').value, style: $('bgStyle').value, seed: $('bgSeed').value, batch: +$('bgBatch').value || 1}, $('bgGo'), $('bgStatus'));
async function upload(kind, files, cutout) {
  say('uploading…');
  try {
    for (const f of files) await api(`/api/${kind}/upload?name=${encodeURIComponent(f.name.replace(/\.[^.]+$/, ''))}${cutout ? '&cutout=1' : ''}`, f);
    await loadAssets();
  } catch (e) { fail(e); } say('');
}
$('spFile').onchange = async e => { await upload('sprites', [...e.target.files], $('upCut').checked); e.target.value = ''; };
$('bgFile').onchange = async e => { await upload('backgrounds', [...e.target.files], false); e.target.value = ''; };
function fillForms() {
  const o = S.opts, opt = (a, f = x => x) => a.map(x => `<option value="${esc(f(x))}">${esc(f(x))}</option>`).join('');
  $('spChar').innerHTML = opt(o.characters, c => c.name);
  $('spExpr').innerHTML = opt(o.expressions);
  $('spPose').innerHTML = opt(o.poses);
  const styles = opt(o.styles.filter(s => s !== 'none'));
  $('spStyle').innerHTML = styles; $('bgStyle').innerHTML = styles;
  $('bgLoc').innerHTML = '<option value="">(none: describe it below)</option>' + (o.locations || []).map(n => `<option>${esc(n)}</option>`).join('');
  $('spStyle').value = $('bgStyle').value = o.styles.includes('watercolor') ? 'watercolor' : o.styles[0];
  const conds = () => { const c = o.characters.find(x => x.name === $('spChar').value); $('spCond').innerHTML = '<option value="">(base)</option>' + opt(c ? c.conditions : []); };
  $('spChar').onchange = conds; conds();
  if (o.error) say(o.error);
}

// ---- scene editor -------------------------------------------------------------------------
const stage = $('stage'), ctx = stage.getContext('2d');
function touch() { S.dirty = true; $('sceneInfo').textContent = 'unsaved changes'; }
function getImg(kind, id) {
  const k = kind + id; let e = S.imgs[k];
  if (!e) {
    e = S.imgs[k] = {img: new Image(), ready: false};
    e.img.onload = () => { e.ready = true; if (kind === 'sprites') e.box = alphaBox(e.img); draw(); };
    e.img.onerror = () => { e.failed = true; };
    const meta = (S[kind] || []).find(x => x.id === id);
    e.img.src = imgUrl(kind, id, meta && (meta.edited ? Date.now() : meta.created));
  }
  return e;
}
function alphaBox(img) {   // bounding box of the visible pixels (alpha > 24), like the server's crop
  const c = document.createElement('canvas'); c.width = img.naturalWidth; c.height = img.naturalHeight;
  const x = c.getContext('2d'); x.drawImage(img, 0, 0);
  const d = x.getImageData(0, 0, c.width, c.height).data; let x0 = c.width, y0 = c.height, x1 = -1, y1 = -1;
  for (let y = 0; y < c.height; y++) for (let xx = 0; xx < c.width; xx++) if (d[(y * c.width + xx) * 4 + 3] > 24) { if (xx < x0) x0 = xx; if (xx > x1) x1 = xx; if (y < y0) y0 = y; if (y > y1) y1 = y; }
  return x1 < 0 ? null : {x: x0, y: y0, w: x1 - x0 + 1, h: y1 - y0 + 1, data: d, W: c.width};
}
function layerRect(ly) {   // placement in canvas px: left, top, width, height
  const e = getImg('sprites', ly.sprite); if (!e.ready || !e.box) return null;
  const H = S.scene.height * ly.h * SFScale.spriteScale(S.sprites, ly.sprite), W = e.box.w * H / e.box.h;
  return {l: ly.x * S.scene.width - W / 2, t: ly.y * S.scene.height - H, w: W, h: H, e};
}
const feet = ly => ({x: ly.x * S.scene.width, y: ly.y * S.scene.height});   // the anchor a tilt turns about
function bgAverage(sc) {
  const b = sc.background && getImg('backgrounds', sc.background.id);
  if (!b || !b.ready) return [214, 208, 196];
  const c = document.createElement('canvas'); c.width = c.height = 1; const x = c.getContext('2d');
  x.imageSmoothingQuality = 'high'; x.drawImage(coverCanvas(b.img, sc.width, sc.height), 0, 0, 1, 1);
  return [...x.getImageData(0, 0, 1, 1).data.slice(0, 3)];
}
function coverCanvas(img, W, H) {
  const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d');
  const s = Math.max(W / img.naturalWidth, H / img.naturalHeight), w = img.naturalWidth * s, h = img.naturalHeight * s;
  x.drawImage(img, (W - w) / 2, (H - h) / 2, w, h); return c;
}
function draw() {
  const sc = S.scene; if (!sc || $('v-scenes').hidden) return;
  if (stage.width !== sc.width || stage.height !== sc.height) { stage.width = sc.width; stage.height = sc.height; }
  ctx.fillStyle = '#d6d0c4'; ctx.fillRect(0, 0, sc.width, sc.height);
  const bg = sc.background && getImg('backgrounds', sc.background.id);
  if (bg && bg.ready) ctx.drawImage(coverCanvas(bg.img, sc.width, sc.height), 0, 0);
  const avg = bgAverage(sc);
  for (const ly of sc.layers) {
    const r = layerRect(ly); if (!r) continue;
    if (ly.shadow) {
      ctx.save(); ctx.filter = `blur(${Math.max(4, r.w * 0.04)}px)`; ctx.fillStyle = 'rgba(30,24,20,.43)';
      ctx.beginPath(); ctx.ellipse(ly.x * sc.width, ly.y * sc.height - 2, r.w * 0.4, Math.max(6, r.w * 0.056), 0, 0, 7); ctx.fill(); ctx.restore();
    }
    const o = document.createElement('canvas'); o.width = Math.ceil(r.w); o.height = Math.ceil(r.h); const x = o.getContext('2d');
    x.save(); if (ly.flip) { x.translate(o.width, 0); x.scale(-1, 1); }
    x.drawImage(r.e.img, r.e.box.x, r.e.box.y, r.e.box.w, r.e.box.h, 0, 0, o.width, o.height); x.restore();
    if (ly.tint) { x.globalCompositeOperation = 'source-atop'; x.globalAlpha = ly.tint; x.fillStyle = `rgb(${avg})`; x.fillRect(0, 0, o.width, o.height); }
    const pv = feet(ly);   // a tilted layer turns about its feet, after the flip (as on the server)
    ctx.save(); ctx.translate(pv.x, pv.y); ctx.rotate((ly.rot || 0) * Math.PI / 180);
    ctx.globalAlpha = ly.opacity; ctx.drawImage(o, r.l - pv.x, r.t - pv.y); ctx.restore();
  }
  const sel = sc.layers.find(l => l.id === S.sel), r = sel && layerRect(sel);
  if (r) {
    ctx.strokeStyle = '#6ea8fe'; ctx.lineWidth = 2; ctx.setLineDash([8, 6]);
    const cs = SFTilt.rotatedCorners(r, feet(sel), sel.rot || 0);
    ctx.beginPath(); cs.forEach((c, i) => i ? ctx.lineTo(c.x, c.y) : ctx.moveTo(c.x, c.y)); ctx.closePath(); ctx.stroke(); ctx.setLineDash([]);
    ctx.fillStyle = '#6ea8fe'; ctx.beginPath(); ctx.arc(sel.x * sc.width, sel.y * sc.height, 6, 0, 7); ctx.fill();
  }
}
function renderLayers() {
  const sc = S.scene, name = id => (S.sprites.find(s => s.id === id) || {name: id + ' (missing)'}).name;
  $('layerList').innerHTML = [...sc.layers].reverse().map(l => `<div class="layer ${l.id === S.sel ? 'on' : ''}" data-l="${esc(l.id)}"><img class="checker" src="${imgUrl('sprites', l.sprite)}"><span class="nm">${esc(name(l.sprite))}</span></div>`).join('') || '<span class="muted">Click a sprite on the left to add it.</span>';
  document.querySelectorAll('[data-l]').forEach(el => el.onclick = () => { S.sel = el.dataset.l; renderLayers(); draw(); });
  const l = sc.layers.find(x => x.id === S.sel);
  $('props').innerHTML = !l ? '' : `<h3>Selected</h3>
    <label>Size <input type="range" id="pH" min="5" max="150" value="${Math.round(l.h * 100)}"></label>
    <label>Colour match <input type="range" id="pT" min="0" max="60" value="${Math.round(l.tint * 100)}"></label>
    <label>Opacity <input type="range" id="pO" min="10" max="100" value="${Math.round(l.opacity * 100)}"></label>
    <label>Tilt <input type="range" id="pR" min="-45" max="45" step="1" value="${Math.round(l.rot || 0)}"> <span id="pRv">${Math.round(l.rot || 0)}°</span> <button class="small" id="pR0">Reset tilt</button></label>
    <label title="Applies to this sprite in every scene">Sprite scale <input type="number" id="pSc" min="0.2" max="5" step="0.05" value="${SFScale.spriteScale(S.sprites, l.sprite)}"></label>
    <label>Shadow <input type="checkbox" id="pS" ${l.shadow ? 'checked' : ''}></label>
    <div class="bar"><button class="small" id="pF">Flip</button><button class="small" id="pD">Duplicate</button><button class="small" id="pUp">Forward ]</button><button class="small" id="pDn">Back [</button><button class="small" id="pX">Remove</button></div>
    <h3>Surround others around this one</h3>
    <label>Radius <input type="range" id="aR" min="3" max="60" value="${S.arr.radius}"> <span id="aRv">${S.arr.radius}%</span></label>
    <label>Depth <input type="range" id="aD" min="10" max="100" value="${S.arr.depth}"> <span id="aDv">${S.arr.depth}%</span></label>
    <label>Facing <select id="aF"><option value="none">Do not change</option><option value="right">Sprites face right</option><option value="left">Sprites face left</option></select></label>
    <div class="bar"><button class="small" id="aGo">Surround</button></div>`;
  if (!l) return;
  const set = (k, f) => e => { l[k] = f(e.target); touch(); draw(); };
  $('pH').oninput = set('h', t => t.value / 100); $('pT').oninput = set('tint', t => t.value / 100);
  $('pO').oninput = set('opacity', t => t.value / 100); $('pS').onchange = set('shadow', t => t.checked);
  $('pR').oninput = e => { l.rot = SFTilt.clampTilt(e.target.value); $('pRv').textContent = Math.round(l.rot) + '°'; touch(); draw(); };
  $('pR0').onclick = () => { l.rot = 0; touch(); renderLayers(); draw(); };
  $('pSc').onchange = async e => {   // the factor lives on the sprite (every scene that uses it), so it is saved at once, not with the scene
    const v = parseFloat(e.target.value);
    if (!Number.isFinite(v)) {
      say('Invalid scale. Please enter a number between ' + SFScale.MIN + ' and ' + SFScale.MAX + '.');
      e.target.value = SFScale.spriteScale(S.sprites, l.sprite);
      return;
    }
    try {
      const m = await api('/api/sprites/' + encodeURIComponent(l.sprite), {scale: v}, 'PATCH');
      S.sprites = S.sprites.map(s => s.id === m.id ? m : s); renderLayers(); draw();
    } catch (err) { e.target.value = SFScale.spriteScale(S.sprites, l.sprite); say('Could not update sprite scale: ' + (err.message || err)); }
  };
  $('pF').onclick = () => { l.flip = !l.flip; touch(); draw(); };
  $('pD').onclick = () => { const c = {...l, id: newLayerId(), x: Math.min(.95, l.x + .06)}; sc.layers.push(c); S.sel = c.id; touch(); renderLayers(); draw(); };
  $('pUp').onclick = () => move(1); $('pDn').onclick = () => move(-1);
  $('pX').onclick = removeSel;
  $('aR').oninput = e => { S.arr.radius = +e.target.value; $('aRv').textContent = S.arr.radius + '%'; };
  $('aD').oninput = e => { S.arr.depth = +e.target.value; $('aDv').textContent = S.arr.depth + '%'; };
  $('aF').value = S.arr.facing; $('aF').onchange = e => { S.arr.facing = e.target.value; };
  $('aGo').onclick = surroundOthers;
}
async function surroundOthers() {   // fan the other layers around the selected one on the server, then show the result
  if (!S.scene || !S.sel) return;
  if (S.scene.layers.length < 2) { say('Add at least one more sprite to arrange around this one.'); return; }
  say('arranging…');
  try {
    S.scene.name = $('sceneName').value || 'Untitled scene';
    await api('/api/scenes/' + S.scene.id, S.scene, 'PUT');
    S.scene = await api(`/api/scenes/${S.scene.id}/arrange`, {mode: 'surround', focal: S.sel, radius: S.arr.radius / 100, depth: S.arr.depth / 100, facing: S.arr.facing});
    S.dirty = false; $('sceneInfo').textContent = 'saved'; renderLayers(); draw(); say('arranged around the selected sprite');
  } catch (e) { say('Could not arrange: ' + (e.message || e)); }
}
const newLayerId = () => 'L' + Math.random().toString(36).slice(2, 7);
function addLayer(spriteId) {
  if (!S.scene) return;
  const n = S.scene.layers.length;
  const ly = {id: newLayerId(), sprite: spriteId, x: Math.min(.9, .3 + .2 * n), y: .95, h: .7, flip: false, shadow: true, tint: .14, opacity: 1, rot: 0};
  S.scene.layers.push(ly); S.sel = ly.id; touch(); renderLayers(); draw();
}
function move(d) {
  const L = S.scene.layers, i = L.findIndex(l => l.id === S.sel), j = i + d; if (i < 0 || j < 0 || j >= L.length) return;
  [L[i], L[j]] = [L[j], L[i]]; touch(); renderLayers(); draw();
}
function removeSel() { S.scene.layers = S.scene.layers.filter(l => l.id !== S.sel); S.sel = null; touch(); renderLayers(); draw(); }
function pt(e) { const b = stage.getBoundingClientRect(); return {x: (e.clientX - b.left) * stage.width / b.width, y: (e.clientY - b.top) * stage.height / b.height}; }
function hit(p) {   // topmost layer whose visible pixel is under p
  const L = S.scene.layers;
  for (let i = L.length - 1; i >= 0; i--) {
    const r = layerRect(L[i]); if (!r) continue;
    const q = SFTilt.toLayerSpace(p, feet(L[i]), L[i].rot || 0);   // the click in the layer's own, untilted space
    if (q.x < r.l || q.x > r.l + r.w || q.y < r.t || q.y > r.t + r.h) continue;
    let u = (q.x - r.l) / r.w; if (L[i].flip) u = 1 - u;
    const sx = Math.floor(r.e.box.x + u * r.e.box.w), sy = Math.floor(r.e.box.y + (q.y - r.t) / r.h * r.e.box.h);
    if (r.e.box.data[(sy * r.e.box.W + sx) * 4 + 3] > 24) return L[i];
  }
  return null;
}
let drag = null;
stage.onpointerdown = e => {
  if (!S.scene) return; const p = pt(e), l = hit(p);
  S.sel = l ? l.id : null; renderLayers(); draw();
  if (l) { drag = {l, dx: l.x * stage.width - p.x, dy: l.y * stage.height - p.y}; stage.setPointerCapture(e.pointerId); }
};
stage.onpointermove = e => {
  if (!drag) return; const p = pt(e);
  drag.l.x = (p.x + drag.dx) / stage.width; drag.l.y = (p.y + drag.dy) / stage.height; touch(); draw();
};
stage.onpointerup = () => { drag = null; };
stage.onwheel = e => {
  const l = S.scene && S.scene.layers.find(x => x.id === S.sel); if (!l) return;
  e.preventDefault(); l.h = Math.max(.05, Math.min(1.5, l.h * (e.deltaY < 0 ? 1.04 : 1 / 1.04))); touch(); renderLayers(); draw();
};
document.addEventListener('keydown', e => {
  if ($('v-scenes').hidden || !S.scene || /INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) return;
  const l = S.scene.layers.find(x => x.id === S.sel); if (!l) return;
  const k = e.key, st = e.shiftKey ? .02 : .005;
  if (k === 'Delete' || k === 'Backspace') removeSel();
  else if (k === 'ArrowLeft') l.x -= st; else if (k === 'ArrowRight') l.x += st;
  else if (k === 'ArrowUp') l.y -= st; else if (k === 'ArrowDown') l.y += st;
  else if (k === ']') return move(1); else if (k === '[') return move(-1);
  else if (k === ',' || k === '<' || k === '.' || k === '>') {   // tilt: . leans clockwise, , anticlockwise; Shift = 5 degrees
    l.rot = SFTilt.nudgeTilt(l.rot, (k === '.' || k === '>' ? 1 : -1) * (e.shiftKey ? 5 : 1)); e.preventDefault(); touch(); renderLayers(); return draw();
  } else return;
  e.preventDefault(); touch(); draw();
});

async function loadScenes(pick) {
  const list = await api('/api/scenes');
  $('sceneSel').innerHTML = list.map(s => `<option value="${esc(s.id)}">${esc(s.name)} (${s.layers})</option>`).join('');
  if (!list.length) { const s = await api('/api/scenes', {name: 'My first scene'}); return loadScenes(s.id); }
  await openScene(pick || $('sceneSel').value || list[0].id);
}
async function openScene(id) {
  if (S.dirty && !confirm('Discard unsaved changes to this scene?')) { $('sceneSel').value = S.scene.id; return; }
  S.scene = await api('/api/scenes/' + id); S.sel = null; S.dirty = false;
  $('sceneSel').value = id; $('sceneName').value = S.scene.name; $('sceneInfo').textContent = `${S.scene.width}×${S.scene.height}`;
  renderAssets(); renderLayers(); draw();
}
async function save() {
  S.scene.name = $('sceneName').value || 'Untitled scene';
  try { S.scene = await api('/api/scenes/' + S.scene.id, S.scene, 'PUT'); S.dirty = false; $('sceneInfo').textContent = 'saved'; await loadScenesList(); } catch (e) { fail(e); }
}
async function loadScenesList() {
  const list = await api('/api/scenes');
  $('sceneSel').innerHTML = list.map(s => `<option value="${esc(s.id)}">${esc(s.name)} (${s.layers})</option>`).join(''); $('sceneSel').value = S.scene.id;
}
$('sceneSel').onchange = () => openScene($('sceneSel').value);
$('newScene').onclick = async () => {
  const n = prompt('Name for the new scene', 'Untitled scene'); if (!n) return;
  if (S.dirty && !confirm('Discard unsaved changes to the current scene?')) return;
  S.dirty = false; const s = await api('/api/scenes', {name: n}); await loadScenes(s.id);
};
$('saveScene').onclick = save;
$('delScene').onclick = async () => {
  if (!confirm('Delete scene "' + S.scene.name + '"? The sprites and backdrops stay.')) return;
  await api('/api/scenes/' + S.scene.id, undefined, 'DELETE'); S.dirty = false; await loadScenes();
};
$('exportScene').onclick = async () => {
  await save(); say('exporting…');
  try {
    const r = await fetch(`/api/scenes/${S.scene.id}/export`, {method: 'POST'}); if (!r.ok) throw new Error((await r.json()).error || r.statusText);
    const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = S.scene.id + '.png'; a.click();
    say('exported ' + S.scene.id + '.png');
  } catch (e) { fail(e); }
};
window.addEventListener('beforeunload', e => { if (S.dirty) { e.preventDefault(); e.returnValue = ''; } });

// ---- sprite editor (eraser) ---------------------------------------------------------------------
const ed = {id: null, mode: 'erase', down: false, orig: null};
const edC = $('edCanvas'), edX = edC.getContext('2d');
const loadImg = src => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = rej; i.src = src; });
async function openEditor(id) {
  let m = S.sprites.find(s => s.id === id);
  if (!m) { try { await loadAssets(); } catch (e) { fail(e); return; } m = S.sprites.find(s => s.id === id); }      // opened before the library had loaded
  if (!m) { fail(new Error('sprite not in library')); return; }
  ed.id = id; $('edName').textContent = m.name;
  try {
    const [cur, orig] = await Promise.all([loadImg(`/api/sprites/${id}/image?v=${Date.now()}`), loadImg(`/api/sprites/${id}/image?orig=1&v=${Date.now()}`).catch(() => null)]);
    edC.width = cur.naturalWidth; edC.height = cur.naturalHeight; edX.clearRect(0, 0, edC.width, edC.height); edX.drawImage(cur, 0, 0); ed.orig = orig;
    $('edRestore').disabled = !orig; $('editor').hidden = false; setMode('erase');
  } catch (e) { fail(e); }
}
function setMode(m) { ed.mode = m; $('edErase').classList.toggle('primary', m === 'erase'); $('edRestore').classList.toggle('primary', m === 'restore'); }
$('edErase').onclick = () => setMode('erase'); $('edRestore').onclick = () => setMode('restore');
function dab(x, y, r) {
  edX.save(); edX.beginPath(); edX.arc(x, y, r, 0, 7);
  if (ed.mode === 'erase') { edX.globalCompositeOperation = 'destination-out'; edX.fill(); }
  else if (ed.orig) { edX.clip(); edX.drawImage(ed.orig, 0, 0); }
  edX.restore();
}
function stroke(e) {   // dabs along the line from the previous pointer position, so fast moves leave no gaps
  const b = edC.getBoundingClientRect(), x = (e.clientX - b.left) * edC.width / b.width, y = (e.clientY - b.top) * edC.height / b.height;
  const r = $('edSize').value * edC.width / b.width / 2, p = ed.last || {x, y};
  const n = Math.max(1, Math.ceil(Math.hypot(x - p.x, y - p.y) / (r / 2)));
  for (let i = 1; i <= n; i++) dab(p.x + (x - p.x) * i / n, p.y + (y - p.y) * i / n, r);
  ed.last = {x, y};
}
edC.onpointerdown = e => { ed.down = true; ed.last = null; edC.setPointerCapture(e.pointerId); stroke(e); };
edC.onpointermove = e => { if (ed.down) stroke(e); };
edC.onpointerup = () => { ed.down = false; ed.last = null; };
$('edSave').onclick = async () => {
  const blob = await new Promise(r => edC.toBlob(r, 'image/png'));
  try { await api(`/api/sprites/${ed.id}/image`, blob, 'PUT'); S.imgs['sprites' + ed.id] = null; await loadAssets(); $('editor').hidden = true; draw(); } catch (e) { fail(e); }
};
for (const [btn, act] of [['edClean', 'clean'], ['edRecut', 'recut'], ['edOrig', 'restore']]) {
  $(btn).onclick = async () => {
    say('working…');
    try { await api(`/api/sprites/${ed.id}/${act}`, {}); S.imgs['sprites' + ed.id] = null; await loadAssets(); await openEditor(ed.id); } catch (e) { fail(e); } say('');
  };
}
$('edClose').onclick = () => { $('editor').hidden = true; };

// ---- about ----------------------------------------------------------------------------------------
async function about() {
  const [cfg, backlog] = await Promise.all([api('/api/sceneforge/config'), api('/api/backlog')]);
  $('tagline').textContent = cfg.tagline; $('role').textContent = cfg.role; $('consumes').textContent = cfg.consumes; $('consumed_by').textContent = cfg.consumed_by;
  $('routes').innerHTML = (cfg.routes || []).map(r => `<tr><td><code>${esc(r.method)} ${esc(r.path)}</code></td><td>${esc(r.desc)}</td></tr>`).join('');
  $('deps').innerHTML = (cfg.deps || []).map(d => `<li>${esc(d)}</li>`).join(''); $('risks').innerHTML = (cfg.risks || []).map(d => `<li>${esc(d)}</li>`).join('');
  $('backlog').innerHTML = backlog.map(s => `<h3>${esc(s.section)}</h3><ul>${s.items.map(i => `<li class="${i.done ? 'done' : ''}">${i.done ? '&#9745;' : '&#9744;'} ${esc(i.text)}</li>`).join('')}</ul>`).join('');
}
(async () => {
  try {
    S.opts = await api('/api/options'); fillForms();
    await loadAssets(); await loadScenes(); about();
  } catch (e) { fail(e); }
})();
