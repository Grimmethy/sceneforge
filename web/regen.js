// Regenerate: redraw the sprite open in the editor as a whole, with itself as the reference (PromptForge img2img).
// It works on the SAVED sprite, shows a preview, and only "Save as new sprite" keeps anything (linked to the original).
'use strict';
(() => {
  let job = null;
  const box = $('edRegenBox');
  const showOut = on => { $('rgOut').hidden = !on; $('rgOut').style.display = on ? 'flex' : 'none'; };
  $('rgDenoise').oninput = () => { $('rgDnVal').textContent = (+$('rgDenoise').value).toFixed(2); };
  // A suggestion takes minutes (it runs through Agent Manager), so its CharacterForge request id is kept in localStorage per
  // sprite: closing the editor, locking the phone or reloading no longer orphans it; reopening the panel picks it back up.
  const KEEP_MS = 24 * 3600 * 1000;
  const stash = {
    get(id) { try { const v = JSON.parse(localStorage.getItem('sf-suggest-' + id)); return v && Date.now() - v.at < KEEP_MS ? v : null; } catch (e) { return null; } },
    set(id, v) { try { localStorage.setItem('sf-suggest-' + id, JSON.stringify(v)); } catch (e) { /* storage blocked: it still works for this visit */ } },
    remove(id) { try { localStorage.removeItem('sf-suggest-' + id); } catch (e) { /* storage blocked */ } },
  };
  // True once the suggestion for this sprite has finished and its record is still stored (not yet applied or failed).
  function suggestionReady(spriteId) { const r = stash.get(spriteId); return !!(r && r.complete); }
  window.suggestionReady = suggestionReady;
  let watching = 0;                                   // token: a newer watch (or another sprite) cancels an older loop
  const minutes = ms => ms < 90000 ? Math.max(1, Math.round(ms / 1000)) + ' s' : Math.round(ms / 60000) + ' min';
  async function watchSuggest(spriteId, reqId, startedAt, resumed) {
    const mine = ++watching, info = $('rgSuggestInfo'); $('rgSuggest').disabled = true;
    let lastStatus = '', lastSt = null, hinted = false;
    const ageLabel = ms => ms < 60000 ? '<1 min' : Math.floor(ms / 60000) + ' min';
    // One-shot hint: a single setTimeout armed when the wait starts. Cleared in finally (done, error, cancel) and on any progress. Never re-armed, no polling timer.
    let hintTimer = setTimeout(() => { hintTimer = null; hinted = true; paint(); }, 30000);
    const stopHint = () => { if (hintTimer) clearTimeout(hintTimer); hintTimer = null; };
    // Renders from the last status. The age is recomputed only when this runs (each status poll or the hint timer), so it can be stale in between.
    const paint = () => {
      if (!lastSt) return;
      const base = lastSt.status === 'writing' ? 'It has described the sprite; writing the prompt' : 'CharacterForge request: waiting for Agent Manager, ' + ageLabel(Date.now() - startedAt);
      info.textContent = base + (hinted ? '. No progress for 30 s. Check that the Agent Manager pipeline is running and that its task sources are enabled. It may also be busy with other work.' : '…');
    };
    try {
      // poll-ok: one status poll per pending suggestion, sleep(5000) between polls; exits on done, error or superseded.
      // Sequential by design: each poll depends on the previous status, so concurrent fan-out does not apply. No timer runs when nothing is pending.
      for (;;) {
        if (mine !== watching || ed.id !== spriteId) return;          // another sprite or a newer suggestion took over; the stash keeps this one
        const st = await api('/api/suggest/' + reqId);
        if (st.status === 'error') { stash.remove(spriteId); throw new Error(st.error || 'failed'); }
        if (st.status === 'done') {
          const p = st.proposal;
          if (!$('rgPrompt').value.trim() || !resumed) { $('rgPrompt').value = p.prompt; $('rgNeg').value = p.negative || ''; }
          stash.set(spriteId, {id: reqId, at: startedAt, complete: true});
          info.textContent = (resumed ? 'Earlier suggestion: ' : '') + (p.match ? `Looks like ${p.name} (${Math.round(p.confidence * 100)}%): ` : 'No existing character matches. ') + (p.reason || '') + (p.outfit ? ` Outfit: ${p.outfit}.` : '');
          if (st.description) { $('rgSawText').textContent = st.description; $('rgSaw').hidden = false; }
          return;
        }
        if (lastStatus !== '' && st.status !== lastStatus) { stopHint(); hinted = false; }   // progress: the hint is withdrawn and not re-armed
        lastStatus = st.status; lastSt = st;
        paint();
        if (st.description) { $('rgSawText').textContent = st.description; $('rgSaw').hidden = false; }   // the description shows up as soon as step 1 is done
        await sleep(5000);
      }
    } catch (e) { if (mine === watching) info.textContent = 'suggest failed: ' + (e.message || e); }
    finally { stopHint(); if (mine === watching) $('rgSuggest').disabled = false; }
  }
  $('edRegen').onclick = () => {
    box.hidden = !box.hidden;
    if (box.hidden) return;
    const m = S.sprites.find(s => s.id === ed.id) || {};
    if (!$('rgPrompt').value) $('rgPrompt').value = m.prompt || (m.params && m.params.character) || '';
    showOut(false); $('rgStatus').textContent = ''; job = null;
    $('rgSrc').src = `/api/sprites/${ed.id}/image?v=${Date.now()}`;    // the picture the suggestion is about, next to what it says
    $('rgSaw').hidden = true; $('rgSuggestInfo').textContent = '';
    const k = stash.get(ed.id);
    if (k) watchSuggest(ed.id, k.id, k.at, true);                       // pick up a suggestion started earlier
    box.scrollIntoView({behavior: 'smooth', block: 'start'});
  };
  // Suggest: CharacterForge -> Agent Manager (vision model describes the sprite, writer model writes the prompt and matches a
  // character). Slow, so it only fills the prompt box; nothing runs until Regenerate is pressed.
  $('rgSuggest').onclick = async () => {
    const info = $('rgSuggestInfo'); $('rgSuggest').disabled = true; info.textContent = 'sending to CharacterForge…'; $('rgSaw').hidden = true;
    try {
      const {id} = await api(`/api/sprites/${ed.id}/suggest`, {hint: ''});
      const at = Date.now(); stash.set(ed.id, {id, at});
      await watchSuggest(ed.id, id, at, false);
    } catch (e) { info.textContent = 'suggest failed: ' + (e.message || e); $('rgSuggest').disabled = false; }
  };
  $('rgGo').onclick = async () => {
    $('rgGo').disabled = true; showOut(false); job = null;
    try {
      const {job_id} = await api(`/api/sprites/${ed.id}/regenerate`, {prompt: $('rgPrompt').value, negative: $('rgNeg').value, denoise: +$('rgDenoise').value, pose: $('rgPose').checked});
      if (!job_id) throw new Error('regenerate did not return a job id');
      for (;;) {
        const j = await api('/api/jobs/' + job_id);
        $('rgStatus').textContent = j.status === 'running' ? j.stage + '…' : '';
        if (j.status === 'error') throw new Error(j.error + ' (PromptForge and ComfyUI must be running.)');
        if (j.status === 'done') { job = j; break; }
        await sleep(3000);
      }
      $('rgImg').src = `/api/regenerate/${job.id}/image?v=${Date.now()}`;
      const m = S.sprites.find(s => s.id === ed.id) || {};
      $('rgName').value = (m.name || 'sprite') + ' (regenerated)';
      showOut(true); $('rgStatus').textContent = job.w + '×' + job.h;
    } catch (e) { $('rgStatus').textContent = 'failed: ' + (e.message || e); } finally { $('rgGo').disabled = false; }
  };
  $('rgSave').onclick = async () => {
    if (!job) return;
    try {
      const m = await api(`/api/regenerate/${job.id}/save`, {name: $('rgName').value});
      stash.remove(ed.id); await loadAssets(); showOut(false); job = null; $('rgStatus').textContent = 'saved as "' + m.name + '"';
    } catch (e) { $('rgStatus').textContent = 'save failed: ' + (e.message || e); }
  };
  $('rgDiscard').onclick = () => { showOut(false); job = null; $('rgStatus').textContent = ''; };
  // Each sprite starts with a closed, empty panel: nothing typed or suggested for the previous sprite may leak into the next one.
  const openEd = openEditor;
  openEditor = async id => {
    await openEd(id);
    watching++; box.hidden = true; showOut(false); job = null;
    for (const f of ['rgPrompt', 'rgNeg']) $(f).value = '';
    $('rgSuggestInfo').textContent = ''; $('rgStatus').textContent = ''; $('rgSaw').hidden = true; $('rgSuggest').disabled = false;
    const k = stash.get(id);
    if (k && !k.complete) watchSuggest(id, k.id, k.at, true);
  };
})();
