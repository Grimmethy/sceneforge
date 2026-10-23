# Observability Fix Candidates

### AC-1 · Add Console Error for Silent Exception in Split.js
Strength: Strong
Files: web/split.js
Snippet:
```
      spLS.set(SPB, {file: k.file, boxes: r.boxes});
      $('splitStatus').textContent = r.boxes.length + ' found' + (k.file ? ' in ' + k.file[0] + ': choose that image again to see the boxes' : ': choose the image again to see them');
    }
  } catch (e) { $('splitStatus').textContent = 'the earlier step is gone (' + (e.message || e) + '): start it again'; }
  spLS.del(SPJ);
})();

```

Problem:
The `catch` block in the `try...catch` structure logs a user-facing error message to the UI (`$('splitStatus').textContent = ...`) but does not log the error to any system that would make it observable to a human operator or monitoring system. Since the project has no metrics system, `console.error` is the only available observability primitive. The error is silently swallowed and then the session key is deleted unconditionally after the `try...catch` — meaning if the error is truly fatal (e.g., network failure, server error, or invalid state), the user sees a generic message but the system continues to delete state without any trace. This creates a risk that real failures go unnoticed, potentially causing state loss or confusing UX.

Solution:
Add `console.error('Silent error in split.js: ', e);` inside the `catch` block to surface the error to the console. This preserves the original behavior (UI message, session key deletion) but adds observability so that if the error is truly unexpected, it can be investigated by developers or operators. Since no metrics system exists, logging to `console.error` is the only viable fix.

Benefits:
Once fixed, any unexpected error (e.g., server down, corrupted session, race condition) will be visible in the console (in dev tools or logs if the app is run in a monitored environment), allowing developers to investigate and respond. The session key deletion continues unaltered, so user experience and state management remain unchanged — only observability is improved.

### AC-2 · PromptForge polling loop has no timeout or observability
Strength: Strong
Files: server/core/gen.py
Snippet:
```
    pid = j.get("job_id") or j.get("id")
    if not pid:
        raise RuntimeError(j.get("error") or "PromptForge did not accept the job")
    while True:
        r = json.loads(_req(PF_URL, "/api/job/" + pid))
        if r.get("status") == "done":
            break
```

Problem:
The `while True` polling loop in `generate()` (the block that calls `_req(PF_URL, "/api/job/" + pid)` and sleeps 3 s) exits only on status `"done"` (break) or `"error"`/`"failed"` (raise). If the PromptForge service returns any other status indefinitely — `"pending"`, `"queued"`, `"processing"`, or a missing/`None` status after an API-contract change — the loop polls forever with no maximum wait, no periodic log of the current status or elapsed time, and no way for the caller to distinguish "job is slow" from "job is stuck" from "network is dead." In a server context this ties up a worker thread with zero observability and no escape hatch.

Solution:
Add a wall-clock timeout (e.g. 300 s) measured from the first poll. On each iteration, if elapsed exceeds the limit, log the last-seen status and elapsed seconds via `logging.error` and raise `RuntimeError` carrying the job id and the timeout value. Additionally, emit a `logging.warning` heartbeat roughly every 30 s while the job is still in a non-terminal state, including the current status string and elapsed seconds. All primitives used (`time`, `logging`, `RuntimeError`) are already present in the file or in the Python stdlib; no new dependency is introduced.

Benefits:
A stuck or misbehaving PromptForge job now fails fast with a descriptive error the caller can catch and surface, instead of hanging a worker thread silently. Operators can see in the log exactly which job id was stuck, what status it was in, and how long it had been waiting, turning an unobservable infinite hang into a bounded, diagnosable failure.
