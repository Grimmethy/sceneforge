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
