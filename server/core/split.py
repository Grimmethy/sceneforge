"""Split one image holding several characters into one sprite each.

Per character box: crop (with some margin) -> rembg cut-out, which keeps thin props and hats. Where
characters overlap, the neighbour's pixels leak into the crop; PhotoCraft's Object Selection (headless
`photocraft-cli`, rect mode, no GPU) gives each character's own outline, and a neighbour's outline is
subtracted from a crop. Without the CLI the split still works, only the overlaps stay rough."""

import glob
import json
import os
import subprocess
import tempfile

from PIL import Image

from . import cut

DEFAULT_CLI = "/media/model-cache/github/photocraft-trial/app/*/bin/photocraft-cli"


def cli_path():
    p = os.environ.get("PHOTOCRAFT_CLI")
    if p:
        return p if os.path.isfile(p) else None
    hits = sorted(glob.glob(DEFAULT_CLI))
    return hits[-1] if hits else None


def clamp_box(box, size):
    x, y, w, h = [int(round(float(v))) for v in box]
    W, H = size
    x0, y0 = max(0, min(W - 1, x)), max(0, min(H - 1, y))
    x1, y1 = max(x0 + 1, min(W, x + w)), max(y0 + 1, min(H, y + h))
    if x1 - x0 < 8 or y1 - y0 < 8:
        raise ValueError("a box is too small to hold a character")
    return x0, y0, x1 - x0, y1 - y0


def pad_box(box, size, frac=0.08):
    x, y, w, h = box
    px, py = int(w * frac), int(h * frac)
    return clamp_box((x - px, y - py, w + 2 * px, h + 2 * py), size)


def object_mask(img, box, cli):
    """Bool array (H, W): PhotoCraft's Object Selection inside `box`, or None when it selected nothing."""
    import numpy as np
    with tempfile.TemporaryDirectory(prefix="sf-pc-") as d:
        src, out = os.path.join(d, "in.png"), os.path.join(d, "out.png")
        img.convert("RGB").save(src, "PNG")
        r = subprocess.run([cli, "run", src, "--cmd", "select.object", "--params", json.dumps({"rect": list(box)}),
                            "--cmd", "layer.new.layerViaCopy", "--cmd", "layer.showOnly", "--out", out],
                           capture_output=True, text=True, timeout=90)
        if r.returncode != 0 or '"selected":true' not in r.stdout or not os.path.isfile(out):
            return None
        return np.array(Image.open(out).convert("RGBA").split()[3]) > 128


def detect_boxes(img, min_frac=0.004, grow=6):
    """Auto-propose one box per separate figure (touching characters come out as one box: draw those by hand)."""
    import numpy as np
    from scipy import ndimage
    a = np.array(cut.cut_out(img).split()[3]) > 24
    lab, n = ndimage.label(ndimage.binary_dilation(a, iterations=grow))
    boxes = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if (a & (lab == i)).sum() < min_frac * a.size:
            continue
        ys, xs = sl
        boxes.append([xs.start, ys.start, xs.stop - xs.start, ys.stop - ys.start])
    return sorted(boxes)


def parse_boxes(boxes, size):
    """[[x, y, w, h(, character)], ...] -> [(clamped box, character key)]. A box without a character number is its
    own character; boxes sharing a number are parts of one character (the first is its main box)."""
    out = []
    for n, b in enumerate(boxes):
        if len(b) not in (4, 5):
            raise ValueError("a box is [x, y, w, h] or [x, y, w, h, character]")
        key = str(int(b[4])) if len(b) == 5 and b[4] is not None else "_%d" % n
        out.append((clamp_box(b[:4], size), key))
    return out


def keep_owned(a, own, share=0.3):
    """Alpha with the blobs that are NOT mostly inside the character's own outline removed (junk from a neighbour's
    crop). A blob cut off from the body by an overlapping character (legs behind someone's torso) stays, which
    cut.keep_main_figure alone would throw away as 'not the main figure'."""
    import numpy as np
    from scipy import ndimage
    lab, n = ndimage.label(a > 24)
    if n <= 1:
        return a
    sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
    inside = ndimage.sum(own, lab, range(1, n + 1))
    keep = np.zeros(n + 1, bool)
    keep[1:] = inside >= share * sizes
    keep[1 + int(np.argmax(sizes))] = True
    return (a * keep[lab]).astype(a.dtype)


def split_characters(img, boxes, use_photocraft=True):
    """-> (list of RGBA sprites, one per character in order of first appearance, whether PhotoCraft was used).

    A character with several boxes is the union of its parts. The EXTRA parts (every box after the first) CLAIM their
    pixels: whatever PhotoCraft outlines inside them is removed from every other character, even where that other
    character's own outline also covers it (a goat's head drawn in front of a pig's legs)."""
    import numpy as np
    from scipy import ndimage
    img = img.convert("RGB")
    W, H = img.size
    items = parse_boxes(boxes, img.size)
    crops = [pad_box(b, img.size) for b, _ in items]
    cuts = cut.cut_out_many([img.crop((x, y, x + w, y + h)) for x, y, w, h in crops])
    cli = cli_path() if use_photocraft and len(items) > 1 else None
    masks = [object_mask(img, b, cli) if cli else None for b, _ in items]
    for k, ((bx, by, bw, bh), m) in enumerate(zip(crops, masks)):     # an outline can spill past its box: keep it inside
        if m is not None:
            inside = np.zeros_like(m)
            inside[by:by + bh, bx:bx + bw] = True
            masks[k] = m & inside
    used = any(m is not None for m in masks)
    groups = {}
    for idx, (_, key) in enumerate(items):
        groups.setdefault(key, []).append(idx)
    alpha, own, claim = {}, {}, {}
    for key, idxs in groups.items():
        a, o, c = np.zeros((H, W), np.uint8), None, None
        for n, idx in enumerate(idxs):
            x, y, w, h = crops[idx]
            a[y:y + h, x:x + w] = np.maximum(a[y:y + h, x:x + w], np.array(cuts[idx].split()[3]))
            m = masks[idx]
            if m is not None:
                o = m if o is None else (o | m)
            if len(idxs) > 1:                       # a character drawn with parts is in front of whatever it overlaps
                bx, by, bw, bh = items[idx][0]
                rect = np.zeros((H, W), bool)
                rect[by:by + bh, bx:bx + bw] = True
                m = rect if m is None else (m & rect)   # Object Selection can spill past its box: a claim stays inside it
                c = m if c is None else (c | m)
        alpha[key], own[key], claim[key] = a, o, c
    out = []
    for key in groups:
        a = alpha[key]
        for other in groups:
            if other == key:
                continue
            if own[other] is not None:
                others = own[other] & ~own[key] if own[key] is not None else own[other]
                a[ndimage.binary_dilation(others, iterations=4)] = 0     # the outline's own soft edge
            if claim[other] is not None:
                a[ndimage.binary_dilation(claim[other], iterations=2)] = 0
        rgba = img.convert("RGBA")
        if own[key] is not None:
            a = keep_owned(a, own[key])
        rgba.putalpha(Image.fromarray(a))
        out.append(cut.crop_to_content(cut.keep_main_figure(rgba, keep_owned_blobs=own[key] is not None)))
    return out, used
