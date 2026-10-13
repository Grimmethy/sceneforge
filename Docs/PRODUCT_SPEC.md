# SceneForge

Hand-built layered scenes, the old-school way: a backdrop plus cut-out character sprites that you
place yourself. Born from StoryForge's layered render experiment (single-pass images fuse
characters and sprout stray animals); this puts the controls in the user's hands.

- **Library:** backdrops (generated or uploaded) and sprites (a CharacterForge character at a
  condition/expression/pose, generated through PromptForge and cut out locally, or uploaded).
- **Cleaning:** Keep main figure drops stray blobs; the eraser removes the rest by hand; Paint back
  restores pixels from the untouched cut-out.
- **Scenes:** layers with feet position, height, flip, shadow, colour match and opacity. Saved as
  JSON in `data/scenes`; exported to PNG by the server compositor (`server/core/cut.py`).
- **Never** runs a model itself: generation is PromptForge's job; cut-out is a local ONNX step.
- Port **7439**. Data in `data/` (git-ignored); override with `SCENEFORGE_DATA`.
