'use strict';
// Pure helpers for the sprite form's "Crowd set" box, kept free of DOM code so node --test can cover them (test/crowd.test.js).
// Loaded as a plain <script> in the page (attaches to window.SFCrowd) and with require() in the tests.
(function (root) {
  const MAX_VARIANTS = 8;   // the server's limit (gen.MAX_VARIANTS)

  // One sprite per line: `pose | action | expression`. Fields are trimmed; an empty field is OMITTED so it inherits the form's value;
  // blank lines (and lines that are only separators) are dropped; extra | fields are ignored; at most MAX_VARIANTS lines.
  function parseCrowd(text) {
    const out = [];
    for (const raw of String(text == null ? '' : text).split('\n')) {
      const line = raw.trim();
      if (!line) continue;
      const [pose, action, expression] = line.split('|').map(x => x.trim());
      const v = {};
      if (pose) v.pose = pose;
      if (action) v.action = action;
      if (expression) v.expression = expression;
      if (Object.keys(v).length) out.push(v);
      if (out.length >= MAX_VARIANTS) break;
    }
    return out;
  }

  // What to tell the user when a crowd set did not fully work: '' when nothing failed, else
  // '2 of 3 made, 1 failed: <first error>' (plus ', N skipped' when the job stopped early).
  function failureSummary(job) {
    if (!job || !job.failed) return '';
    const items = job.items || [];
    const count = s => items.filter(x => x.status === s).length;
    const skipped = count('skipped');
    // a job that STOPPED (or failed outright) says why it stopped; a partly failed one that finished names the first item's error
    const first = (job.status === 'error' && job.error) || (items.find(x => x.error) || {}).error || job.error || '';
    return `${count('ok')} of ${job.total} made, ${job.failed} failed${skipped ? `, ${skipped} skipped` : ''}${first ? ': ' + first : ''}`;
  }

  const api = {parseCrowd, failureSummary, MAX_VARIANTS};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.SFCrowd = api;
})(typeof window !== 'undefined' ? window : globalThis);
