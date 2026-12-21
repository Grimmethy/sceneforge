# Codebase Map

Where each file of sceneforge is, and what it is for. Written once by the wiki index from git's file list; add or correct
rows by hand. The last column of each table, Context, holds wiki links only.

## Section 1 — root folder

| File | What it is for | Context |
|---|---|---|
| `.gitignore` | Excludes .venv, __pycache__, data, .models, node_modules, graphify-out, and task-logs directories. | [[doc/index/sceneforge-root]] |
| `README.md` | A layered scene builder with backdrops and cut-out sprites, runnable via run.sh on port 7439, with tests discoverable via unittest. | [[doc/index/sceneforge-root]] |
| `package.json` | It defines a private MIT-licensed Node.js project named sceneforge with a test script running node --test. | [[doc/index/sceneforge-root]] |
| `register.js` | It is a no-op file that exports an empty object to satisfy a plugin manifest requirement. | [[doc/index/sceneforge-root]] |
| `requirements.txt` | Lists Python dependencies including Flask, Pillow, NumPy, SciPy, and rembg. | [[doc/index/sceneforge-root]] |
| `run.sh` | It creates a Python virtual environment, installs dependencies, and executes the server application. | [[doc/index/sceneforge-root]] |

## Section 2 — `Docs/`

| File | What it is for | Context |
|---|---|---|
| `Docs/ARCH_REVIEW_CANDIDATES.md` | The file lists four architecture review candidates with problems, solutions, and benefits. | [[doc/index/sceneforge-docs]] |
| `Docs/BACKLOG.md` | The file lists eight pending tasks and ten completed features for a scene editor, including crowd sprites, layer tilt, and surround arrangement. | [[doc/index/sceneforge-docs]] |
| `Docs/OBSERVABILITY_FIX_CANDIDATES.md` | The file lists two observability fix candidates with problems, solutions, and benefits. | [[doc/index/sceneforge-docs]] |
| `Docs/PERFORMANCE_FIX_CANDIDATES.md` | The file lists two performance fix candidates: parallelizing sprite uploads and a false positive polling loop. | [[doc/index/sceneforge-docs]] |
| `Docs/PHONE_WALKTHROUGH_2026-10-16.md` | A phone walkthrough of a scene export workflow documenting UI bugs, layout issues, and navigation problems. | [[doc/index/sceneforge-docs]] |
| `Docs/PRODUCT_SPEC.md` | It describes SceneForge, a tool for hand-built layered scenes using backdrops and sprites, with cleaning, layering, and export features. | [[doc/index/sceneforge-docs]] |
| `Docs/REFERENCES.md` | It lists three GitHub repositories with descriptions and reasons for their relevance to SceneForge. | [[doc/index/sceneforge-docs]] |

## Section 3 — `public/squads/`

| File | What it is for | Context |
|---|---|---|
| `public/squads/compose.html` | A web page with a form to upload member images and configure layout, spacing, overlap, border, and size, then compose and preview a squad image. | [[doc/index/sceneforge-public-squads]] |

## Section 4 — `server/`

| File | What it is for | Context |
|---|---|---|
| `server/app.py` | A Flask backend for SceneForge that manages backdrops, sprites, scenes, and PNG export via REST endpoints. | [[doc/index/sceneforge-server]] |

## Section 5 — `server/core/`

| File | What it is for | Context |
|---|---|---|
| `server/core/banner.py` | The file defines functions to render onomatopoeia banners as RGBA images using PIL with ribbon, burst, or scroll shapes. | [[doc/index/sceneforge-server-core]] |
| `server/core/banner_styles.json` | Defines whimsical_ribbon and comic_burst banner styles with shape, font, fill, outline, and wobble properties. | [[doc/index/sceneforge-server-core]] |
| `server/core/__init__.py` | an empty file | [[doc/index/sceneforge-server-core]] |
| `server/core/arrange.py` | It defines Python functions to fan layers around a focal point on an ellipse and to spread overlapping figures horizontally. | [[doc/index/sceneforge-server-core]] |
| `server/core/battle.py` | Defines a battle stage function that arranges near and far layers with front and back views using pure functions. | [[doc/index/sceneforge-server-core]] |
| `server/core/cut.py` | The file defines sprite cut-out, cleanup, and compositing functions with a mirrored browser preview. | [[doc/index/sceneforge-server-core]] |
| `server/core/gen.py` | A Python module that queries PromptForge and CharacterForge APIs and performs local ONNX post-processing to generate images. | [[doc/index/sceneforge-server-core]] |
| `server/core/poses.py` | It defines COCO-18 pose skeletons and helper functions for generating standing, cowering, and action poses. | [[doc/index/sceneforge-server-core]] |
| `server/core/split.py` | A Python module that splits multi-character images into individual sprites using PhotoCraft and OpenPose. | [[doc/index/sceneforge-server-core]] |
| `server/core/squad.py` | It defines a SquadError class, extract_subject, load_member, _rows, and layout functions for composing group images. | [[doc/index/sceneforge-server-core]] |
| `server/core/store.py` | The file defines asset and scene storage functions using plain JSON and PNG files under a data directory. | [[doc/index/sceneforge-server-core]] |
| `server/core/work.py` | It defines a threaded job queue with a lock, pruning, and polling interface for long-running split steps. | [[doc/index/sceneforge-server-core]] |

