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


def split_characters(img, boxes, use_photocraft=True):
    """-> (list of RGBA sprites, one per box in order, whether PhotoCraft outlines were used)."""
    import numpy as np
    from scipy import ndimage
    img = img.convert("RGB")
    boxes = [clamp_box(b, img.size) for b in boxes]
    crops = [pad_box(b, img.size) for b in boxes]
    cuts = cut.cut_out_many([img.crop((x, y, x + w, y + h)) for x, y, w, h in crops])
    cli = cli_path() if use_photocraft and len(boxes) > 1 else None
    masks = [object_mask(img, b, cli) if cli else None for b in boxes]
    used = any(m is not None for m in masks)
    out = []
    for i, (rgba, (x, y, w, h)) in enumerate(zip(cuts, crops)):
        a = np.array(rgba.split()[3])
        for j, m in enumerate(masks):
            if j == i or m is None:
                continue
            others = m & ~masks[i] if masks[i] is not None else m
            a[ndimage.binary_dilation(others[y:y + h, x:x + w], iterations=4)] = 0   # the outline's own soft edge
        rgba = rgba.copy()
        rgba.putalpha(Image.fromarray(a))
        out.append(cut.crop_to_content(cut.keep_main_figure(rgba)))
    return out, used
