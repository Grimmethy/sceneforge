# Architecture Review Candidates

### AC-1 · Sprite clean/restore logic split across HTTP layer and store
Strength: Strong
Files: server/app.py, server/core/store.py

Problem:
The `sprite_action` route in `server/app.py` manually implements "clean" and "restore" by reaching into the internal file layout that `store.py` manages (the `orig=True` flag, the `asset_path` naming convention) and then calling `cut.py` helpers directly. The business rule "what does it mean to restore a sprite" is therefore split: `app.py` knows to look for an original file, while `store.py` knows where that file lives. Meanwhile, `sprite_replace` and `sprite_action` each perform their own "save the new state" step with slightly different metadata payloads, creating a duplication that will drift if the metadata contract changes. Any refactor of `store.py`'s internal layout (renaming, moving originals, switching to a database) will break `app.py` silently or with obscure path errors, because the coupling is through string conventions rather than a method call.

Solution:
Add a `restore_asset(kind, aid)` method (and a corresponding `clean_asset` if the semantics differ) to `store.py` that encapsulates locating the original, reading it, and returning a PIL Image. Collapse the duplicated "save new state" step into a single `store.save_asset(kind, aid, image, metadata)` call. `server/app.py` then becomes a thin HTTP layer: it parses the request, calls the appropriate `store` method, and serialises the response—never touching file paths or `cut.load` for the restore/clean path.

Benefits:
`server/app.py` no longer depends on `store.py`'s internal naming or directory structure, so storage-backend changes are contained to one module. The duplicated metadata logic disappears, eliminating a class of subtle inconsistency bugs. New sprite actions can be added by extending `store.py` without touching the HTTP routes, and the HTTP layer becomes trivially testable with a mock store.

### AC-2 · app.py bypasses store abstraction to load images via cut.load
Strength: Strong
Files: server/app.py, server/core/cut.py, server/core/store.py

Problem:
The `_open` helper in `server/app.py` (used by the `scene_export` route) reads a raw file from the path returned by `store.asset_path` and decodes it with `cut.load(open(p, "rb").read())`. This means the HTTP layer must know both the file-system layout (to open the path) and the decoding function (`cut.load`). If `store.py` later adds caching, lazy loading, or a non-filesystem backend (S3, object store), `app.py` will not benefit because it has already bypassed the store's read path. The store exposes only a path string, not a decoded image, forcing every consumer to repeat the open-and-decode ritual.

Solution:
Introduce a `store.load_asset(kind, aid) -> PIL.Image` method that internally resolves the path (or fetches from a remote backend), reads the bytes, and calls `cut.load`. Remove the `_open` helper from `server/app.py`; the `scene_export` route simply calls `store.load_asset`. If `cut.load` must remain the decoder, `store.py` imports it internally, keeping the dependency in the storage layer rather than spreading it to the HTTP layer.

Benefits:
The HTTP layer is freed from file-I/O and decoding details, making it easier to swap storage backends without touching route code. Caching or streaming can be added inside `store.load_asset` transparently. The `cut.load` dependency is consolidated in one place, reducing the surface area that must be updated if the image format or decoder changes.

### AC-3 · Global gc.collect() inside a core utility called from a threaded Flask app
Strength: Worth exploring
Files: server/core/cut.py, server/app.py

Problem:
`cut_out` in `server/core/cut.py` wraps its `rembg` session teardown in a `try/finally` block that calls `gc.collect()`. Because `server/app.py` runs Flask with `threaded=True`, multiple requests can invoke `cut_out` concurrently. `gc.collect()` is a process-wide operation: it forces a full collection cycle that can pause or interfere with other threads mid-allocation, producing latency spikes that are hard to attribute. The decision to trigger a global GC is a resource-management concern that belongs to the application or runtime, not to a utility function in the core image library. This creates a hidden coupling between `cut.py`'s internal cleanup and `app.py`'s threading model.

Solution:
Remove the explicit `gc.collect()` call from `cut_out`. Rely on the `rembg` session's own context-manager or `close()` semantics to release the underlying model, and let Python's reference-counting and the interpreter's periodic automatic GC handle reclamation. If a deterministic release is truly needed for the `rembg` model, encapsulate it in a `store`-level or application-level resource manager (e.g., a context manager in `app.py`) that can coordinate collection at a safe point (between request batches) rather than inside every individual call.

