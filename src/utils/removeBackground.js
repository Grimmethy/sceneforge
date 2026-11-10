// src/utils/removeBackground.js — Background removal utility.
// Contract: removeBackground(imagePath, tolerance) => Promise<Buffer> (RGBA PNG)
// Delegates to src/squads/background-removal.js which handles:
//   1. node-canvas fallback (flood-fill from borders)
//   2. Python Pillow fallback
//   3. Pure JS fallback
// Tolerance controls aggressiveness: higher = removes more similar colors.

const { removeBackground } = require('../squads/background-removal');

module.exports = { removeBackground };
