// layoutEngine.js — Dispatcher for squad layout presets.
// Contract: layoutEngine(preset, members, opts) => { positions, scales, zOrder }
// Presets: 'row', 'stagger', 'triangle'.
// opts: { spacing, overlap } — spacing defaults to 20; overlap shifts members closer.

const { layoutPresets, LAYOUT_HEIGHT } = require('./layout');

const VALID_PRESETS = new Set(['row', 'stagger', 'triangle']);

function layoutEngine(preset, members = [], opts = {}) {
  if (!VALID_PRESETS.has(preset)) {
    throw new Error(`Unknown layout preset: ${preset}. Valid: ${[...VALID_PRESETS].join(', ')}`);
  }
  if (!Array.isArray(members) || members.length === 0) {
    return { positions: [], scales: [], zOrder: [] };
  }
  const { spacing = 20, overlap = 0 } = opts;
  const effectiveSpacing = Math.max(0, spacing - overlap);
  const layoutFn = layoutPresets[preset];
  return layoutFn(members, effectiveSpacing);
}

module.exports = { layoutEngine };