Benefits:
Eliminates an unpredictable global side-effect from a per-request code path, reducing tail-latency spikes under concurrent load. `cut.py` becomes a pure image-processing utility with no assumptions about the hosting process's threading model, making it safe to reuse in scripts, tests, or single-threaded workers without dragging in GC-timing concerns.

### AC-4 · Duplicated server limit constant in client-side code
Strength: Strong
Files: web/crowd.js, test/crowd.test.js

Problem:
The `MAX_VARIANTS` limit (currently `8`) is hard-coded as a local constant in `web/crowd.js`, with a comment asserting it mirrors the server's `gen.MAX_VARIANTS`. The client-side parser depends on this local value to truncate user input before submission, and `test/crowd.test.js` independently hard-codes the same literal `8` in its assertions. Because the constant is not imported from or derived from the server module, any future change to the server's actual limit requires a manual, out-of-band update to both the client file and its test. If the server limit is raised or lowered, the client will either silently drop valid variants or forward invalid ones, and the test suite will not catch the mismatch unless someone remembers to update the literal there as well.

Solution:
Expose the server's limit through an API response header, a lightweight `/config` endpoint, or a shared build-time constant that is injected into the client bundle, so the client never carries its own copy. If the UMD/pure-function constraint makes a runtime fetch impractical, the pragmatic minimum is to extract the constant into a single shared module (e.g. `shared/limits.js`) that both `web/crowd.js` and `test/crowd.test.js` import, and add a CI assertion that the shared value equals `gen.MAX_VARIANTS` in the server package. Either approach removes the need for a human to remember a cross-boundary invariant.

Benefits:
A single source of truth (or a machine-verified sync) eliminates the silent-drift risk: changing the server limit no longer requires hunting down a second hard-coded literal and a third in a test. Future maintainers no longer need to know that an invisible coupling exists, and the test suite will fail loudly rather than pass while encoding a stale value.

### AC-5 · Add read_asset to store module
Strength: Strong
Split-Depth: 1
Files: server/core/store.py

Problem:
The HTTP layer (app.py, sprite_action) currently reaches into store.asset_path to get a file path, then does open(p, "rb").read() and os.path.isfile(p) itself. This leaks the store's on-disk layout (the .png / .orig.png naming, the directory structure) into the Flask route handler. There is no store-level function that says "give me the bytes of this asset (or its original)" and raises a domain error when the file is absent. The store already has asset_path, save_asset, get_meta, delete_asset, but no read counterpart.

Solution:
Add a module-level function read_asset(kind, aid, orig=False) to server/core/store.py, placed near the other asset functions (after save_asset or after asset_path). It should: (1) validate kind against KINDS, raising StoreError on mismatch; (2) call the existing asset_path(kind, aid, orig=orig) to resolve the path; (3) check os.path.isfile on that path and raise StoreError with a clear message (e.g. "no original file for <aid>" when orig=True, "no asset file for <aid>" otherwise) if the file is missing; (4) open the file in binary mode and return the bytes. No PIL, no cut import — the store stays a pure file/metadata layer. Add a one-line docstring stating the contract (returns bytes, raises StoreError if absent).

Benefits:
The store gains a symmetric read counterpart to its existing save_asset / get_meta / delete_asset. Any future caller (a new route, a background job, a test) can fetch asset bytes without knowing the .orig.png suffix convention or the directory layout. The function is small, pure, and testable with a temp directory.

### AC-6 · Refactor sprite_action to use store.read_asset
Strength: Strong
Split-Depth: 1
Files: server/app.py
Depends-On: AC-5

Problem:
The sprite_action route handler currently does: cur, orig = store.asset_path("sprites", aid), store.asset_path("sprites", aid, orig=True) and then open(cur, "rb").read() / open(orig, "rb").read() / os.path.isfile(orig) inline. This couples the HTTP layer to the store's path-resolution internals. The store now (after the read_asset addition) offers a single call that returns the file bytes or raises StoreError, which the route can catch for the 409 "no original" case.

Solution:
In the sprite_action handler, replace the two store.asset_path calls and the three open(...).read() / os.path.isfile(...) expressions with store.read_asset calls: (a) "clean" branch: out = cut.keep_main_figure(cut.load(store.read_asset("sprites", aid))); (b) "restore" branch: wrap store.read_asset("sprites", aid, orig=True) in try/except store.StoreError, returning jsonify({"error": "no original kept for this sprite"}), 409 on failure, otherwise out = cut.load(data); (c) "recut" branch: try store.read_asset("sprites", aid, orig=True), fall back to store.read_asset("sprites", aid) on StoreError, then out = cut.cut_out(cut.load(data)). Remove the now-unused cur, orig = ... assignment line. Do not change the save_asset call, the get_meta existence check at the top, the 404 for unknown action, or any other route. The existing @app.errorhandler(store.StoreError) already maps uncaught StoreError to a 400 JSON response, which is acceptable for the "clean" and "recut" fallback paths (the file should exist since get_meta passed).

