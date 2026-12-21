# sceneforge: server/core/

<!-- wiki-index:start -->
Back to the [[doc/index/sceneforge|repo map]].

## banner

- `server/core/banner.py` -- The file defines functions to render onomatopoeia banners as RGBA images using PIL with ribbon, burst, or scroll shapes.
- `server/core/banner_styles.json` -- Defines whimsical_ribbon and comic_burst banner styles with shape, font, fill, outline, and wobble properties.

## other

- `server/core/__init__.py` -- an empty file
- `server/core/arrange.py` -- It defines Python functions to fan layers around a focal point on an ellipse and to spread overlapping figures horizontally.
- `server/core/battle.py` -- Defines a battle stage function that arranges near and far layers with front and back views using pure functions.
- `server/core/cut.py` -- The file defines sprite cut-out, cleanup, and compositing functions with a mirrored browser preview.
- `server/core/gen.py` -- A Python module that queries PromptForge and CharacterForge APIs and performs local ONNX post-processing to generate images.
- `server/core/poses.py` -- It defines COCO-18 pose skeletons and helper functions for generating standing, cowering, and action poses.
- `server/core/split.py` -- A Python module that splits multi-character images into individual sprites using PhotoCraft and OpenPose.
- `server/core/squad.py` -- It defines a SquadError class, extract_subject, load_member, _rows, and layout functions for composing group images.
- `server/core/store.py` -- The file defines asset and scene storage functions using plain JSON and PNG files under a data directory.
- `server/core/work.py` -- It defines a threaded job queue with a lock, pruning, and polling interface for long-running split steps.
<!-- wiki-index:end -->
