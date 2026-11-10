// src/utils/layout.js — Layout presets for squad image composition.
// Contract: layoutPreset(members, opts) => { positions, scales, zOrder }
// Presets: 'row', 'stagger', 'triangle'.
// Delegates to src/squads/layout.js which implements the actual algorithms.

const { layoutPresets } = require('../squads/layout');

module.exports = { layoutPresets };
