# Performance Fix Candidates

### AC-1 · Parallelize Sprite Uploads to Reduce Latency
Strength: Strong
Files: web/split.js
Snippet:
```
  $('splitSave').disabled = true; $('splitSaveStatus').textContent = 'saving…';
  try {
    const ids = [];
    for (const i of keep) {
      const name = document.querySelector(`.spName[data-i="${i}"]`).value.trim() || SP.preview[i].name;
      ids.push((await api(`/api/sprites/upload?name=${encodeURIComponent(name)}`, await (await fetch(SP.preview[i].png)).blob())).id);
    }
```

Problem:  
The current loop sequentially uploads each sprite in `keep`, fetching a PNG blob and posting it to `/api/sprites/upload` one at a time. With 10s to 100s of items, this creates a worst-case latency that scales linearly with the number of uploads — effectively serializing independent, I/O-bound network operations. This is a clear performance bottleneck, especially on slower networks or under heavy server load, because each step must wait for the prior one to complete.

Solution:  
Replace the for-loop with `Promise.all` to run all uploads concurrently. Map each index in `keep` to a promise that fetches the blob and uploads it, then collect the returned IDs into the `ids` array. This eliminates the sequential dependency and reduces total latency to near-constant time (limited only by server-side concurrency or network bandwidth).

Benefits:  
Total upload time drops from O(n) to O(1) for network I/O, dramatically improving user experience for large sprite sets. The fix uses only existing primitives (`fetch`, `await`, `Promise.all`, `map`) and requires no new dependencies or infrastructure changes.

### AC-2 · False Positive: Polling Loop Misidentified as Parallelization Opportunity
Strength: Strong
Snippet:
```
  const t = setTimeout(done, ms); document.addEventListener('visibilitychange', onVis);
});
async function spWait(jid, label, onTick) {
  for (;;) {
    let j;
    try { j = await api('/api/work/' + jid); }
    catch (e) {
```

**Verdict: FALSE POSITIVE**

The flagged loop is a polling loop (`spWait`) that repeatedly calls `api('/api/work/' + jid)` to check whether a single job has completed. Each iteration *must* wait for the previous response before issuing the next request, because:

1. **The loop condition depends on the previous result.** The loop is `for (;;)` — it continues only as long as the API response indicates the job is still in progress. You can't parallelize this; `Promise.all` would fire all N requests simultaneously, all querying the same job state, and you'd have no way to know which (if any) response indicated completion.

2. **This is a single-resource poll, not fan-out.** The loop iterates over time, not over independent items. There's one `jid` being polled, not N independent jobs. Sequential await is the correct pattern for polling.

3. **The surrounding code (setTimeout + visibilitychange handler) confirms this is a wait/poll function.** It's designed to back off and retry until the job finishes — a fundamentally serial pattern.

**What the scanner got wrong:** It assumed "await in a loop" = "could be `Promise.all`". This rule is a heuristic that doesn't distinguish between polling loops (serial by necessity) and fan-out loops (parallelizable). This is the former.

**No fix needed.**
