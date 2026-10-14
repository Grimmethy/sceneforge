# SceneForge backlog

## Next
- [ ] Re-author the older poses (stand, cower, arm_up) for the portrait 896x1152 sprite canvas: they were drawn for StoryForge's landscape 1344x768, so on a sprite their shoulder span is 9% of the figure's height (a real person is ~23%); test/test_poses.py measures this for the new poses
- [ ] Crowd scene tools, remaining: StoryForge naming a scene per cast
- [ ] StoryForge: let a shot name a SceneForge scene (and re-render it per day with the day's sprites)
- [ ] Per-layer relight / colour-grade pass, optional img2img "harmonise" over the finished frame
- [ ] Sprite library tags and search; link a sprite to its CharacterForge character + condition
- [ ] Undo/redo in the scene editor; snap guides and a ground-line helper
- [ ] Scene export at other sizes (vertical 9:16 for Reels)
- [ ] Mask-brush "generate this part" inpainting for a sprite

## Done
- [x] Granary poses for crowd sprites: `lounge_sit` (reclining on sacks), `leap` (a mid-air pounce), `get_up` (rising from the floor), authored in height units for the portrait sprite canvas and checked in pixel space
- [x] `no_props` on sprite generation (checkbox in the sprite form, also inherited by crowd sets): the character's CharacterForge keywords are fetched and their prop tags (`holding ...`, `carrying ...`, `ledger at belt`) dropped before PromptForge sees them, because a weighted prop in the character beats any negative prompt (every Overseer_pig held a whip, every Peasant_A_goat stood on a stone block)
- [x] Surround arrangement: `POST /api/scenes/<id>/arrange` (mode surround: radius, depth, arc, depth_scale, facing) fans the other layers on an ellipse around the focal one (`server/core/arrange.py`), and a 'Surround others around this one' group in the Selected panel
- [x] Layer tilt: a per-layer `rot` in degrees (clockwise positive, -180..180, about the feet) in the saved scene, the server export and the editor (Tilt slider, Reset tilt, `,` and `.` keys, Shift = 5 degrees); web/tilt.js holds the shared geometry
- [x] Crowd sets: POST /api/sprites/generate with `variants` (1 to 8 items, each its own pose/action/expression/seed, one character), per-item job results, a crowd-set box in the sprite form (`pose | action | expression` per line)
- [x] Action poses for crowd sprites: club_swing, kick, fist_raised, curled_ground (authored in height units for the portrait sprite canvas; checked in pixel space)
- [x] Backdrop + sprite library: generate through PromptForge or upload
- [x] Cut-out (rembg isnet-anime), Keep main figure, manual eraser with paint-back
- [x] Scene editor: drag, wheel-resize, flip, order, shadow, colour match, opacity; server PNG export
