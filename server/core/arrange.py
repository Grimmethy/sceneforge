"""Arrangements for a scene's layers. Pure functions: a scene dict in, a NEW scene dict out, no Flask, no files."""
import math

# A layer within this distance of the focal's x counts as "exactly in line" for the facing rule. The ring puts layers at 90 and 270 degrees
# on cos(a) of about 1e-16, which is not exactly the focal's x in floating point.
_IN_LINE = 1e-9


def surround(scene, focal, radius=0.2, depth=0.4, arc_start=180.0, arc_end=180.0, depth_scale=0.25, facing="none", aspects=None, min_gap=0.0, scales=None):
    """Fan every layer except `focal` (a layer id) on an ellipse around the focal layer's feet.

    Angle 0 is right of the focal figure, 90 toward the viewer (down the screen), 180 left, 270 behind (up the screen). With arc_start ==
    arc_end the ring is a full circle starting there; otherwise the layers sit in the middles of equal slices of the arc. `radius` is a
    fraction of the scene width, `depth` the ellipse's height as a fraction of its width, `depth_scale` how much bigger the layers nearer
    the viewer are drawn. facing 'right' / 'left' says which way the sprites naturally face: those to the right of the focal are flipped
    (or those to the left, for 'left') so everyone looks toward it; 'none' leaves flip alone. Only x, y, h and flip of the others change;
    the focal is never touched. With `aspects` ({sprite id: width/height}) figures standing on the same row that would overlap
    (x-intervals widened by `min_gap`, a fraction of the scene width; `scales` {sprite id: factor} multiplies h for the box) are pushed apart horizontally, see _spread. Returns the scene with ALL layers sorted by y (stable), so figures further up the screen are behind.
    """
    layers = [dict(ly) for ly in scene["layers"]]
    ids = [ly["id"] for ly in layers]
    if focal not in ids:
        raise ValueError("focal layer %r is not in the scene" % (focal,))
    fl = layers[ids.index(focal)]
    others = [ly for ly in layers if ly is not fl]
    n = len(others)
    W, H = scene["width"], scene["height"]
    rx = radius * W
    ry = rx * depth
    for i, ly in enumerate(others):
        if arc_start == arc_end:
            a = arc_start + 360.0 * i / n
        else:
            a = arc_start + (arc_end - arc_start) * (i + 0.5) / n
        r = math.radians(a)
        ly["x"] = max(0.03, min(0.97, fl["x"] + rx * math.cos(r) / W))
        ly["y"] = max(0.25, min(0.98, fl["y"] + ry * math.sin(r) / H))
        ly["h"] = max(0.02, min(3.0, ly["h"] * (1 + depth_scale * math.sin(r))))
        if facing in ("right", "left") and abs(ly["x"] - fl["x"]) > _IN_LINE:
            to_right = ly["x"] > fl["x"]
            ly["flip"] = to_right if facing == "right" else not to_right
    if aspects is not None:
        _spread(layers, fl, aspects, W, H, min_gap, scales or {})
    out = dict(scene)
    # round before comparing: layers meant to be level (a 0 or 180 degree slot against the focal) differ by ~1e-16 of float noise, which
    # must not decide who is in front; a tie keeps the old list order
    out["layers"] = sorted(layers, key=lambda ly: round(ly["y"], 9))
    return out


_ROW = 0.35      # two figures are on the same row when their feet differ by less than this fraction of the shorter one's h
_PASSES = 80


def _spread(layers, focal, aspects, W, H, min_gap, scales=None):
    """Push apart (horizontally, in place) figures on the same row whose boxes overlap. The focal never moves; clamped to 0.03..0.97, best effort."""
    scales = scales or {}

    def eff(ly):       # the drawn height: layer h times the sprite's scale
        return ly["h"] * scales.get(ly["sprite"], 1.0)

    def half(ly):
        return eff(ly) * H * aspects.get(ly["sprite"], 0.5) / 2.0 / W + min_gap / 2.0
    for _ in range(_PASSES):
        moved = False
        for i, a in enumerate(layers):
            for b in layers[i + 1:]:
                if abs(a["y"] - b["y"]) >= _ROW * min(eff(a), eff(b)):
                    continue
                need = half(a) + half(b)
                d = b["x"] - a["x"]
                over = need - abs(d)
                if over <= 1e-9:
                    continue
                sign = 1.0 if d > 0 else -1.0 if d < 0 else (1.0 if layers.index(b) > layers.index(a) else -1.0)
                if a is focal:
                    b["x"] = max(0.03, min(0.97, b["x"] + sign * over))
                elif b is focal:
                    a["x"] = max(0.03, min(0.97, a["x"] - sign * over))
                else:
                    a["x"] = max(0.03, min(0.97, a["x"] - sign * over / 2))
                    b["x"] = max(0.03, min(0.97, b["x"] + sign * over / 2))
                moved = True
        if not moved:
            break