Benefits:
The route handler no longer imports or calls os.path.isfile, open, or store.asset_path for the read path — all file-location knowledge stays in the store. The diff is confined to the body of one function. The 409 semantic for "no original" is preserved. No other route or module is touched.

### AC-7 · Add `load_asset(kind, aid)` to server/core/store.py on top of `read_asset`
Strength: Strong
Split-Depth: 1
Files: server/core/store.py
Depends-On: AC-5 of the arch-review-ac-1 candidate set (adds `store.read_asset(kind, aid, orig=False)`, which returns the raw bytes and raises StoreError when the file is missing)

Problem:
The HTTP layer (server/app.py) combines three concerns in its `_open` helper: resolving an asset path, reading its bytes, and decoding them with `cut.load`. The storage module should own "give me this asset as a decoded image". `store.read_asset` (added by the arch-review-ac-1 candidate AC-5) already owns the first two steps, so a second loader that re-implements path resolution and file reading would duplicate it. `server/core/cut.py` imports `store` at module level, so store.py cannot import `cut` at the top (circular import); a function-body import is needed.

Solution:
Add `load_asset(kind, aid)` after `read_asset` in server/core/store.py: call `read_asset(kind, aid)`; if it raises StoreError because the file is absent return None (the contract `cut.composite`'s layer callables rely on to skip a missing layer; a StoreError for an unknown kind must still propagate); otherwise `from . import cut` inside the function and return `cut.load(data)`. Do not re-implement `asset_path` or open the file here. Add tests in test/ (unittest, same preamble as test/test_variants.py): decoded image for an existing asset, None for a missing one, StoreError for an unknown kind.

Benefits:
One read path (`read_asset`) and one decode step; callers get a decoded asset with a single call and the missing-layer behaviour is unchanged.

### AC-8 · Replace `_open` in scene_export with `store.load_asset` and remove `_open`
Strength: Strong
Split-Depth: 1
Files: server/app.py
Depends-On: AC-7

Problem:
`scene_export` calls `cut.composite(s, _open("backgrounds"), _open("sprites"))`, where `_open(kind)` (server/app.py, about line 396) is a closure that resolves the asset path, checks it exists, reads the bytes and decodes with `cut.load`. That duplicates what `store.load_asset` (AC-7, built on `store.read_asset`) provides. `_open` is used only by `scene_export`. The `cut` import in app.py must stay: `_body_image`, `asset_upload`, `sprite_action` and `cut.composite` still use it.

Solution:
In `scene_export` pass `lambda aid: store.load_asset("backgrounds", aid)` and `lambda aid: store.load_asset("sprites", aid)` to `cut.composite` and delete the `_open` function. Change nothing else in app.py. Run the sceneforge suite (`.venv/bin/python -m unittest discover -s test`) and confirm the scene-export test still composites with a missing layer skipped.

Benefits:
The export path no longer repeats the resolve/read/decode pattern and `_open` disappears.

**Behavior verification (AC-8):** Compared `_open` and `store.load_asset` implementations:
- Both return `None` for missing assets (via `os.path.isfile` check in `_open`, via `AssetMissing` catch in `load_asset`)
- Both decode through `cut.load`
- Both raise on malformed bytes (no special handling for corrupt files)
- The behavior is identical for all three cases: missing asset, valid asset, malformed asset

### AC-9 · Extract sprite_action business logic into a dedicated step helper
Strength: Strong
Files: server/app.py

Problem:
The `/api/sprites/<aid>/<action>` route handler inlines the full business logic for the `clean`, `restore`, and `recut` operations—reading the asset file, invoking the `cut` module, and writing the result back—directly in the routing layer. This duplicates the file-I/O and state-management pattern that the sibling `detect` and `split` routes already delegate to `_detect_step` and `_split_step` helpers. The inconsistency makes the `sprite_action` route harder to read (the handler mixes HTTP concerns with domain logic) and blocks straightforward adoption of the `?async=1` background-job pattern that the other heavy operations already support, because the work is not encapsulated in a callable step function that a job runner can invoke.

Solution:
Introduce a `_sprite_action_step(aid, action)` helper (or per-action helpers `_clean_step`, `_restore_step`, `_recut_step`) in `server/app.py` that contains the file read, `cut`-module call, and asset save. The route handler then reduces to argument validation, calling the step helper, and returning the JSON response—mirroring the existing `_detect_step` / `_split_step` pattern. The step helper is the unit a future async-job runner would enqueue, so no further refactoring is needed to add `?async=1` support.

Benefits:
The routing layer becomes uniformly thin across all sprite operations, making the codebase easier to navigate and reason about. Adding the `?async=1` background-job path later is a one-line change in the route (check the query param, enqueue the step helper) rather than a restructure of inline logic. The step helper also gives the job runner a single, well-defined callable to invoke, retry, or log against—concerns that are awkward to attach to a multi-line block buried inside a Flask route.

### AC-10 · Route scene_export through a store-level save method
Strength: Worth exploring
Files: server/app.py

Problem:
The `scene_export` route constructs the export path by reaching into the `store` module's internal layout—`os.path.join(store.DATA, "exports")`—and then writes the PNG directly before passing the path to `send_file`. This couples the `app` layer to a specific attribute name (`DATA`) and a specific sub-directory convention (`"exports"`) that belong to the `store` module's implementation. If the store migrates to a different persistence backend, renames its data directory, or relocates exports, the `app` layer breaks with a `FileNotFoundError` at runtime, even though the store's public API has not changed.

Solution:
Add a `store.save_export(scene_id, image_bytes) -> str` method that encapsulates the directory resolution, ensures the target directory exists, writes the PNG file, and returns the filesystem path. The `scene_export` route then calls that single method to obtain the path and passes it to `send_file(path, mimetype="image/png", ...)` exactly as it does today, so the response remains a direct binary image download for all existing clients (including the iframe-embedded dashboard). All direct references to `store.DATA` are removed from the routing layer.

Benefits:
The `app` layer depends only on the store's public contract, not its internal directory layout, so storage-strategy changes (database-backed assets, cloud storage, a different folder tree) are contained within the `store` module. The route handler becomes shorter and its intent clearer. It also makes it trivial to add export-path validation, size limits, or audit logging in one place inside the store rather than scattering that logic across every route that writes files.

### AC-11 · Create shared/limits.js as the single source of truth for MAX_VARIANTS
Strength: Strong
Split-Depth: 1
Files: shared/limits.js

Problem:
Both web/crowd.js and test/crowd.test.js independently hard-code the variant-limit constant (a local `const MAX_VARIANTS = 8` in the IIFE, and a bare literal `8` in the test assertion `assert.equal(parseCrowd(ten).length, 8)`). There is no shared module that both can import, so if the server's limit ever changes, two (or more) client-side copies must be found and updated by hand. The project's existing convention is UMD-style IIFE files that attach to a global in the browser and export via `module.exports` in Node (see web/crowd.js).

Solution:
Create a new file `shared/limits.js` using the same UMD IIFE pattern as `web/crowd.js`. The file defines `const MAX_VARIANTS = 8;` and exports it as `{MAX_VARIANTS}` via `module.exports` in Node, or attaches it as `root.SFLimits = {MAX_VARIANTS}` in the browser. The file is dependency-free (no imports) so it can be loaded as a plain `<script>` tag before `web/crowd.js` in the page, and `require`d by both `web/crowd.js` and the test runner.

Benefits:
Establishes a single, named source of truth for the variant limit that both the client bundle and the test suite can import, eliminating the duplicated literal and making future limit changes a one-line edit in one file.

### AC-12 · Source MAX_VARIANTS in web/crowd.js from shared/limits.js
Strength: Strong
Split-Depth: 1
Files: web/crowd.js
Depends-On: AC-11

Problem:
`web/crowd.js` currently declares `const MAX_VARIANTS = 8;   // the server's limit (gen.MAX_VARIANTS)` as a local inside its IIFE. This is a duplicated copy of the value that now lives in `shared/limits.js` (created by the preceding candidate). The file must be updated to read the constant from the shared module instead of defining it locally, so that the single source of truth is actually used by the production code path.

Solution:
Inside the IIFE in `web/crowd.js`, replace the line `const MAX_VARIANTS = 8;   // the server's limit (gen.MAX_VARIANTS)` with a conditional read: `const MAX_VARIANTS = (typeof require === 'function') ? require('../shared/limits.js').MAX_VARIANTS : root.SFLimits.MAX_VARIANTS;`. In Node (tests, SSR) the `require` branch resolves the shared module; in the browser the `root.SFLimits` global is set by loading `shared/limits.js` as a `<script>` before `web/crowd.js`. All existing use-sites (`if (out.length >= MAX_VARIANTS) break;` and the `api` export) remain unchanged because the binding name is the same.

Benefits:
The production client code now reads the limit from the shared module rather than a local literal, so a single edit to `shared/limits.js` propagates to the browser bundle, the Node test environment, and any future consumer without touching `web/crowd.js` again.

### AC-13 · Import MAX_VARIANTS from shared/limits.js in test/crowd.test.js and replace the bare literal
Strength: Strong
Split-Depth: 1
Files: test/crowd.test.js
Depends-On: AC-11

Problem:
`test/crowd.test.js` currently destructures `MAX_VARIANTS` from `require('../web/crowd.js')` and also hard-codes the literal `8` in the assertion `assert.equal(parseCrowd(ten).length, 8)`. The test should assert against the shared constant directly (from `shared/limits.js`) rather than through the re-export in `web/crowd.js`, and the bare `8` should be replaced with the imported constant so the test cannot silently encode a stale value.

Solution:
In `test/crowd.test.js`: (1) Change the existing import line from `const {parseCrowd, failureSummary, MAX_VARIANTS} = require('../web/crowd.js');` to `const {parseCrowd, failureSummary} = require('../web/crowd.js');`. (2) Add a new line `const {MAX_VARIANTS} = require('../shared/limits.js');` immediately after. (3) In the test `'parseCrowd: capped at 8 lines (the server limit) and extra | fields are ignored'`, change `assert.equal(parseCrowd(ten).length, 8);` to `assert.equal(parseCrowd(ten).length, MAX_VARIANTS);`. The existing `assert.equal(MAX_VARIANTS, 8);` line is retained as a regression guard on the shared module's value.

Benefits:
The test now validates against the shared constant directly, and the bare literal `8` is eliminated from the assertion. If the limit ever changes in `shared/limits.js`, the test automatically tracks the new value instead of failing on a stale hard-coded number.

### AC-14 · `asset_image` route resolves asset file paths outside the store's public API
Strength: Strong
Files: server/app.py

Problem:
The `asset_image` handler (`@app.route("/api/<kind>/<aid>/image")`) calls `store.asset_path(kind, aid, orig=...)` and then independently checks `os.path.isfile(p)` before passing the result to `send_file(p, ...)`. This is the same "reach into the store's internal layout and do your own existence check" pattern that AC-10 identifies for the `scene_export` write path, but it lives in the *read* path. The store already exposes `store.get_meta`, `store.list_assets`, and `store.save_asset`; the fact that the app layer must know that `asset_path` returns a real filesystem path and must validate it with `os.path.isfile` means the routing layer is coupled to the store's on-disk representation. If the store's `asset_path` semantics change (e.g., it starts returning a URI, a lazy handle, or a path that is valid only after a `get_meta` call), this route breaks at runtime with a `FileNotFoundError` or `send_file` failure even though the store's public contract is unchanged. The `orig=...` query-flag branching also encodes a store-internal naming convention (original vs. processed) directly in the route handler.

Solution:
Add a store-level read accessor such as `store.read_asset(kind, aid, orig=False) -> bytes | None` (or `store.asset_bytes`) that encapsulates path resolution, the original/processed selection, and the existence check. The route handler then becomes: call the accessor, return 404 if `None`, else `send_file(io.BytesIO(data), mimetype="image/png")`. This removes `store.asset_path`, `os.path.isfile`, and the `orig` flag-handling from the routing layer, making the app depend only on the store's public contract and keeping all file-location knowledge inside `store`.

Benefits:
The read path and the write path (`asset_upload`, `sprite_replace`, `_sprite_action_step`) become symmetric — both go through the store's public API rather than the app hand-rolling path resolution and existence logic. Storage-strategy changes (cloud-backed assets, a different folder tree, a `DATA` rename) are contained entirely within `store`. The route handler shrinks and its intent (serve an asset image or 404) is explicit, reducing the surface area that must be updated when the store's internal layout evolves.

### AC-15 · Decouple the pure compositor in cut.py from the store module
Strength: Worth exploring
Files: server/core/cut.py

Problem:
`cut_out_many` imports `store` only to read `store.ROOT` and set `U2NET_HOME` for the rembg model. Everything else in `cut.py` (`composite`, `cover`, `crop_to_content`, `monochrome`) is pure PIL and receives its assets through callbacks such as `load_bg` and `load_sprite`. Because of the module-level `from . import banner, store`, importing the compositor still pulls in the persistence layer. This is a coupling and locality issue, not a bug.

Solution:
Have the caller pass the model directory into `cut_out_many`, or move the rembg configuration into a small wrapper that owns `U2NET_HOME`. Then `cut.py` no longer needs to import `store`, and the pure image functions stay independent of persistence.

Benefits:
The compositor can be imported and tested without the storage layer. The storage-agnostic design of `composite` becomes true at the module level, and the only place that knows about the model location is the rembg step.

### AC-16 · Extract per-layer placement and effects from composite's loop
Strength: Worth exploring
Files: server/core/cut.py

Problem:
`composite` does all per-layer work inline in one long loop body: sizing, flip, tint, opacity, rotation pivot math, shadow anchoring and pasting. These steps share mutable `x`, `y` and `spr`. The rotation branch overwrites `x` and `y` after the unrotated values were computed, and the shadow width has to be captured "before any tilt", which only a comment guards. The docstring says this arithmetic is mirrored by `web/app.js`, but the placement math can't be tested or compared without rendering a full scene. I haven't seen `web/app.js`, so the mirroring claim rests on the docstring alone.

Solution:
Extract a function that renders one layer and returns its sprite, paste position and shadow anchor. `composite` would then handle only layer ordering, the backdrop and the banner passes. Unit tests can target the extracted function directly with small synthetic sprites.

Benefits:
The rules mirrored by the browser version live in one named, testable place, so drift between server and client is easier to spot. The ordering dependency between tilt and shadow width becomes explicit in the function's return values instead of relying on a comment, and `composite` becomes shorter and easier to read.

### AC-17 · Extract layer placement math from `composite`
Strength: Worth exploring
Files: server/core/cut.py

Problem:
`composite` in `server/core/cut.py` is one long function. It computes each layer's size, flip, tint, opacity, rotation pivot, anchor position and shadow inline in a single loop body. The anchor `(x, y)` is computed once and then overwritten inside the `if rot:` branch. `shadow_w` has to be captured before the rotation, and a comment warns about this ordering. The docstring says the arithmetic is mirrored by `web/app.js`. The placement rules (feet at x/y, h as a fraction of the frame, rotation about the bottom centre) are therefore a contract with the browser preview, but that contract has no separate home. It can only be checked by rendering images.

Solution:
Extract a small placement step, for example `place_layer(ly, sprite_size, W, H)`, that returns the sprite size, anchor and shadow geometry. Keep it separate from the pixel operations (flip, tint, opacity, paste). `composite` would call it per layer and then do the rendering with the values it returns. The rotation and pivot math would live in one place, and the order-dependent variables would no longer be needed. The change stays within `server/core/cut.py`; `web/app.js` is not edited. It is only the reference the extracted function's tests would be checked against, and its contents were not seen here, so that comparison relies on the `composite` docstring.

Benefits:
The placement rules can be reviewed and tested against the documented behaviour of `web/app.js` without rendering images. The ordering hazard around `shadow_w` and the overwritten anchor disappears. `composite` shrinks to the rendering steps, so changes to either the layout rules or the pixel operations are easier to make safely.

### AC-18 · Remove the no-op flag from `keep_main_figure`
Strength: Worth exploring
Files: server/core/cut.py, plus the module that defines `split.keep_owned` (the caller passing `keep_owned_blobs=True`; its path was not provided)

Problem:
`keep_main_figure(..., keep_owned_blobs=True)` has a flag that turns the whole function into a no-op. The flag exists only so a caller that has already done its own blob cleanup (`split.keep_owned`) can still call this function. The docstring ties the parameter to another module's behaviour. The interface is shallow: that caller must know about the flag and pass it just to cancel the function, and the function has two unrelated behaviours.

Solution:
First find every call site that passes `keep_owned_blobs=True`; only `split.keep_owned` is known from the docstring, and the caller's code was not seen. Change each such caller to skip the `keep_main_figure` call. Then drop the `keep_owned_blobs` parameter so the function has a single behaviour: keep the main figure. The edit therefore lands in the caller's module as well as in `server/core/cut.py`.

Benefits:
The interface gets smaller and the docstring no longer needs to refer to another module's behaviour. Callers no longer have to know a cancelling flag exists. The function's behaviour is easier to understand and test, because there is one path instead of two.

NOTE: The AC-002 rating was lowered from Strong to Worth exploring because the caller's code was not seen. The flagged file-list problems were applied.
