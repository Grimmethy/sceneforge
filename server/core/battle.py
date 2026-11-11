"""Pokemon-style battle stage. Pure functions like arrange.py: a scene dict in, a NEW scene dict out, no Flask, no files.

The near side (up to three layers) stands lower-left, drawn larger and showing its BACK; the far side (up to three) stands upper-right,
drawn smaller and showing its FRONT. Positions are fractions of the scene width and height, like arrange.py.

A layer may carry `view` ('front' or 'back'; default 'front') and, when the character has art for each view, `views`
{'front': sprite id, 'back': sprite id}. battle_stage sets the layer's `view` and points `sprite` at the matching art; a missing view falls
back to the other one and the layer then carries `view_fallback: true`. A layer without `views` keeps its sprite (the store keeps one
sprite per asset) and still gets the view, with no fallback flag.
"""

VIEWS = ("front", "back")
MAX_PER_SIDE = 3

# Where each side stands: x centres by count, and the row (y is the feet, as for every layer).
_NEAR_X = {1: (0.24,), 2: (0.16, 0.34), 3: (0.12, 0.26, 0.40)}
_FAR_X = {1: (0.74,), 2: (0.66, 0.84), 3: (0.60, 0.74, 0.88)}
_NEAR_Y = 0.97
_FAR_Y = 0.55


def _pick_sprite(layer, view):
    """(sprite id, fell_back) for `view`; fell_back is True only when the layer has `views` and lacks this one."""
    views = layer.get("views")
    if not isinstance(views, dict) or not views:
        return layer["sprite"], False
    if views.get(view):
        return views[view], False
    other = "front" if view == "back" else "back"
    if views.get(other):
        return views[other], True
    return layer["sprite"], False


def _check_side(name, ids):
    if len(ids) > MAX_PER_SIDE:
        raise ValueError("at most %d layers per side, %s has %d" % (MAX_PER_SIDE, name, len(ids)))
    if len(set(ids)) != len(ids):
        raise ValueError("%s lists a layer twice" % name)


def battle_stage(scene, near_ids, far_ids, depth_scale=0.25):
    """Arrange `near_ids` (lower-left, larger, view 'back') and `far_ids` (upper-right, smaller, view 'front').

    `depth_scale` is how much larger the near side is drawn and how much smaller the far side: h is multiplied by (1 + depth_scale)
    near and (1 - depth_scale) far. Only x, y, h, flip, view, sprite (when the layer has `views`) and view_fallback change, and only
    on the listed layers. Returns a NEW scene with ALL layers sorted by y (stable), so the far side is drawn behind the near side.
    Raises ValueError: more than three on a side, an id listed twice or on both sides, an id not in the scene, depth_scale outside 0..0.9.
    """
    near_ids, far_ids = list(near_ids), list(far_ids)
    _check_side("near", near_ids)
    _check_side("far", far_ids)
    both = set(near_ids) & set(far_ids)
    if both:
        raise ValueError("layer %r is on both sides" % sorted(both)[0])
    if not 0 <= depth_scale <= 0.9:
        raise ValueError("depth_scale must be between 0 and 0.9")
    layers = [dict(ly) for ly in scene["layers"]]
    by_id = {ly["id"]: ly for ly in layers}
    for lid in near_ids + far_ids:
        if lid not in by_id:
            raise ValueError("layer %r is not in the scene" % (lid,))
    for ids, xs, y, k, view in ((near_ids, _NEAR_X, _NEAR_Y, 1 + depth_scale, "back"),
                                (far_ids, _FAR_X, _FAR_Y, 1 - depth_scale, "front")):
        for i, lid in enumerate(ids):
            ly = by_id[lid]
            ly["x"], ly["y"] = xs[len(ids)][i], y
            ly["h"] = max(0.02, min(3.0, ly["h"] * k))
            ly["flip"] = False                  # the art for each view already faces the right way
            ly["view"] = view
            ly["sprite"], fell_back = _pick_sprite(ly, view)
            if fell_back:
                ly["view_fallback"] = True
            else:
                ly.pop("view_fallback", None)
    out = dict(scene)
    out["layers"] = sorted(layers, key=lambda ly: ly["y"])
    return out
