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

### AC-7 · Add `load_asset(kind, aid)` to server/core/store.py
Strength: Strong
Split-Depth: 1
Files: server/core/store.py

Problem:
The HTTP layer (server/app.py) currently combines three concerns in its `_open` helper: resolving an asset's filesystem path (a store concern), reading the raw bytes (I/O), and decoding them into a PIL.Image via `cut.load` (a decoding concern). This means the storage abstraction is bypassed — callers must know the path layout, the file-extension convention, and the decoding step. A natural home for 'give me this asset as a decoded image' is the store module, which already owns `asset_path` and the directory structure. However, `server/core/cut.py` already imports `from . import store` at module level, so a top-level `from . import cut` in store.py would create a circular import. The function must therefore use a lazy (function-body) import of `cut`.

Solution:
Add a module-level function `load_asset(kind, aid)` to server/core/store.py, placed near `asset_path` (after it, before `list_assets`). The function: (1) calls `asset_path(kind, aid)` to get the path; (2) checks `os.path.isfile(p)` and returns `None` if the file is absent (matching the existing `_open` contract that `cut.composite` relies on to skip missing layers); (3) reads the file bytes with `open(p, 'rb').read()`; (4) performs a lazy `from . import cut` inside the function body to avoid the circular dependency with cut.py; (5) returns `cut.load(data)`. No new top-level imports are added to store.py. The function signature and return type (PIL.Image or None) match exactly what `cut.composite`'s `load_bg` / `load_sprite` callables expect.

Benefits:
The 'resolve path → read bytes → decode image' pipeline now lives in the storage layer where path resolution already resides. Any future caller (a CLI tool, a test, a different route) can obtain a decoded asset image with one call instead of re-implementing the three-step pattern. The lazy import keeps the existing `cut → store` dependency direction intact with no refactoring of cut.py.

### AC-8 · Replace `_open` in scene_export with `store.load_asset` and remove `_open`
Strength: Strong
Split-Depth: 1
Files: server/app.py
Depends-On: AC-7

Problem:
The `scene_export` route calls `cut.composite(s, _open("backgrounds"), _open("sprites"))`, where `_open(kind)` is a local closure that does `store.asset_path(kind, aid)` → `os.path.isfile` → `open(p,'rb').read()` → `cut.load(...)`. This duplicates the storage-layer logic that `store.load_asset` (added in the preceding change) now provides. The `_open` helper is only called from `scene_export`; no other route or helper in app.py references it. The `cut` module import in app.py must remain because `_body_image`, `asset_upload`, `sprite_action`, and the `cut.composite` call all still use it directly.

Solution:
In the `scene_export` route, replace the line `frame = cut.composite(s, _open("backgrounds"), _open("sprites"))` with `frame = cut.composite(s, lambda aid: store.load_asset("backgrounds", aid), lambda aid: store.load_asset("sprites", aid))`. Then delete the entire `_open` function definition (the `def _open(kind):` block and its inner `def f(aid):` block, roughly 5 lines). Do not remove the `cut` import at the top of app.py — it is still used by `_body_image`, `asset_upload`, `sprite_action`, and the `cut.composite` call itself. No other lines in app.py need to change.

Benefits:
The HTTP layer no longer contains the 'resolve path, check existence, read bytes, decode' pattern for the export path; that concern is delegated to the store module. The `_open` closure is eliminated, reducing app.py's surface area and making the data flow in `scene_export` a single readable expression. Because `store.load_asset` returns `None` for missing assets (same contract as `_open`), `cut.composite`'s skip-missing-layer behaviour is preserved unchanged.
