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
