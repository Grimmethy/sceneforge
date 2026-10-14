"""Arrangements for a scene's layers. Pure functions: a scene dict in, a NEW scene dict out, no Flask, no files."""
import math

# A layer within this distance of the focal's x counts as "exactly in line" for the facing rule. The ring puts layers at 90 and 270 degrees
# on cos(a) of about 1e-16, which is not exactly the focal's x in floating point.
_IN_LINE = 1e-9


def surround(scene, focal, radius=0.2, depth=0.4, arc_start=180.0, arc_end=180.0, depth_scale=0.25, facing="none"):
    """Fan every layer except `focal` (a layer id) on an ellipse around the focal layer's feet.

    Angle 0 is right of the focal figure, 90 toward the viewer (down the screen), 180 left, 270 behind (up the screen). With arc_start ==
    arc_end the ring is a full circle starting there; otherwise the layers sit in the middles of equal slices of the arc. `radius` is a
    fraction of the scene width, `depth` the ellipse's height as a fraction of its width, `depth_scale` how much bigger the layers nearer
    the viewer are drawn. facing 'right' / 'left' says which way the sprites naturally face: those to the right of the focal are flipped
    (or those to the left, for 'left') so everyone looks toward it; 'none' leaves flip alone. Only x, y, h and flip of the others change;
    the focal is never touched. Returns the scene with ALL layers sorted by y (stable), so figures further up the screen are behind.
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
    out = dict(scene)
    # round before comparing: layers meant to be level (a 0 or 180 degree slot against the focal) differ by ~1e-16 of float noise, which
    # must not decide who is in front; a tie keeps the old list order
    # round before comparing: layers meant to be level (a 0 or 180 degree slot against the focal) differ by ~1e-16 of float noise, which
    # must not decide who is in front; a tie keeps the old list order
    out["layers"] = sorted(layers, key=lambda ly: round(ly["y"], 9))
    return out
