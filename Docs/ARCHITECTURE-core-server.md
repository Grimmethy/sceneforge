# SceneForge core server: architecture note

Scope: `server/app.py` (Flask routes), `server/core/` (domain modules) and `web/` (static UI served by `app.py`). Line numbers are from this checkout. Anything not read in the code is marked **not verified**.

## Purpose

SceneForge is a Flask backend for hand-built layered scenes: a library of backdrops and cut-out character sprites (generated through PromptForge or uploaded), a scene editor where the user places them, and PNG export (`server/app.py` module docstring). It binds `127.0.0.1` only (`server/app.py`, `__main__` block: `app.run(host="127.0.0.1", port=PORT, threaded=True)`) and is embedded as an iframe in the agent-manager dashboard.

## Layers

- `server/app.py`: the Flask app, every route handler, request validation, and the `INFO` dict served at `/api/sceneforge/config`.
- `server/core/`: the domain modules `app.py` imports (`from core import arrange, cut, gen, poses, split, squad, store, work`). Also `banner.py`, `battle.py` and the data file `banner_styles.json`. `server/core/__init__.py` is an empty package marker.
- `web/`: static UI. `/` serves `index.html` (`index`, app.py line 92). Other files are served by `static_files` (line 97); unknown `/api/` paths return 404 there.
- Storage: `store.py` keeps plain files under `DATA` (default `<repo>/data`, `SCENEFORGE_DATA` overrides it): `backgrounds/`, `sprites/`, `scenes/`, `exports/`.

## Route table

`handler` is the Python function name. Line numbers are the decorator lines in `server/app.py`.

| method | path | handler | line |
|---|---|---|---|
| (all) | `@app.after_request` | `_no_frame_block` | 64 |
| (all) | `@app.errorhandler(store.StoreError)` | `_bad` | 71 |
| GET | `/` | `index` | 92 |
| GET | `/<path:path>` | `static_files` | 97 |
| GET | `/api/health` | `health` | 106 |
| GET | `/api/sceneforge/config` | `config` | 111 |
| GET | `/api/backlog` | `backlog` | 116 |
| GET | `/api/options` | `options` | 121 |
| GET | `/api/locations/<path:name>` | `location` | 130 |
| GET | `/api/<kind>` | `assets` | 159 |
| GET | `/api/<kind>/<aid>/image` | `asset_image` | 166 |
| PATCH, DELETE | `/api/<kind>/<aid>` | `asset_edit` | 222 |
| POST | `/api/<kind>/generate` | `asset_generate` | 255 |
| GET | `/api/jobs/<jid>` | `job_get` | 283 |
| POST | `/api/<kind>/upload` | `asset_upload` | 289 |
| POST | `/api/sprites/detect` | `sprites_detect` | 344 |
| POST | `/api/sprites/split` | `sprites_split` | 356 |
| GET | `/api/work/<jid>` | `work_get` | 367 |
| PUT | `/api/sprites/<aid>/image` | `sprite_replace` | 374 |
| POST | `/api/sprites/<aid>/regenerate` | `sprite_regenerate` | 383 |
| POST | `/api/sprites/<aid>/suggest` | `sprite_suggest` | 394 |
| GET | `/api/suggest/<rid>` | `suggest_get` | 405 |
| GET | `/api/regenerate/<jid>/image` | `regenerate_preview` | 414 |
| POST | `/api/regenerate/<jid>/save` | `regenerate_save` | 420 |
| POST | `/api/sprites/<aid>/monochrome` | `sprite_monochrome` | 432 |
| POST | `/api/sprites/<aid>/<action>` | `sprite_action` | 471 |
| GET, POST | `/api/scenes` | `scenes` | 479 |
| GET, PUT, DELETE | `/api/scenes/<sid>` | `scene` | 488 |
| POST | `/api/scenes/<sid>/arrange` | `scene_arrange` | 513 |
| GET, POST | `/api/scenes/<sid>/export` | `scene_export` | 574 |
| GET | `/api/squads` | `squads_list` | 619 |
| POST | `/api/squads/compose` | `squads_compose` | 626 |
| GET | `/api/squads/<sid>/image` | `squads_image` | 636 |
| GET | `/api/squads/<sid>/layout` | `squads_layout` | 642 |

`/api/<kind>` routes accept `kind` values `backgrounds` and `sprites` (`store.KINDS`); other kinds return 404 (`assets`, line 159). `/api/sprites/<aid>/<action>` serves the `clean`, `recut` and `restore` actions through `_sprite_action_step`; any other action returns 404 (**not verified**: `_sprite_action_step` was not read). Literal routes such as `/api/sprites/<aid>/monochrome` take precedence over that dynamic route in Flask.

## Module map

| module | owns (from its module docstring) |
|---|---|
| `server/core/arrange.py` | `surround()`: fans the layers of a scene around a focal layer. Pure functions; scene dict in, new scene dict out. |
| `server/core/banner.py` | `render_banner()`: onomatopoeia banners drawn with PIL. Lettering is never produced by an image model. |
| `server/core/battle.py` | Pokemon-style battle stage: near and far sides, front and back views. Pure functions like `arrange.py`. |
| `server/core/cut.py` | Sprite cut-out (rembg isnet-anime), clean-up, and the compositor (`composite`). The docstring says the browser preview in `web/app.js` mirrors this arithmetic. |
| `server/core/gen.py` | Calls PromptForge `/api/generate` for backdrops and sprites (one job at a time). The cut-out is local. |
| `server/core/poses.py` | COCO-18 pose skeletons that PromptForge turns into ControlNet guidance. |
| `server/core/split.py` | Splits one image with several characters into one sprite each (rembg; PhotoCraft CLI optional for overlaps). |
| `server/core/squad.py` | Composes several member stills into one group image with a layout preset. |
| `server/core/store.py` | Asset and scene storage as plain files under `DATA`. |
| `server/core/work.py` | Background jobs for the slow split steps, polled at `/api/work/<id>`. |

