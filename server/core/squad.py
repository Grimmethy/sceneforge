"""Squad composer: several member stills (a count each) become ONE group image.

Steps: load each member as RGBA (a member with no transparency has its plain background removed by flood-filling from the image border within a
tolerance: no model, deterministic), scale every figure to the same height, lay the figures out with a preset (row, stagger or triangle; the member with
the largest count goes in the front row, z-order by row), render a PNG with a transparent background, optionally add a white sticker border of N pixels
round the combined silhouette, and make a variant on flat white. The layout (positions, scales, parameters) is saved beside the output so a compose can
be re-run. Same input, same bytes.
"""
import io
import json
import math
import os

import numpy as np
from PIL import Image
from scipy import ndimage

from . import cut, store

PRESETS = ("row", "stagger", "triangle")
MIN_MEMBERS, MAX_MEMBERS, MAX_COUNT, MAX_INSTANCES = 2, 6, 8, 24
FIGURE_HEIGHT = 400            # every figure is scaled to this height before layout (px)
MARGIN = 8
DEFAULTS = {"layout": "row", "spacing": 0.08, "overlap": 0.0, "row_gap": 0.25, "border_px": 0, "tolerance": 24, "size": None}


class SquadError(store.StoreError):
    pass


def extract_subject(img, tolerance=24):
    """RGBA with the plain light background removed. A picture that already has transparency is kept as it is. The background is the colour of the image
    border (its median) and every pixel within `tolerance` of it that is connected to the border becomes transparent. Returns (rgba, extracted: bool).
    Limitation: a subject that touches the border in the background colour, or a busy background, is not extracted cleanly."""
    rgba = img.convert("RGBA")
    a = np.asarray(rgba)
    if a[..., 3].min() < 255:
        return rgba, False
    rgb = a[..., :3].astype(int)
    edge = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    bg = np.median(edge, axis=0)
    near = (np.abs(rgb - bg) <= tolerance).all(axis=2)
    labels, _ = ndimage.label(near)
    border_labels = set(np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))) - {0}
    if not border_labels:
        return rgba, False
    bgmask = np.isin(labels, list(border_labels))
    out = a.copy()
    out[bgmask, 3] = 0
    return Image.fromarray(out, "RGBA"), True


def load_member(ref, roots=()):
    """A member reference -> RGBA image. ref is {"sprite": id} (a stored sprite) or {"path": file} (an image file under the data folder or one of `roots`)."""
    if not isinstance(ref, dict):
        raise SquadError("a member needs an image: {sprite: id} or {path: file}")
    if ref.get("sprite"):
        img = store.load_asset("sprites", ref["sprite"])
        if img is None:
            raise SquadError("no sprite %r" % ref["sprite"])
        return img.convert("RGBA")
    path = ref.get("path")
    if not path or not isinstance(path, str):
        raise SquadError("a member needs an image: {sprite: id} or {path: file}")
    real = os.path.realpath(path)
    allowed = [os.path.realpath(r) for r in (store.DATA,) + tuple(roots)]
    if not any(real == r or real.startswith(r + os.sep) for r in allowed):
        raise SquadError("image paths must be inside the data folder or an allowed image root")
    try:
        return Image.open(real).convert("RGBA")
    except (OSError, ValueError):
        raise SquadError("that is not a readable image: %s" % os.path.basename(real))


def _rows(n, preset):
    """Row sizes from back to front for n figures."""
    if preset == "row" or n == 1:
        return [n]
    if preset == "stagger":
        front = (n + 1) // 2
        return [n - front, front] if n - front else [front]
    r = 1
    while r * (r + 1) // 2 < n:
        r += 1
    sizes, left, k = [], n, r
    while left > 0:
        take = min(k, left)
        sizes.append(take)
        left -= take
        k -= 1
    return sizes[::-1]


