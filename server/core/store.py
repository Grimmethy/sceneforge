"""Asset and scene storage: plain files under DATA (default <repo>/data, git-ignored).

    data/backgrounds/<id>.png  + <id>.json   a backdrop (RGB) and its metadata
    data/sprites/<id>.png      + <id>.json   a cut-out character (RGBA); <id>.orig.png keeps the
                                              untouched cut-out so manual erasing can be undone
    data/scenes/<id>.json                    a scene: background + ordered sprite layers
    data/exports/<id>.png                    the last exported frame of a scene
"""

import json
import math
import os
import re
import threading
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA = os.environ.get("SCENEFORGE_DATA") or os.path.join(ROOT, "data")
KINDS = ("backgrounds", "sprites")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")
_lock = threading.Lock()


class StoreError(ValueError):
    pass


class AssetMissing(StoreError):
    """The asset kind is valid but the file is absent."""


def _dir(kind):
    d = os.path.join(DATA, kind)
    os.makedirs(d, exist_ok=True)
    return d


def check_id(i):
    if not ID_RE.match(str(i or "")):
        raise StoreError("bad id %r" % (i,))
    return i


def slug(text, fallback="item"):
    s = re.sub(r"[^a-z0-9]+", "-", str(text or "").lower()).strip("-")[:40]
    return s or fallback


def new_id(name):
    return "%s-%s" % (slug(name), uuid.uuid4().hex[:6])


def _write_json(path, obj):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2)
    os.replace(tmp, path)


def asset_path(kind, aid, orig=False):
    check_id(aid)
    return os.path.join(_dir(kind), aid + (".orig.png" if orig else ".png"))


def list_assets(kind):
    out = []
    for f in sorted(os.listdir(_dir(kind))):
        if f.endswith(".json"):
            try:
                with open(os.path.join(_dir(kind), f), encoding="utf-8") as fh:
                    out.append(json.load(fh))
            except (OSError, ValueError):
                continue
    return sorted(out, key=lambda m: -m.get("created", 0))


