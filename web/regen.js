// Regenerate: redraw the sprite open in the editor as a whole, with itself as the reference (PromptForge img2img).
// It works on the SAVED sprite, shows a preview, and only "Save as new sprite" keeps anything (linked to the original).
'use strict';
(() => {
  let job = null;
  const box = $('edRegenBox');
  const showOut = on => { $('rgOut').hidden = !on; $('rgOut').style.display = on ? 'flex' : 'none'; };
  $('rgDenoise').oninput = () => { $('rgDnVal').textContent = (+$('rgDenoise').value).toFixed(2); };
  $('edRegen').onclick = () => {
    box.hidden = !box.hidden;
    if (box.hidden) return;
    const m = S.sprites.find(s => s.id === ed.id) || {};
    if (!$('rgPrompt').value) $('rgPrompt').value = m.prompt || (m.params && m.params.character) || '';
    showOut(false); $('rgStatus').textContent = ''; job = null;
  };
  let suggestNeg = '';
  // Suggest: CharacterForge -> Agent Manager (vision model describes the sprite, writer model writes the prompt and matches a
  // character). Slow (model swaps), so it only fills the prompt box; nothing runs until Regenerate is pressed.
  $('rgSuggest').onclick = async () => {
    const info = $('rgSuggestInfo'); $('rgSuggest').disabled = true; info.textContent = 'sending to CharacterForge…';
    try {
      const {id} = await api(`/api/sprites/${ed.id}/suggest`, {hint: ''});
      for (;;) {
        const st = await api('/api/suggest/' + id);
        if (st.status === 'error') throw new Error(st.error || 'failed');
        if (st.status === 'done') {
          const p = st.proposal; suggestNeg = p.negative || '';
          $('rgPrompt').value = p.prompt;
          info.textContent = (p.match ? `Looks like ${p.name} (${Math.round(p.confidence * 100)}%): ` : 'No existing character matches. ') + (p.reason || '') + (p.outfit ? ` Outfit: ${p.outfit}.` : '');
          return;
        }
        info.textContent = st.status === 'writing' ? 'described; writing the prompt (Agent Manager)…' : 'Agent Manager is looking at the sprite…';
        await sleep(5000);
      }
    } catch (e) { info.textContent = 'suggest failed: ' + (e.message || e); } finally { $('rgSuggest').disabled = false; }
  };
  $('rgGo').onclick = async () => {
    $('rgGo').disabled = true; showOut(false); job = null;
    try {
      const {job_id} = await api(`/api/sprites/${ed.id}/regenerate`, {prompt: $('rgPrompt').value, negative: suggestNeg, denoise: +$('rgDenoise').value, pose: $('rgPose').checked});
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
      await loadAssets(); showOut(false); job = null; $('rgStatus').textContent = 'saved as "' + m.name + '"';
    } catch (e) { $('rgStatus').textContent = 'save failed: ' + (e.message || e); }
  };
  $('rgDiscard').onclick = () => { showOut(false); job = null; $('rgStatus').textContent = ''; };
})();
