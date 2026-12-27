"""Split one image holding several characters into one sprite each.

Per character box: crop (with some margin) -> rembg cut-out, which keeps thin props and hats. Where
characters overlap, the neighbour's pixels leak into the crop; PhotoCraft's Object Selection (headless
`photocraft-cli`, rect mode, no GPU) gives each character's own outline, and a neighbour's outline is
subtracted from a crop. Without the CLI the split still works, only the overlaps stay rough."""

import glob
import json
import os
import subprocess
import sys
import tempfile

from PIL import Image

from . import cut

# Optional tools are looked for beside this repo; PHOTOCRAFT_CLI and COMFYUI_DIR override that.
SIBLINGS = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
DEFAULT_CLI = os.path.join(glob.escape(SIBLINGS), "photocraft-trial", "app", "*", "bin", "photocraft-cli")


def cli_path():
    p = os.environ.get("PHOTOCRAFT_CLI")
    if p:
        return p if os.path.isfile(p) else None
    hits = sorted(glob.glob(DEFAULT_CLI))
    return hits[-1] if hits else None


def flat_rgb(img):
    """RGB with any transparency flattened onto WHITE (convert("RGB") would show whatever colour is stored under
    the transparent pixels, which changes what the cut-out and OpenPose see)."""
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        bg = Image.new("RGB", rgba.size, (255, 255, 255))
        bg.paste(rgba, (0, 0), rgba)
        return bg
    return img.convert("RGB")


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
        flat_rgb(img).save(src, "PNG")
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
    a = np.array(cut.cut_out(flat_rgb(img)).split()[3]) > 24
    lab, n = ndimage.label(ndimage.binary_dilation(a, iterations=grow))
    boxes = []
    for i, sl in enumerate(ndimage.find_objects(lab), 1):
        if (a & (lab == i)).sum() < min_frac * a.size:
            continue
        ys, xs = sl
        boxes.append([xs.start, ys.start, xs.stop - xs.start, ys.stop - ys.start])
    return sorted(boxes)


COMFY_DIR = os.environ.get("COMFYUI_DIR") or next(
    (p for p in (os.path.join(SIBLINGS, "TheAgent", "app", "tools", "ComfyUI"), os.path.join(SIBLINGS, "ComfyUI")) if os.path.isdir(p)),
    os.path.join(SIBLINGS, "ComfyUI"))
OPENPOSE_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "openpose_people.py")


def comfy_python():
    p = os.environ.get("COMFYUI_PYTHON") or os.path.join(COMFY_DIR, ".venv", "bin", "python")
    return p if os.path.isfile(p) else None


def people_to_boxes(people, size, min_parts=4):
    """OpenPose people ({"kps": 18 x [x, y, score] | None}) -> [[x, y, w, h], ...] boxes to start from, left to right.

    Only heads and shoulders are usually visible in a crowd, so the box is the keypoints' box grown by the head size:
    a little above, wide enough for the arms, and well below the last visible point (the body goes on behind the next
    person or the desk). The user adjusts them; they are a starting point, not an outline."""
    W, H = size
    boxes = []
    for p in people:
        pts = [k for k in p.get("kps", []) if k]
        if len(pts) < min_parts:
            continue
        xs, ys = [k[0] for k in pts], [k[1] for k in pts]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        nose, neck = p["kps"][0], p["kps"][1]
        head = ((nose[0] - neck[0]) ** 2 + (nose[1] - neck[1]) ** 2) ** 0.5 if nose and neck else 0
        head = max(head, 0.18 * (y1 - y0), 0.06 * H)
        w_pad, top_pad = 0.45 * head + 0.12 * (x1 - x0), 0.9 * head
        bottom_pad = max(0.35 * (y1 - y0), 1.6 * head)
        bx0, by0 = max(0, x0 - w_pad), max(0, y0 - top_pad)
        bx1, by1 = min(W, x1 + w_pad), min(H, y1 + bottom_pad)
        if bx1 - bx0 >= 8 and by1 - by0 >= 8:
            boxes.append([int(bx0), int(by0), int(bx1 - bx0), int(by1 - by0)])
    return sorted(boxes)