## Section 6 — `server/tools/`

| File | What it is for | Context |
|---|---|---|
| `server/tools/openpose_people.py` | A Python script that runs OpenPose on an image using ComfyUI's controlnet_aux, patching the inference scale, and prints detected people as JSON. | [[doc/index/sceneforge-server-tools]] |

## Section 7 — `src/squads/`

| File | What it is for | Context |
|---|---|---|
| `src/squads/api.js` | Express router defining POST /api/squads/compose and GET /api/squads/compose/:id endpoints. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/background-removal.js` | Removes plain light backgrounds from PNG images using flood-fill from borders and returns an RGBA PNG buffer. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/compose.js` | It exports a compose function that composites RGBA member images onto a canvas using z-order blending and writes transparent and white PNGs. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/layout.js` | Defines three layout functions and exports them with a shared height constant for squad image composition. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/layoutEngine.js` | It exports a layoutEngine function that dispatches to preset layout functions based on a validated preset name and member array. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/png-util.js` | It exports writePng and readPng functions using Node.js zlib to read and write RGBA PNG files. | [[doc/index/sceneforge-src-squads]] |
| `src/squads/removeBackground.js` | It re-exports removeBackground from background-removal.js and documents its contract and three fallback implementations. | [[doc/index/sceneforge-src-squads]] |

## Section 8 — `src/utils/`

| File | What it is for | Context |
|---|---|---|
| `src/utils/compose.js` | It defines PNG encode/decode functions, a compose function that composites PNG members into a single PNG, and saves white variant and JSON metadata. | [[doc/index/sceneforge-src-utils]] |
| `src/utils/layout.js` | It exports layoutPresets from a squids layout module. | [[doc/index/sceneforge-src-utils]] |
| `src/utils/removeBackground.js` | Exports a removeBackground function that delegates to a background-removal module with three fallback strategies. | [[doc/index/sceneforge-src-utils]] |

## Section 9 — `test/`

| File | What it is for | Context |
|---|---|---|
| `test/regen-wait.test.js` | It contains Node tests asserting the absence of an old wait string, the presence of a queued status line, exactly one 30-second setTimeout, and a cleared hint timer. | [[doc/index/sceneforge-test]] |
| `test/regen.test.js` | It tests suggestion persistence behavior in web/regen.js using node:test with stubbed DOM and storage. | [[doc/index/sceneforge-test]] |
| `test/test_arrange.py` | It contains Python unit tests for the arrange.surround function with helper functions and test cases. | [[doc/index/sceneforge-test]] |
| `test/test_banner.py` | It is a Python unittest file testing banner rendering, scene cleaning, and compositing. | [[doc/index/sceneforge-test]] |
| `test/test_battle.py` | It defines a unittest class with helper functions and tests for the battle_stage function. | [[doc/index/sceneforge-test]] |
| `test/test_crop.py` | Tests an export endpoint for cropping, resizing, and saving PNG images from scenes. | [[doc/index/sceneforge-test]] |
| `test/test_gen_wait.py` | Tests gen.generate's wait logic with mocked PromptForge requests and a fake clock. | [[doc/index/sceneforge-test]] |
| `test/test_load_asset.py` | It is a Python unittest file testing store.load_asset and store.read_asset behaviors across asset kinds. | [[doc/index/sceneforge-test]] |
| `test/test_monochrome.py` | Tests the monochrome function and API route for sprite conversion with no GPU or network. | [[doc/index/sceneforge-test]] |
| `test/test_origin.py` | Tests PATCH /api/<kind>/<id> origin handling including setting, clearing, validation, and unknown IDs. | [[doc/index/sceneforge-test]] |
| `test/test_poses.py` | The file contains Python unit tests validating pixel-space coordinates of sprite pose skeletons on an 896x1152 canvas. | [[doc/index/sceneforge-test]] |
| `test/test_props.py` | The file contains Python unit tests for a strip_props function and sprite_spec generation with no_props option. | [[doc/index/sceneforge-test]] |
| `test/test_run_cycle.py` | It defines eight run cycle poses and a character look for sprite generation without GPU or network. | [[doc/index/sceneforge-test]] |
| `test/test_scale.py` | It defines unit tests for per-sprite scale PATCHing and composite rendering. | [[doc/index/sceneforge-test]] |
| `test/test_scene_export_load.py` | Tests that scene export skips missing layers and raises on malformed asset files. | [[doc/index/sceneforge-test]] |
| `test/test_sceneforge.py` | A Python test file using unittest to verify a server app's API endpoints for backgrounds, sprites, scenes, and concurrent exports. | [[doc/index/sceneforge-test]] |
| `test/test_squad.py` | It defines a helper to render a rectangle image, a lambda for member counts, and unittest classes for layout and subject extraction. | [[doc/index/sceneforge-test]] |
| `test/test_store_read_asset.py` | A Python unittest module verifying store.read_asset returns stored bytes, originals, and raises StoreError for missing or unknown assets. | [[doc/index/sceneforge-test]] |
| `test/test_tilt.py` | Tests layer rotation validation, compositing, and shadow behavior. | [[doc/index/sceneforge-test]] |
| `test/test_variants.py` | The file contains Python unit tests for sprite variant generation with mocked image generation. | [[doc/index/sceneforge-test]] |
| `test/__init__.py` | an empty file | [[doc/index/sceneforge-test]] |
| `test/boxedit.test.js` | Tests handleAt, applyDrag, and cursorFor functions of a box editing module with assertions on resize, move, and cursor behavior. | [[doc/index/sceneforge-test]] |
| `test/crowd.test.js` | Tests parseCrowd and failureSummary functions with assertions on parsing, limits, and error summaries. | [[doc/index/sceneforge-test]] |
| `test/edtools.test.js` | It tests floodSelect, polygonMask, sideMask, applyMask, extract, and History functions. | [[doc/index/sceneforge-test]] |
| `test/scale.test.js` | Tests spriteScale function with valid, invalid, missing, and boundary scale values. | [[doc/index/sceneforge-test]] |
| `test/split-zoom.test.js` | It contains Node.js tests that statically check index.html and split.js for a split zoom overlay implementation. | [[doc/index/sceneforge-test]] |
| `test/squads.test.js` | Tests layoutEngine presets, background removal, compose output, determinism, and metadata structure. | [[doc/index/sceneforge-test]] |
| `test/tilt.test.js` | Tests for tilt geometry functions including toLayerSpace, rotatedCorners, clampTilt, and nudgeTilt. | [[doc/index/sceneforge-test]] |

## Section 10 — `test/web/`

| File | What it is for | Context |
|---|---|---|
| `test/web/app-scale-validation.test.js` | Tests sprite scale validation, bounds matching, fallback behavior, and null prevention. | [[doc/index/sceneforge-test-web]] |

## Section 11 — `ui/`

| File | What it is for | Context |
|---|---|---|
| `ui/sceneforge-tab.js` | It registers a plugin tab renderer that POSTs to ensure-started, then embeds an iframe at http plus hostname port 7439. | [[doc/index/sceneforge-ui]] |

## Section 12 — `web/`

| File | What it is for | Context |
|---|---|---|
| `web/edtools-core.js` | It defines floodSelect, polygonMask, sideMask, applyMask, extract, and History classes for sprite editing. | [[doc/index/sceneforge-web]] |
| `web/edtools.js` | It defines sprite editor tools including lasso, polygon, magic wand, slice, and undo/redo functionality. | [[doc/index/sceneforge-web]] |
| `web/split-layout.css` | Styles preview cards in two columns with 160px max-height thumbnails, sticky action bar, and 44px touch targets for screens up to 480px wide. | [[doc/index/sceneforge-web]] |
| `web/split.js` | It defines a split image into characters UI with box drawing, zoom, and drag handling. | [[doc/index/sceneforge-web]] |
| `web/app.js` | A JavaScript file defining an API helper, asset loading, rendering, tab navigation, and toast UI functions. | [[doc/index/sceneforge-web]] |
| `web/boxedit.js` | It exports a pure geometry module with functions to determine grab handles, apply drag transformations, and compute CSS cursors for boxes. | [[doc/index/sceneforge-web]] |
| `web/crowd.js` | It defines parseCrowd and failureSummary helpers with a MAX_VARIANTS constant, exported to window.SFCrowd or module.exports. | [[doc/index/sceneforge-web]] |
| `web/index.html` | A SceneForge web app with scenes, sprites, backdrops, and squads views, including sprite generation and image splitting features. | [[doc/index/sceneforge-web]] |
| `web/regen.js` | It is a JavaScript module that handles sprite regeneration and character suggestion via API polling and localStorage. | [[doc/index/sceneforge-web]] |
| `web/scale.js` | Exports a sprite scale utility with MIN 0.2, MAX 5, and a spriteScale function that validates scale values. | [[doc/index/sceneforge-web]] |
| `web/squads.js` | It defines a squads view that picks member sprites with counts, composes a group image via POST, and displays it with download links. | [[doc/index/sceneforge-web]] |
| `web/style.css` | CSS styles for a dark/light theme UI with variables, grid layouts, panels, modals, and an image editor. | [[doc/index/sceneforge-web]] |
| `web/tilt.js` | It exports tilt geometry functions including clampTilt, nudgeTilt, toLayerSpace, and rotatedCorners. | [[doc/index/sceneforge-web]] |

## Section 13 — `web/test/`

| File | What it is for | Context |
|---|---|---|
| `web/test/openEditor.test.js` | Regression test that openEditor does not crash when opened before the sprite library has loaded. | [[doc/index/sceneforge-web-test]] |