def layout(members, preset="row", spacing=0.08, overlap=0.0, row_gap=0.25):
    """Deterministic placements. members: [{"count": int, "ratio": width/height}] in the caller's order. Returns (placements, rows): each placement is
    {member, copy, x, y, w, h, z} with x, y the top-left corner in layout units where every figure is FIGURE_HEIGHT tall and the front row stands on y = 0."""
    if preset not in PRESETS:
        raise SquadError("layout must be one of %s" % ", ".join(PRESETS))
    if not 0 <= overlap <= 0.6 or not 0 <= spacing <= 1 or not 0 <= row_gap <= 1:
        raise SquadError("spacing 0-1, overlap 0-0.6 and row_gap 0-1")
    figures = []
    for mi in sorted(range(len(members)), key=lambda i: (-members[i]["count"], i)):          # the biggest count stands in front
        figures += [(mi, c) for c in range(members[mi]["count"])]
    sizes = _rows(len(figures), preset)
    rows, k = [], 0
    for size in sizes[::-1]:                                                                   # front row first, from the count-ordered figures
        rows.append(figures[k:k + size]); k += size
    rows = rows[::-1]                                                                          # back to front again
    placements, out_rows = [], []
    for ri, row in enumerate(rows):
        row = sorted(row)                                                                      # left to right by member, then copy
        widths = [FIGURE_HEIGHT * members[mi]["ratio"] for mi, _ in row]
        gap = spacing * FIGURE_HEIGHT
        steps = [widths[i] * (1 - overlap) + gap for i in range(len(row) - 1)]
        total = widths[-1] + sum(steps)
        shift = (steps[0] / 2 if steps else 0) if preset == "stagger" and ri < len(rows) - 1 else 0
        left, y = -total / 2 + shift, -(len(rows) - 1 - ri) * row_gap * FIGURE_HEIGHT - FIGURE_HEIGHT
        out_rows.append(len(row))
        for i, (mi, c) in enumerate(row):
            placements.append({"member": mi, "copy": c, "x": round(left, 3), "y": round(y, 3), "w": round(widths[i], 3), "h": FIGURE_HEIGHT, "z": ri * 100 + i})
            left += steps[i] if i < len(steps) else 0
    return placements, out_rows


def _canvas_box(placements, pad):
    x0 = min(p["x"] for p in placements) - pad
    y0 = min(p["y"] for p in placements) - pad
    x1 = max(p["x"] + p["w"] for p in placements) + pad
    y1 = max(p["y"] + p["h"] for p in placements) + pad
    return x0, y0, x1, y1


def render(figures, placements, border_px=0, size=None):
    """(transparent RGBA, white-background RGB) for the placed figures. figures[i] is the RGBA cut-out of member i, cropped to its content."""
    pad = MARGIN + border_px
    x0, y0, x1, y1 = _canvas_box(placements, pad)
    W, H = int(math.ceil(x1 - x0)), int(math.ceil(y1 - y0))
    canvas = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for p in sorted(placements, key=lambda q: q["z"]):
        fig = figures[p["member"]].resize((max(1, int(round(p["w"]))), p["h"]), Image.LANCZOS)
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        layer.paste(fig, (int(round(p["x"] - x0)), int(round(p["y"] - y0))))
        canvas = Image.alpha_composite(canvas, layer)
    if size:
        scale = size / max(W, H)
        canvas = canvas.resize((max(1, int(round(W * scale))), max(1, int(round(H * scale)))), Image.LANCZOS)
        border_px = int(round(border_px * scale))
    if border_px > 0:
        alpha = np.asarray(canvas)[..., 3] > 0
        near = ndimage.distance_transform_edt(~alpha) <= border_px
        edge = np.zeros(canvas.size[::-1] + (4,), dtype=np.uint8)
        edge[near] = (255, 255, 255, 255)
        canvas = Image.alpha_composite(Image.fromarray(edge, "RGBA"), canvas)
    white = Image.new("RGBA", canvas.size, (255, 255, 255, 255))
    return canvas, Image.alpha_composite(white, canvas).convert("RGB")