def detect_people(img, timeout=600):
    """Boxes for the people in `img` from OpenPose (ComfyUI's controlnet_aux model, on the CPU: a minute or two).
    ValueError when ComfyUI's Python or the script is not there."""
    py = comfy_python()
    if not py or not os.path.isfile(OPENPOSE_SCRIPT):
        raise ValueError("people detection needs ComfyUI's Python and its controlnet_aux OpenPose model (COMFYUI_DIR)")
    with tempfile.TemporaryDirectory(prefix="sf-pose-") as d:
        src = os.path.join(d, "in.png")
        flat_rgb(img).save(src, "PNG")
        env = dict(os.environ, CUDA_VISIBLE_DEVICES="", COMFYUI_DIR=COMFY_DIR)    # CPU only: never touches the shared GPU
        r = subprocess.run([py, OPENPOSE_SCRIPT, src], capture_output=True, text=True, timeout=timeout, env=env)
    if r.returncode != 0:
        raise ValueError("OpenPose failed: " + (r.stderr.strip().splitlines() or ["no output"])[-1][:200])
    try:
        data = json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise ValueError("OpenPose returned nothing readable")
    return people_to_boxes(data["people"], img.size)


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
    """-> (list with one RGBA sprite per character in order of first appearance, None where nothing was left of a
    character, whether PhotoCraft was used).

    A character with several boxes is the union of its parts. The EXTRA parts (every box after the first) CLAIM their
    pixels: whatever PhotoCraft outlines inside them is removed from every other character, even where that other
    character's own outline also covers it (a goat's head drawn in front of a pig's legs)."""
    import numpy as np
    from scipy import ndimage
    img = flat_rgb(img)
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
        try:
            out.append(cut.crop_to_content(cut.keep_main_figure(rgba, keep_owned_blobs=own[key] is not None)))
        except ValueError:          # nothing left (the other characters' outlines covered all of it): skip, do not lose the rest
            out.append(None)
    return out, used


OVERLAP_FRACTION = 0.05     # a box overlapping another character's box by more than this share of the smaller box is flagged
MIN_BLOB_FRACTION = 0.15    # a separate alpha blob at least this share of the largest one counts as a second subject


def flag_multi_subject(boxes, masks):
    """Flag sprites that probably hold more than one subject. Pure: no model calls.

    boxes: [[x, y, w, h, character], ...]. masks: 2D alpha arrays aligned by index with boxes (masks[i] belongs to
    boxes[i]); a None or short masks list skips the component check for the missing entries.

    -> [{"character": n, "reasons": [...]}] sorted by character, only for flagged characters; [] when clean.
    Reasons: "overlaps character N" (a box overlaps another character's box by more than OVERLAP_FRACTION of the
    smaller box) and "multiple_components" (the alpha has more than one blob >= MIN_BLOB_FRACTION of the largest)."""
    import numpy as np
    from scipy import ndimage

    reasons = {}

    def add(ch, reason):
        lst = reasons.setdefault(ch, [])
        if reason not in lst:
            lst.append(reason)

    items = [(int(b[4]), [float(v) for v in b[:4]]) for b in boxes]
    for i, (ci, bi) in enumerate(items):
        for j in range(i + 1, len(items)):
            cj, bj = items[j]
            if ci == cj:
                continue
            x0, y0 = max(bi[0], bj[0]), max(bi[1], bj[1])
            x1 = min(bi[0] + bi[2], bj[0] + bj[2])
            y1 = min(bi[1] + bi[3], bj[1] + bj[3])
            inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
            smaller = min(bi[2] * bi[3], bj[2] * bj[3])
            if smaller <= 0 or inter <= 0:
                continue
            if inter / smaller > OVERLAP_FRACTION:
                add(ci, "overlaps character %d" % cj)
                add(cj, "overlaps character %d" % ci)

    for k, (ch, _) in enumerate(items):
        if masks is None or k >= len(masks) or masks[k] is None:
            continue
        a = np.asarray(masks[k]) > 0
        if not a.any():
            continue
        lab, n = ndimage.label(a)          # default structuring element: 4-connected
        sizes = np.bincount(lab.ravel())[1:]
        big = int(np.sum(sizes >= MIN_BLOB_FRACTION * sizes.max()))
        if big > 1:
            add(ch, "multiple_components")

    return [{"character": ch, "reasons": reasons[ch]} for ch in sorted(reasons)]
