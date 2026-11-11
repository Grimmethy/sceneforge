"""Onomatopoeia banners drawn as an overlay layer. Lettering is NEVER produced by an image model: it is set here with PIL.

render_banner(text, style, seed, height_px) returns an RGBA image of the text on a ribbon, burst or scroll shape. The same text, style and
seed always give identical pixels; `style['wobble']` (0..1) is how far the outline is jittered, from a random generator seeded by those three.
A banner scene layer is {id, type: 'banner', text, style, x, y, h, rotation, seed}: x, y is the CENTRE of the banner as a fraction of the
scene, h its height as a fraction of the scene height, rotation degrees clockwise.
"""
import json
import math
import os
import random

from PIL import Image, ImageDraw, ImageFont

SHAPES = ("ribbon", "burst", "scroll")
_HERE = os.path.dirname(os.path.abspath(__file__))
STYLES_PATH = os.path.join(_HERE, "banner_styles.json")
_FALLBACK_FONTS = ("DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                   "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf")
_SS = 2            # drawn at twice the size, then reduced, for smooth edges
MAX_W = 4096
_PAD = {"ribbon": 0.55, "burst": 0.7, "scroll": 0.75}     # side room per shape, in banner heights


def default_styles():
    with open(STYLES_PATH, encoding="utf-8") as fh:
        return json.load(fh)


def _hex(c):
    c = str(c).lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def check_style(style):
    """The style cleaned to the contract's fields, or ValueError."""
    if not isinstance(style, dict):
        raise ValueError("style must be an object")
    if style.get("shape") not in SHAPES:
        raise ValueError("style shape must be one of %s" % ", ".join(SHAPES))
    out = {"id": str(style.get("id") or "custom")[:40], "name": str(style.get("name") or style.get("id") or "custom")[:60],
           "shape": style["shape"], "font": str(style.get("font") or "")[:120]}
    for k in ("fill", "outline"):
        v = style.get(k)
        if not (isinstance(v, str) and len(v) == 7 and v[0] == "#"):
            raise ValueError("style %s must be #rrggbb" % k)
        _hex(v)
        out[k] = v
    w = float(style.get("wobble", 0.0))
    if not math.isfinite(w):
        raise ValueError("style wobble must be a number")
    out["wobble"] = max(0.0, min(1.0, w))
    return out


def _font(name, size):
    for cand in ([name] if name else []) + list(_FALLBACK_FONTS):
        try:
            return ImageFont.truetype(cand, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _measure(text, style, height_px):
    """(font size, banner width, text width, text height): the largest size whose banner stays within MAX_W."""
    size = int(height_px * 0.42)
    pad = height_px * _PAD[style["shape"]]
    while True:
        f = _font(style["font"], size * _SS)
        l, t, r, b = ImageDraw.Draw(Image.new("L", (1, 1))).textbbox((0, 0), text, font=f, stroke_width=_SS * 2)
        tw, th = (r - l) / _SS, (b - t) / _SS
        width = int(math.ceil(tw + 2 * pad))
        if width <= MAX_W or size <= 6:
            return size, max(width, height_px), tw, th
        size = max(6, int(size * MAX_W / width * 0.97))


def layout(text, style, height_px=256):
    """(width, height, text box) of the banner image: the size render_banner makes and the (l, t, r, b) the lettering occupies."""
    style = check_style(style)
    height_px = max(16, int(height_px))
    _, width, tw, th = _measure(str(text) or " ", style, height_px)
    box = (int((width - tw) / 2), int((height_px - th) / 2), int((width + tw) / 2), int((height_px + th) / 2))
    return width, height_px, box


def _jitter(rng, pts, amount):
    return [(x + rng.uniform(-amount, amount), y + rng.uniform(-amount, amount)) for x, y in pts]


def _ribbon(d, W, H, fill, outline, rng, amt, lw):
    tail = H * 0.34
    top, bot = H * 0.18, H * 0.82
    inner_l, inner_r = tail, W - tail
    n = 14

    def edge(y0, sign):
        return [(inner_l + (inner_r - inner_l) * i / n, y0 + sign * H * 0.05 * math.sin(math.pi * i / n)) for i in range(n + 1)]
    up, down = edge(top, -1), edge(bot, 1)
    band = _jitter(rng, up + down[::-1], amt)
    for side in (0, 1):
        x0 = 0 if side == 0 else W
        xi = inner_l if side == 0 else inner_r
        ty, by = top + H * 0.10, bot + H * 0.10
        notch = tail * 0.45 * (1 if side == 0 else -1)
        tailpts = _jitter(rng, [(x0, ty), (xi + (tail * 0.3 if side == 0 else -tail * 0.3), ty), (xi + (tail * 0.3 if side == 0 else -tail * 0.3), by),
                                (x0, by), (x0 + notch, (ty + by) / 2)], amt)
        d.polygon(tailpts, fill=tuple(int(c * 0.78) for c in fill), outline=outline, width=lw)
    d.polygon(band, fill=fill, outline=outline, width=lw)


def _burst(d, W, H, fill, outline, rng, amt, lw):
    spikes = max(12, min(24, int(W / H * 4)))
    cx, cy = W / 2, H / 2
    pts = []
    for i in range(spikes * 2):
        a = math.pi * i / spikes
        k = 1.0 if i % 2 == 0 else 0.8
        pts.append((cx + math.cos(a) * W / 2 * k, cy + math.sin(a) * H / 2 * k))
    d.polygon(_jitter(rng, pts, amt), fill=fill, outline=outline, width=lw)


def _scroll(d, W, H, fill, outline, rng, amt, lw):
    r = H * 0.2
    body = _jitter(rng, [(r * 1.6, H * 0.14), (W - r * 1.6, H * 0.14), (W - r * 1.6, H * 0.86), (r * 1.6, H * 0.86)], amt)
    d.polygon(body, fill=fill, outline=outline, width=lw)
    for cx in (r * 1.6, W - r * 1.6):
        d.ellipse((cx - r, H * 0.08, cx + r, H * 0.92), fill=tuple(int(c * 0.85) for c in fill), outline=outline, width=lw)
        d.ellipse((cx - r * 0.45, H * 0.3, cx + r * 0.45, H * 0.7), outline=outline, width=lw)


_DRAW = {"ribbon": _ribbon, "burst": _burst, "scroll": _scroll}


def render_banner(text, style, seed=0, height_px=256):
    """The banner as an RGBA image (see the module doc). Deterministic: same text, style and seed give identical pixels."""
    style = check_style(style)
    text = str(text) or " "
    H = max(16, int(height_px))
    size, W, _, _ = _measure(text, style, H)
    rng = random.Random("%s|%s|%s|%s" % (text, json.dumps(style, sort_keys=True), int(seed), H))
    img = Image.new("RGBA", (W * _SS, H * _SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill, outline = _hex(style["fill"]), _hex(style["outline"])
    amt = style["wobble"] * H * _SS * 0.035
    _DRAW[style["shape"]](d, W * _SS, H * _SS, fill, outline, rng, amt, max(2, int(H * _SS * 0.03)))
    d.text((W * _SS / 2, H * _SS / 2), text, font=_font(style["font"], size * _SS), fill=outline, anchor="mm", stroke_width=_SS, stroke_fill=outline)
    return img.resize((W, H), Image.LANCZOS)


def paste_banner(frame, layer):
    """Draw a cleaned banner layer onto `frame` (an RGB image) in place."""
    W, H = frame.size
    hpx = max(8, int(layer["h"] * H))
    img = render_banner(layer["text"], layer["style"], layer.get("seed", 0), hpx)
    if layer.get("rotation"):
        img = img.rotate(-layer["rotation"], expand=True, resample=Image.BICUBIC)
    frame.paste(img, (int(layer["x"] * W - img.width / 2), int(layer["y"] * H - img.height / 2)), img)