## Configuration defaults

| setting | default | where |
|---|---|---|
| `SCENEFORGE_PORT` | 7439 | `server/app.py`: `PORT` |
| `MAX_UPLOAD` | 40 MiB (`40 * 1024 * 1024` bytes) | `server/app.py`: `MAX_UPLOAD`, set as `MAX_CONTENT_LENGTH` |
| `SCENEFORGE_URL` | `http://localhost:<PORT>` | `server/app.py`: `config` (line 111) |
| `SCENEFORGE_DATA` | `<repo>/data` | `server/core/store.py`: `DATA` |
| `SCENEFORGE_IMAGE_ROOTS` | unset (empty) | `server/app.py`: `_image_roots`, used by `squads_compose` |
| `PROMPTFORGE_URL` | `http://localhost:7430` | `server/core/gen.py`: `PF_URL` |
| `CHARACTERFORGE_URL` | `http://localhost:7433` | `server/core/gen.py`: `CF_URL` |
| `ROOT` | repo root (parent of `server/`) | `server/app.py`: `ROOT` |
| `WEB_DIR` | `<ROOT>/web` | `server/app.py`: `WEB_DIR` |
| `BACKLOG` | `<ROOT>/Docs/BACKLOG.md` | `server/app.py`: `BACKLOG`. `read_backlog` returns an empty list if the file is absent. Whether that file exists in this checkout is **not verified**. |

## External dependencies and what degrades without each

- **PromptForge on :7430** (`gen.py`: `PF_URL`). Without it, `/api/options` still returns 200 with empty `characters`, `expressions`, `styles` and `checkpoints` lists, an error message, and the real pose names (`options`, line 121). Generation jobs need it; their failure path is **not verified** beyond the `gen.py` read.
- **CharacterForge on :7433** (`gen.py`: `CF_URL`). Used by `/api/sprites/<aid>/suggest`, which returns 503 when `gen.suggest_start` raises `ValueError` (`sprite_suggest`, line 394; the 503 path is **not verified**, only the decorator line and the existence of `suggest_start` at `server/core/gen.py` line 436 were read). The suggest status route returns 503 the same way (`suggest_get`, line 405; **not verified**).
- **rembg `isnet-anime` model in `.models`**. Named in the `INFO` block and the `cut.py` docstring. The download-on-first-use behaviour is in the `INFO` text and **not verified** in code.
- **PhotoCraft CLI** (`photocraft-cli`). Optional. `split.py` has a default CLI path (`DEFAULT_CLI`). Without the CLI the split still works, but overlaps stay rough (`split.py` module docstring).
- **ComfyUI** is named only in the `INFO` block. **not verified** in the code read here.
- Uploads (`asset_upload`, line 289) and the editor do not call PromptForge (`cut.py` and `store.py` are local).

## Async work lifecycle

- `work.py` `start(fn, label)` runs `fn()` on a thread and returns a 12-character job id (**not verified**: the id length was not read). Jobs run one at a time under a lock (`_one_at_a_time`), because each cut-out holds roughly 1.9 GB of model (module docstring).
- Job `status` moves through `queued` (line 31), `running` (line 38), then `done` (line 44) or `error` (lines 42 and 46). `work.py` sets all four strings.
- Retention: `KEEP_S = 3600` (one hour) and `MAX_JOBS = 8` (only the newest few are kept), both at the top of `work.py`.
- Entry points: `POST /api/sprites/detect?async=1` (`sprites_detect`, line 344) and `POST /api/sprites/split?async=1` (`sprites_split`, line 356) start a job and return 202 with `{job_id}`. `GET /api/work/<jid>` (`work_get`, line 367) returns the job state, or 404 `unknown job (it may be over an hour old)`.

## Open findings (not fixed)

1. **Stray figures in generated sprites.** The `INFO` `risks` entry says generated sprites sometimes arrive with a companion animal or a prop attached. The mitigations are the eraser (`PUT /api/sprites/<aid>/image`, `sprite_replace`, line 374) and Keep main figure (`POST /api/sprites/<aid>/clean`, `sprite_action`, line 471, calling `cut.keep_main_figure`). Open: no automatic check exists in the code read here.
2. **Preview and export are separate code paths that share one formula.** `server/core/cut.py` docstring says the browser preview in `web/app.js` mirrors the server arithmetic. The server export is `scene_export` (line 574), which calls `cut.composite`. **`web/app.js` was not opened, so the mirror is not verified.** Open: check the exported PNG against the preview.

## Not verified

- Behaviour of the `gen.py`, `store.py`, `cut.py`, `split.py`, `squad.py` and `banner.py` functions beyond their module docstrings.
- The contents of `web/` beyond its existence.
- Whether `Docs/BACKLOG.md` exists in this checkout.
- ComfyUI and the rembg model download (both named only in the `INFO` block).
