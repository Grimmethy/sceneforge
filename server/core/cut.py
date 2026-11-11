"""Cut-out and clean-up of sprites (rembg isnet-anime), plus the compositor.

The same arithmetic is mirrored by the browser preview in web/app.js: feet on (x, y), height h
as a fraction of the frame, optional flip, a soft contact shadow, and a pull of the sprite's colour
toward the backdrop's average (`tint`).
"""

import io
import math
import os

from PIL import Image, ImageDraw, ImageFilter

from . import banner, store


def load(data):
    return Image.open(io.BytesIO(data))


def to_png(img):
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def monochrome(rgba, contrast=1.2):
    """A black-and-white copy of an RGBA sprite: luminance greyscale with contrast about mid grey, the alpha channel kept exactly."""
    rgba = rgba.convert("RGBA")
    grey = rgba.convert("L").point(lambda v: max(0, min(255, int(round((v - 128) * contrast + 128)))))
    out = Image.merge("RGBA", (grey, grey, grey, rgba.split()[3]))
    return out


def cut_out(img):
    """RGB on a plain ground -> RGBA with the character alone."""
    return cut_out_many([img])[0]


def cut_out_many(imgs):
    """cut_out for several images with ONE model session (loading it is the slow part).

    The ONNX session is NOT kept between calls: it holds ~1.2 GB of RAM, and this box shares 20 GB
    with ComfyUI and Ollama (PromptForge refuses to generate below 2 GB available)."""
    import gc
    from rembg import new_session, remove
    os.environ.setdefault("U2NET_HOME", os.path.join(store.ROOT, ".models"))
    session = new_session("isnet-anime")
    try:
        return [remove(i.convert("RGB"), session=session) for i in imgs]
    finally:
        del session
        gc.collect()


def keep_main_figure(rgba, reach=8, keep_owned_blobs=False):
    """Drop blobs that are not the character (companions, stones, paper); keep the largest blob and
    any small blob within `reach` px of it (a held whip or torch). keep_owned_blobs: the caller has already removed
    the junk blobs, so every blob left stays (split.keep_owned)."""
    if keep_owned_blobs:
        return rgba
    import numpy as np
    from scipy import ndimage
    a = np.array(rgba.split()[3])
    lab, n = ndimage.label(a > 24)
    if n <= 1:
        return rgba
    sizes = ndimage.sum(np.ones_like(a), lab, range(1, n + 1))
    big = int(np.argmax(sizes)) + 1
    main = lab == big
    near = ndimage.binary_dilation(main, iterations=reach)
    keep = main.copy()
    for i in range(1, n + 1):
        if i != big and sizes[i - 1] < 0.15 * sizes.max() and (near & (lab == i)).any():
            keep |= lab == i
    out = rgba.copy()
    out.putalpha(Image.fromarray((a * keep).astype("uint8")))
    return out


def crop_to_content(rgba):
    box = rgba.split()[3].point(lambda a: 255 if a > 24 else 0).getbbox()
    if not box:
        raise ValueError("the cut-out is empty")
    return rgba.crop(box)


def trim_margin(img, frac=0.04):
    """Cut the painted-paper border off a backdrop and scale back to full size."""
    W, H = img.size
    return img.crop((int(W * frac), int(H * frac), W - int(W * frac), H - int(H * frac))).resize((W, H), Image.LANCZOS)


def cover(bg, size):
    """Scale-and-crop `bg` to fill `size` (CSS object-fit: cover)."""
    W, H = size
    s = max(W / bg.width, H / bg.height)
    r = bg.resize((max(W, round(bg.width * s)), max(H, round(bg.height * s))), Image.LANCZOS)
    x, y = (r.width - W) // 2, (r.height - H) // 2
    return r.crop((x, y, x + W, y + H))


def average(img):
    return img.convert("RGB").resize((1, 1), Image.LANCZOS).getpixel((0, 0))


def _shadow(size, cx, cy, w):
    sh = Image.new("L", size, 0)
    ew, eh = int(w * 0.5), max(6, int(w * 0.07))
    ImageDraw.Draw(sh).ellipse((cx - ew, cy - eh, cx + ew, cy + eh), fill=110)
    return sh.filter(ImageFilter.GaussianBlur(max(4, eh)))


def composite(scene, load_bg, load_sprite, scales=None):
    """Render a cleaned scene dict to an RGB image. `load_bg(id)` / `load_sprite(id)` return PIL images
    (or None when the asset is gone, in which case that layer is skipped). `scales` {sprite id: factor} multiplies a layer's h (default 1.0)."""
    W, H = scene["width"], scene["height"]
    bg = load_bg(scene["background"]["id"]) if scene.get("background") else None
    frame = cover(bg.convert("RGB"), (W, H)) if bg else Image.new("RGB", (W, H), (214, 208, 196))
    avg = average(frame)
    banners = []
    for ly in scene["layers"]:
        if ly.get("type") == "banner":       # lettering overlays go on top of every sprite, in layer order
            banners.append(ly)
            continue
        spr = load_sprite(ly["sprite"])
        if spr is None:
            continue
        try:
            spr = crop_to_content(spr.convert("RGBA"))
        except ValueError:  # fully erased sprite
            continue
        hpx = max(1, int(ly["h"] * (scales or {}).get(ly["sprite"], 1.0) * H))
        spr = spr.resize((max(1, round(spr.width * hpx / spr.height)), hpx), Image.LANCZOS)
        if ly["flip"]:
            spr = spr.transpose(Image.FLIP_LEFT_RIGHT)
        if ly["tint"]:
            rgb = Image.blend(spr.convert("RGB"), Image.new("RGB", spr.size, avg), ly["tint"])
            alpha = spr.split()[3]
            spr = rgb.convert("RGBA")
            spr.putalpha(alpha)
        if ly["opacity"] < 1:
            spr.putalpha(spr.split()[3].point(lambda a, o=ly["opacity"]: int(a * o)))
        x, y = int(ly["x"] * W - spr.width / 2), int(ly["y"] * H - spr.height)
        shadow_w = spr.width * 0.8   # taken before any tilt: the feet do not move, so neither does the shadow
        rot = ly.get("rot", 0.0)
        if rot:
            # rot is clockwise-positive, PIL rotates counter-clockwise. The pivot is the sprite's bottom centre, h/2 below its centre,
            # which lands at (-(h/2) sin t, +(h/2) cos t) from the centre of the expanded image.
            t, h = math.radians(rot), spr.height
            spr = spr.rotate(-rot, expand=True, resample=Image.BICUBIC)
            x = round(ly["x"] * W - spr.width / 2 + h / 2 * math.sin(t))
            y = round(ly["y"] * H - spr.height / 2 - h / 2 * math.cos(t))
        if ly["shadow"]:
            frame.paste(Image.new("RGB", (W, H), (30, 24, 20)), (0, 0),
                        _shadow((W, H), int(ly["x"] * W), int(ly["y"] * H) - 2, shadow_w))
        frame.paste(spr, (x, y), spr)
    for ly in banners:
        banner.paste_banner(frame, ly)
    return frame