def to_png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=False, compress_level=6)
    return buf.getvalue()


def compose(spec, roots=()):
    """spec: {members: [{sprite|path, count}], layout, spacing, overlap, row_gap, border_px, tolerance, size}. Returns (transparent png bytes, white png bytes, meta)."""
    if not isinstance(spec, dict):
        raise SquadError("send a JSON object")
    members = spec.get("members")
    if not isinstance(members, list) or not MIN_MEMBERS <= len(members) <= MAX_MEMBERS:
        raise SquadError("send %d to %d members" % (MIN_MEMBERS, MAX_MEMBERS))
    opts = {k: spec.get(k, v) for k, v in DEFAULTS.items()}
    for k in ("spacing", "overlap", "row_gap", "tolerance"):
        if isinstance(opts[k], bool) or not isinstance(opts[k], (int, float)):
            raise SquadError("%s must be a number" % k)
    if isinstance(opts["border_px"], bool) or not isinstance(opts["border_px"], int) or not 0 <= opts["border_px"] <= 200:
        raise SquadError("border_px must be a whole number from 0 to 200")
    if opts["size"] is not None and (isinstance(opts["size"], bool) or not isinstance(opts["size"], int) or not 64 <= opts["size"] <= 4096):
        raise SquadError("size must be a whole number from 64 to 4096")
    if not 0 <= opts["tolerance"] <= 128:
        raise SquadError("tolerance must be from 0 to 128")
    counts, figures, extracted = [], [], []
    for i, m in enumerate(members):
        c = m.get("count", 1) if isinstance(m, dict) else None
        if isinstance(c, bool) or not isinstance(c, int) or not 1 <= c <= MAX_COUNT:
            raise SquadError("member %d: count must be a whole number from 1 to %d" % (i + 1, MAX_COUNT))
        counts.append(c)
        fig, was = extract_subject(load_member(m, roots), opts["tolerance"])
        try:
            figures.append(cut.crop_to_content(fig)); extracted.append(was)
        except ValueError:
            raise SquadError("member %d has nothing left after removing its background" % (i + 1))
    if sum(counts) > MAX_INSTANCES:
        raise SquadError("at most %d figures in all" % MAX_INSTANCES)
    info = [{"count": c, "ratio": f.size[0] / f.size[1]} for c, f in zip(counts, figures)]
    placements, rows = layout(info, opts["layout"], opts["spacing"], opts["overlap"], opts["row_gap"])
    clear, white = render(figures, placements, opts["border_px"], opts["size"])
    meta = {"params": {**opts, "members": [{k: m[k] for k in ("sprite", "path", "count") if k in m} for m in members]},
            "rows": rows, "extracted": extracted, "placements": placements, "width": clear.size[0], "height": clear.size[1]}
    return to_png(clear), to_png(white), meta


def save(png, white_png, meta, name=None):
    """Write the outputs and the layout metadata under data/squads/<id>.png, <id>_white.png and <id>.json. Returns the id."""
    sid = store.new_id(name or "squad")
    d = store._dir("squads")
    for suffix, blob in ((".png", png), ("_white.png", white_png)):
        with open(os.path.join(d, sid + suffix), "wb") as fh:
            fh.write(blob)
    store._write_json(os.path.join(d, sid + ".json"), {"id": sid, **meta})
    return sid


def read(sid, variant=None):
    """(bytes, content type) of a saved squad image, or the layout metadata for variant "layout". Raises SquadError when it does not exist."""
    store.check_id(sid)
    d = os.path.join(store.DATA, "squads")
    path = os.path.join(d, sid + ("_white.png" if variant == "white" else ".json" if variant == "layout" else ".png"))
    if not os.path.isfile(path):
        raise SquadError("no such squad")
    with open(path, "rb") as fh:
        return fh.read(), ("application/json" if variant == "layout" else "image/png")
