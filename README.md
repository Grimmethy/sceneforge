# SceneForge

Builds a scene like a collage: a backdrop plus cut-out characters that you place, size, flip and layer yourself.
Made because image models tend to fuse characters when you ask for several in one picture.

**Status: works.** Upload or generate backdrops and sprites, clean them with an eraser, arrange them, export a PNG.
Matching camera angles between sprites and backdrop is still the hard part.

## Run
```
./run.sh            # http://127.0.0.1:7439 (creates .venv on first run)
```
Uploading, cutting out (rembg, on the processor) and arranging work on their own. Generating pictures needs PromptForge.
Splitting a group picture can use PhotoCraft (`PHOTOCRAFT_CLI`) and ComfyUI's OpenPose nodes (`COMFYUI_DIR`) when they are there.
Your pictures stay in `data/`, which git ignores. More: `Docs/PRODUCT_SPEC.md`.

Tests: `.venv/bin/python -m unittest discover -s test`

## Part of a family
Each tool is its own small Flask app with a browser page, and also opens as a tab in Agent Manager's dashboard.
PromptForge (stills) -> SceneForge (layered scenes) -> VideoForge (moving clips) -> CutForge (the finished film).
StageForge (3D staging) and VoiceForge (voice, music, sound) are planned pieces.

MIT licence. The models and their weights have their own licences: check those before you use the output commercially.
