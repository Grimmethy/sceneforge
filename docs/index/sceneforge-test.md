# sceneforge: test/

<!-- wiki-index:start -->
Back to the [[doc/index/sceneforge|repo map]].

## regen

- `test/regen-job-loop.test.js` -- Tests the regenerate loop in regen.js using a VM context with stubbed api and sleep functions.
- `test/regen-wait.test.js` -- It contains Node tests asserting the absence of an old wait string, the presence of a queued status line, exactly one 30-second setTimeout, and a cleared hint timer.
- `test/regen.test.js` -- Tests for web/regen.js using node:test, vm, and stubbed globals to verify suggestion polling behavior.

## split

- `test/split-poll.test.js` -- Tests for spWait in web/split.js using node:test with mocked api and spNap.
- `test/split-spwait.test.mjs` -- Node.js tests verifying that spWait polls a job endpoint and resolves or rejects based on status responses.
- `test/split-zoom.test.js` -- It contains Node.js tests that statically check index.html and split.js for a split zoom overlay implementation.

## test

- `test/test_architecture_note.py` -- A Python unittest file that verifies a server architecture markdown note against server/app.py and server/core modules.
- `test/test_arrange.py` -- It contains Python unit tests for the arrange.surround function with helper functions and test cases.
- `test/test_banner.py` -- It is a Python unittest file testing banner rendering, scene cleaning, and compositing.
- `test/test_battle.py` -- It defines a unittest class with helper functions and tests for the battle_stage function.
- `test/test_crop.py` -- Tests an export endpoint for cropping, resizing, and saving PNG images from scenes.
- `test/test_gen_wait.py` -- Tests gen.generate's wait logic with mocked PromptForge requests and a fake clock.
- `test/test_load_asset.py` -- It is a Python unittest file testing store.load_asset and store.read_asset behaviors across asset kinds.
- `test/test_monochrome.py` -- Tests the monochrome function and API route for sprite conversion with no GPU or network.
- `test/test_origin.py` -- Tests PATCH /api/<kind>/<id> origin handling including setting, clearing, validation, and unknown IDs.
- `test/test_poses.py` -- The file contains Python unit tests validating pixel-space coordinates of sprite pose skeletons on an 896x1152 canvas.
- `test/test_props.py` -- The file contains Python unit tests for a strip_props function and sprite_spec generation with no_props option.
- `test/test_run_cycle.py` -- It defines eight run cycle poses and a character look for sprite generation without GPU or network.
- `test/test_scale.py` -- It defines unit tests for per-sprite scale PATCHing and composite rendering.
- `test/test_scene_export_load.py` -- Python unittest cases covering scene export behavior with missing or malformed background and sprite assets.
- `test/test_sceneforge.py` -- A Python test file using unittest to verify a server app's API endpoints for backgrounds, sprites, scenes, and concurrent exports.
- `test/test_squad.py` -- It defines a helper to render a rectangle image, a lambda for member counts, and unittest classes for layout and subject extraction.
- `test/test_store_read_asset.py` -- A Python unittest module verifying store.read_asset returns stored bytes, originals, and raises StoreError for missing or unknown assets.
- `test/test_tilt.py` -- Tests layer rotation validation, compositing, and shadow behavior.
- `test/test_variants.py` -- The file contains Python unit tests for sprite variant generation with mocked image generation.

## other

- `test/__init__.py` -- an empty file
- `test/boxedit.test.js` -- Tests handleAt, applyDrag, and cursorFor functions of a box editing module with assertions on resize, move, and cursor behavior.
- `test/crowd.test.js` -- Tests parseCrowd and failureSummary functions with assertions on parsing, limits, and error summaries.
- `test/edtools.test.js` -- It tests floodSelect, polygonMask, sideMask, applyMask, extract, and History functions.
- `test/phone_scenes_layout.test.js` -- A Node test asserting phone-width CSS rules in web/style.css stack the Scenes editor into one column.
- `test/scale.test.js` -- Tests spriteScale function with valid, invalid, missing, and boundary scale values.
- `test/spwait.test.js` -- A Node test that extracts a code block from a script and verifies its polling, stall warning, and error handling behavior in a sandbox.
- `test/squads.test.js` -- Tests layoutEngine presets, background removal, compose output, determinism, and metadata structure.
- `test/tilt.test.js` -- Tests for tilt geometry functions including toLayerSpace, rotatedCorners, clampTilt, and nudgeTilt.
<!-- wiki-index:end -->