def get_meta(kind, aid):
    try:
        with open(os.path.join(_dir(kind), check_id(aid) + ".json"), encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return None


def save_asset(kind, png_bytes, name, meta=None, orig_bytes=None, aid=None):
    if kind not in KINDS:
        raise StoreError("unknown asset kind")
    aid = aid or new_id(name)
    with _lock:
        with open(asset_path(kind, aid), "wb") as fh:
            fh.write(png_bytes)
        if orig_bytes is not None:
            with open(asset_path(kind, aid, orig=True), "wb") as fh:
                fh.write(orig_bytes)
        m = get_meta(kind, aid) or {"id": aid, "created": int(time.time())}
        m.update(meta or {})
        m["name"] = name or m.get("name") or aid
        _write_json(os.path.join(_dir(kind), aid + ".json"), m)
    return m


def read_asset(kind, aid, orig=False):
    """Return the raw bytes of the stored asset (or its original) for kind/aid; raise AssetMissing (a StoreError) if the file does not exist, plain StoreError for an unknown kind."""
    if kind not in KINDS:
        raise StoreError("unknown asset kind: %r" % (kind,))
    p = asset_path(kind, aid, orig=orig)
    if not os.path.isfile(p):
        raise AssetMissing("no %s file for %s" % ("original" if orig else "asset", aid))
    with open(p, "rb") as fh:
        return fh.read()


def load_asset(kind, aid):
    """Return a decoded asset (PIL Image) for kind/aid, or None if the file is absent.
    Raises StoreError for unknown kinds. Absence is signalled by exception type (AssetMissing), never by message text."""
    try:
        data = read_asset(kind, aid)
    except AssetMissing:
        return None
    from . import cut
    return cut.load(data)


def update_meta(kind, aid, drop=(), **fields):
    with _lock:
        m = get_meta(kind, aid)
        if not m:
            raise StoreError("unknown %s" % kind[:-1])
        m.update(fields)
        for k in drop:
            m.pop(k, None)
        _write_json(os.path.join(_dir(kind), aid + ".json"), m)
    return m


def delete_asset(kind, aid):
    with _lock:
        for p in (asset_path(kind, aid), asset_path(kind, aid, orig=True), os.path.join(_dir(kind), aid + ".json")):
            if os.path.isfile(p):
                os.remove(p)


# scenes ---------------------------------------------------------------------------------------

def blank_scene(name="Untitled scene"):
    return {"id": new_id(name), "name": name, "width": 1344, "height": 768, "background": None, "layers": []}


def _tilt(v):
    """A layer's tilt in degrees (clockwise positive, about the feet), clamped to -180..180. Raises ValueError when not a finite number."""
    v = float(v)
    if not math.isfinite(v):
        raise ValueError("tilt must be finite")
    return max(-180.0, min(180.0, v))


def _clean_banner(ly, i):
    """A banner overlay layer {id, type, text, style, x, y, h, rotation, seed}; ValueError (a malformed layer) on a bad style."""
    from . import banner      # local import: banner needs PIL, the rest of the store does not
    text = str(ly.get("text") or "")[:60]
    if not text.strip():
        raise ValueError("banner text is empty")
    return {"id": str(ly.get("id") or "B%d" % i)[:20], "type": "banner", "text": text, "style": banner.check_style(ly.get("style")),
            "x": float(ly.get("x", 0.5)), "y": float(ly.get("y", 0.15)), "h": max(0.02, min(1.0, float(ly.get("h", 0.14)))),
            "rotation": _tilt(ly.get("rotation", 0.0)), "seed": int(ly.get("seed", 0))}


def clean_scene(s):
    """Validate and normalise a scene dict; returns the cleaned copy. Raises StoreError."""
    if not isinstance(s, dict):
        raise StoreError("scene must be an object")
    out = {"id": check_id(s.get("id")), "name": str(s.get("name") or "Untitled scene")[:80]}
    for k, lo, hi in (("width", 320, 4096), ("height", 180, 4096)):
        try:
            out[k] = max(lo, min(hi, int(s.get(k) or 0))) if s.get(k) else (1344 if k == "width" else 768)
        except (TypeError, ValueError):
            raise StoreError("%s must be a number" % k)
    bg = s.get("background")
    out["background"] = {"id": check_id(bg["id"])} if isinstance(bg, dict) and bg.get("id") else None
    layers = []
    for i, ly in enumerate(s.get("layers") or []):
        try:
            if ly.get("type") == "banner":
                layers.append(_clean_banner(ly, i))
                continue
            layers.append({"id": str(ly.get("id") or "L%d" % i)[:20], "sprite": check_id(ly["sprite"]),
                           "x": float(ly.get("x", 0.5)), "y": float(ly.get("y", 0.95)),
                           "h": max(0.02, min(3.0, float(ly.get("h", 0.7)))), "flip": bool(ly.get("flip")),
                           "shadow": bool(ly.get("shadow", True)), "tint": max(0.0, min(1.0, float(ly.get("tint", 0.14)))),
                           "opacity": max(0.0, min(1.0, float(ly.get("opacity", 1.0)))),
                           "rot": _tilt(ly.get("rot", 0.0))})
            if ly.get("view") in ("front", "back"):          # battle stage: which way the figure faces, and the art for each view
                layers[-1]["view"] = ly["view"]
            if isinstance(ly.get("views"), dict):
                layers[-1]["views"] = {v: check_id(ly["views"][v]) for v in ("front", "back") if ly["views"].get(v)}
            if ly.get("view_fallback"):
                layers[-1]["view_fallback"] = True
        except (KeyError, TypeError, ValueError, AttributeError):
            raise StoreError("layer %d is malformed" % i)
    out["layers"] = layers
    return out


def scene_path(sid):
    d = os.path.join(DATA, "scenes")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, check_id(sid) + ".json")


def list_scenes():
    d = os.path.join(DATA, "scenes")
    os.makedirs(d, exist_ok=True)
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            try:
                with open(os.path.join(d, f), encoding="utf-8") as fh:
                    s = json.load(fh)
                out.append({"id": s["id"], "name": s.get("name"), "layers": len(s.get("layers") or []),
                            "mtime": int(os.path.getmtime(os.path.join(d, f)))})
            except (OSError, ValueError, KeyError):
                continue
    return sorted(out, key=lambda s: -s["mtime"])


def get_scene(sid):
    try:
        with open(scene_path(sid), encoding="utf-8") as fh:
            return json.load(fh)
    except OSError:
        return None


def save_scene(s):
    s = clean_scene(s)
    with _lock:
        _write_json(scene_path(s["id"]), s)
    return s


def delete_scene(sid):
    with _lock:
        if os.path.isfile(scene_path(sid)):
            os.remove(scene_path(sid))
