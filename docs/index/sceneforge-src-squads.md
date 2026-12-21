# sceneforge: src/squads/

<!-- wiki-index:start -->
Back to the [[doc/index/sceneforge|repo map]].

## files

- `src/squads/api.js` -- Express router defining POST /api/squads/compose and GET /api/squads/compose/:id endpoints.
- `src/squads/background-removal.js` -- Removes plain light backgrounds from PNG images using flood-fill from borders and returns an RGBA PNG buffer.
- `src/squads/compose.js` -- It exports a compose function that composites RGBA member images onto a canvas using z-order blending and writes transparent and white PNGs.
- `src/squads/layout.js` -- Defines three layout functions and exports them with a shared height constant for squad image composition.
- `src/squads/layoutEngine.js` -- It exports a layoutEngine function that dispatches to preset layout functions based on a validated preset name and member array.
- `src/squads/png-util.js` -- It exports writePng and readPng functions using Node.js zlib to read and write RGBA PNG files.
- `src/squads/removeBackground.js` -- It re-exports removeBackground from background-removal.js and documents its contract and three fallback implementations.
<!-- wiki-index:end -->
