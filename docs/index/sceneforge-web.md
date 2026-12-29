# sceneforge: web/

<!-- wiki-index:start -->
Back to the [[doc/index/sceneforge|repo map]].

## edtools

- `web/edtools-core.js` -- It defines floodSelect, polygonMask, sideMask, applyMask, extract, and History classes for sprite editing.
- `web/edtools.js` -- It defines sprite editor tools including lasso, polygon, magic wand, slice, and undo/redo functionality.

## split

- `web/split-layout.css` -- Styles preview cards in two columns with 160px max-height thumbnails, sticky action bar, and 44px touch targets for screens up to 480px wide.
- `web/split.js` -- The file defines JavaScript functions and constants for splitting an image into character sprites with interactive box drawing and zooming.

## other

- `web/app.js` -- A JavaScript file defining an API helper, asset loading, rendering, tab navigation, and toast UI functions.
- `web/boxedit.js` -- It exports a pure geometry module with functions to determine grab handles, apply drag transformations, and compute CSS cursors for boxes.
- `web/crowd.js` -- It defines parseCrowd and failureSummary helpers with a MAX_VARIANTS constant, exported to window.SFCrowd or module.exports.
- `web/index.html` -- A SceneForge web app with scenes, sprites, backdrops, and squads views, including sprite generation and image splitting features.
- `web/regen.js` -- A JavaScript module implementing sprite regeneration and suggestion features with localStorage persistence and polling.
- `web/scale.js` -- Exports a sprite scale utility with MIN 0.2, MAX 5, and a spriteScale function that validates scale values.
- `web/squads.js` -- It defines a squads view that picks member sprites with counts, composes a group image via POST, and displays it with download links.
- `web/style.css` -- A CSS stylesheet defining dark and light themes, layout grids, component styles, and a viewer overlay for a web application.
- `web/tilt.js` -- It exports tilt geometry functions including clampTilt, nudgeTilt, toLayerSpace, and rotatedCorners.
<!-- wiki-index:end -->
