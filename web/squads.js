// Squads view: pick member sprites with a count each, compose one group image on the server (POST /api/squads/compose) and show it.
(() => {
  const $ = id => document.getElementById(id);
  const counts = {};
  async function load() {
    const sprites = await fetch('/api/sprites').then(r => r.json()).catch(() => []);
    $('sqPick').innerHTML = '';
    sprites.forEach(sp => {
      const card = document.createElement('div'); card.className = 'card';
      const img = document.createElement('img'); img.src = `/api/sprites/${sp.id}/image`; img.style.cssText = 'height:80px;max-width:100%';
      const name = document.createElement('div'); name.className = 'muted'; name.textContent = sp.name || sp.id;
      const n = document.createElement('input'); n.type = 'number'; n.min = 0; n.max = 8; n.value = counts[sp.id] || 0; n.style.width = '60px'; n.title = 'how many of this sprite';
      n.onchange = () => { counts[sp.id] = Math.max(0, Math.min(8, parseInt(n.value || '0', 10))); };
      card.append(img, name, n); $('sqPick').append(card);
    });
  }
  async function compose() {
    const members = Object.entries(counts).filter(([, c]) => c > 0).map(([id, c]) => ({ sprite: id, count: c }));
    if (members.length < 2 || members.length > 6) { $('sqStatus').textContent = 'Pick 2 to 6 sprites (count above 0).'; return; }
    const body = { members, layout: $('sqLayout').value, border_px: parseInt($('sqBorder').value || '0', 10), spacing: parseFloat($('sqSpacing').value || '0.08'), overlap: parseFloat($('sqOverlap').value || '0') };
    if ($('sqSize').value) body.size = parseInt($('sqSize').value, 10);
    $('sqStatus').textContent = 'Composing…';
    const r = await fetch('/api/squads/compose', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const j = await r.json();
    if (!r.ok) { $('sqStatus').textContent = j.error || 'failed'; return; }
    $('sqStatus').textContent = `Saved ${j.id} (${j.layout.width}×${j.layout.height})`;
    $('sqOut').innerHTML = `<div style="background:repeating-conic-gradient(#ccc 0 25%,#fff 0 50%) 0 0/20px 20px;display:inline-block"><img src="${j.image}?t=${Date.now()}" style="max-width:100%"></div>
      <div style="margin-top:6px"><a href="${j.image}" download="${j.id}.png">Download transparent</a> · <a href="${j.white}" download="${j.id}_white.png">Download on white</a> · <a href="${j.layout_url}" target="_blank">Layout (JSON)</a></div>`;
  }
  $('sqGo').onclick = compose;
  document.querySelector('nav button[data-view="squads"]').addEventListener('click', load);
})();
