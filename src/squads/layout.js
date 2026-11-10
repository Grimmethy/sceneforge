// layout.js — Layout presets for squad image composition.
// Each preset returns { positions, scales, zOrder } for a members array.
// All members are scaled to equal height; largest count member is always in front.

const LAYOUT_HEIGHT = 600;

function sortFrontBack(members) {
  return [...members].sort((a, b) => b.count - a.count);
}

function rowLayout(members, spacing = 20) {
  const sorted = sortFrontBack(members);
  const count = sorted.length;
  if (count === 0) return { positions: [], scales: [], zOrder: [] };
  const unitSize = LAYOUT_HEIGHT / count;
  const positions = [];
  const scales = [];
  const zOrder = [];
  let xOffset = 0;
  sorted.forEach((m, i) => {
    positions.push({ x: xOffset, y: 0 });
    scales.push(unitSize / m.count);
    zOrder.push(count - 1 - i);
    xOffset += unitSize + spacing;
  });
  return { positions, scales, zOrder };
}

function staggerLayout(members, spacing = 20) {
  const sorted = sortFrontBack(members);
  const positions = [];
  const scales = [];
  const zOrder = [];
  sorted.forEach((m, i) => {
    positions.push({ x: i * (LAYOUT_HEIGHT + spacing), y: Math.sin(i) * 30 });
    scales.push(1);
    zOrder.push(sorted.length - 1 - i);
  });
  return { positions, scales, zOrder };
}

function triangleLayout(members, spacing = 20) {
  const sorted = sortFrontBack(members);
  const positions = [];
  const scales = [];
  const zOrder = [];
  sorted.forEach((m, i) => {
    const row = Math.floor((Math.sqrt(8 * i + 1) - 1) / 2);
    const col = i - (row * (row + 1)) / 2;
    const x = col * (LAYOUT_HEIGHT + spacing) - (row * (LAYOUT_HEIGHT + spacing)) / 2;
    const y = row * (LAYOUT_HEIGHT * 0.8 + spacing);
    positions.push({ x, y });
    scales.push(1);
    zOrder.push(sorted.length - 1 - i);
  });
  return { positions, scales, zOrder };
}

const layoutPresets = { row: rowLayout, stagger: staggerLayout, triangle: triangleLayout };

module.exports = { layoutPresets, sortFrontBack, LAYOUT_HEIGHT };
