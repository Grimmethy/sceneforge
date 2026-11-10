// api.js — Express router for /api/squads/compose endpoint
// Contract: POST /api/squads/compose accepts {members:[{image,count}], layout, border_px, size}
// Returns: {imagePath, layoutMetadata}

const express = require('express');
const { compose } = require('./compose');

const router = express.Router();

// POST /api/squads/compose
router.post('/compose', async (req, res) => {
  try {
    const { members, layout, border_px, size } = req.body;

    // Validate required fields
    if (!members || !Array.isArray(members) || members.length === 0) {
      return res.status(400).json({ error: 'members is required and must be a non-empty array' });
    }

    if (!layout) {
      return res.status(400).json({ error: 'layout is required' });
    }

    // Parse layout: can be a preset name string or {preset, opts}
    let preset, opts = {};
    if (typeof layout === 'string') {
      preset = layout;
    } else if (typeof layout === 'object') {
      preset = layout.preset;
      opts = layout.opts || layout;
    } else {
      return res.status(400).json({ error: 'layout must be a string or object' });
    }

    if (!preset) {
      return res.status(400).json({ error: 'layout.preset is required' });
    }

    // Generate layout metadata using the layout engine
    const { layoutEngine } = require('./layoutEngine');
    const layoutMetadata = layoutEngine(preset, members, opts);

    // Call compose with the layout metadata
    const result = await compose(layoutMetadata, members, border_px || 0);

    res.json(result);
  } catch (error) {
    console.error('Error in /api/squads/compose:', error);
    res.status(500).json({ error: 'Internal server error', message: error.message });
  }
});

// GET /api/squads/compose/:id — serve the composed PNG
router.get('/compose/:id', (req, res) => {
  try {
    const { id } = req.params;
    const path = require('path');
    const fs = require('fs');
    const OUTPUT_DIR = '/tmp/squads-output';
    const filePath = path.join(OUTPUT_DIR, id);
    
    if (!fs.existsSync(filePath)) {
      // Try with .png extension
      const pngPath = path.join(OUTPUT_DIR, `${id}.png`);
      if (fs.existsSync(pngPath)) {
        return res.sendFile(pngPath);
      }
      return res.status(404).json({ error: 'Image not found' });
    }
    
    res.sendFile(filePath);
  } catch (error) {
    console.error('Error serving composed image:', error);
    res.status(500).json({ error: 'Internal server error' });
  }
});

module.exports = router;
