"""Asking PromptForge for pictures. SceneForge never runs a model itself: backdrops and sprites are
PromptForge `/api/generate` jobs (one at a time), and the cut-out is a local CPU/ONNX step."""

import hashlib
import json
import os
import threading
import time
import urllib.request
import uuid

from . import cut, poses, store

PF_URL = (os.environ.get("PROMPTFORGE_URL") or "http://localhost:7430").rstrip("/")
CF_URL = (os.environ.get("CHARACTERFORGE_URL") or "http://localhost:7433").rstrip("/")
DEFAULT_MODEL = "divingIllustrious_nijiMutedColorVAE.safetensors"
DEFAULT_NEGATIVE = ("vibrant neon, glossy, 3d render, cel shading, sharp digital lineart, high contrast, oversaturated, "
                    "text, calligraphy, seal, stamp, nude, naked, nsfw, gore, exposed flesh")
SPRITE_SETTING = "full body, standing, simple background, plain flat pale background, no ground, no scenery, centered"
SPRITE_NEGATIVE = ("scenery, landscape, ground, floor, pedestal, platform, plinth, stone, grass, furniture, text, caption, "
                   "border, frame, multiple people, extra characters, pet, companion animal")
BG_SETTING = "empty scene, no people, no characters, no animals"
BG_NEGATIVE = ("picture frame, framed painting, paper border, white margin, torn edges, table, person, people, character, "
               "animal, figure, silhouette, crowd, text")

_jobs = {}
_lock = threading.Lock()


def _req(base, path, body=None, timeout=60):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pf_options():
    """What the generate forms offer: characters (+ conditions), expressions, styles, checkpoints, poses."""
    d = json.loads(_req(PF_URL, "/api/presets", timeout=15))
    chars = [{"name": c["name"], "conditions": c.get("conditions") or []} for c in d.get("characters", {}).get("preset", [])]
    return {"characters": chars, "expressions": d.get("expressions", []), "styles": d.get("styles", []),
            "checkpoints": d.get("checkpoints", []), "poses": poses.names() + ["none"],
            "locations": [b for b in d.get("backgrounds", []) if b != "none"]}


def _outfit(name):
    try:
        d = json.loads(_req(CF_URL, "/api/characters/" + name, timeout=10)).get("default_outfit")
    except Exception:
        return {}
    return dict(zip(("gender", "genre", "subgenre", "key"), d)) if isinstance(d, list) and len(d) == 4 else {}


def generate(spec):
    """One PromptForge generation, synchronously: (png bytes, result). Raises RuntimeError."""
    j = json.loads(_req(PF_URL, "/api/generate", spec))
    pid = j.get("job_id") or j.get("id")
    if not pid:
        raise RuntimeError(j.get("error") or "PromptForge did not accept the job")
    while True:
        r = json.loads(_req(PF_URL, "/api/job/" + pid))
        if r.get("status") == "done":
            break
        if r.get("status") in ("error", "failed") or r.get("error"):
            raise RuntimeError(r.get("error") or "generation failed")
        time.sleep(3)
    name = (r.get("images") or [None])[0]
    if not name:
        raise RuntimeError("PromptForge returned no image")
    return _req(PF_URL, "/api/image/" + name, timeout=60), r


def _seed(p):
    s = p.get("seed")
    return int(s) % (2 ** 31) if s not in (None, "") else int(hashlib.sha1(uuid.uuid4().bytes).hexdigest()[:8], 16) % (2 ** 31)


def background_spec(p):
    text = str(p.get("text") or "").strip()
    if not text:
        raise ValueError("describe the scene")
    return {"characters": [], "theme": "none", "style": p.get("style") or "watercolor", "setting": text + ", " + BG_SETTING,
            "seed": _seed(p), "batch": 1, "cfg": float(p.get("cfg") or 4.5), "model": p.get("model") or DEFAULT_MODEL,
            "negative": ", ".join(x for x in (DEFAULT_NEGATIVE, BG_NEGATIVE, p.get("negative")) if x),
            "width": int(p.get("width") or 1344), "height": int(p.get("height") or 768)}


def sprite_spec(p):
    name = str(p.get("character") or "").strip()
    if not name:
        raise ValueError("pick a character")
    pose = p.get("pose") or "stand"
    action = str(p.get("action") or "").strip()
    spec = {"characters": [{"source": "preset", "name": name, "condition": p.get("condition") or "",
                            "expression": p.get("expression") or "flat", "weight": 1, "outfit": _outfit(name), "colors": {}}],
            "theme": "none", "style": p.get("style") or "watercolor",
            "setting": (action + ", " if action else "") + SPRITE_SETTING, "seed": _seed(p), "batch": 1,
            "cfg": float(p.get("cfg") or 4.5), "model": p.get("model") or DEFAULT_MODEL,
            "negative": ", ".join(x for x in (DEFAULT_NEGATIVE, SPRITE_NEGATIVE, p.get("negative")) if x),
            "width": 896, "height": 1152}
    if pose != "none":
        spec["skeleton"] = {"people": poses.people(pose)}
        spec["cn_strength"] = float(p.get("cn_strength") or 0.9)
        spec["cn_end"] = float(p.get("cn_end") or 0.8)
    return spec


def start(kind, params, batch=1):
    """Run `batch` generations on a background thread, saving each as an asset. Returns the job id."""
    build = background_spec if kind == "backgrounds" else sprite_spec
    first = build(params)  # validate now, so a bad form fails the request instead of the job
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "kind": kind, "status": "running", "total": batch, "done": [], "error": None, "started": int(time.time())}
    with _lock:
        _jobs[jid] = job

    def go():
        for i in range(batch):
            try:
                spec = first if i == 0 else build(dict(params, seed=None))
                png, r = generate(spec)
                img = cut.load(png)
                label = params.get("name") or (params.get("character") if kind == "sprites" else params.get("text"))
                meta = {"source": "generated", "params": {k: v for k, v in params.items() if k != "name"}, "seed": spec["seed"],
                        "prompt": (r.get("prompt_used") or {}).get("positive", "")}
                if kind == "backgrounds":
                    m = store.save_asset(kind, cut.to_png(cut.trim_margin(img.convert("RGB"))), label, meta)
                else:
                    orig = cut.to_png(cut.cut_out(img)) if params.get("cutout", True) else cut.to_png(img.convert("RGBA"))
                    meta["raw_png"] = False
                    m = store.save_asset(kind, orig, label, meta, orig_bytes=orig)
                    if params.get("cutout", True) and params.get("keep_main", True):
                        clean = cut.keep_main_figure(cut.load(orig))
                        store.save_asset(kind, cut.to_png(clean), m["name"], aid=m["id"])
                job["done"].append(m["id"])
            except Exception as e:  # PromptForge/ComfyUI down, bad character, cut-out failure...
                job["error"] = str(e) or e.__class__.__name__
                break
        job["status"] = "error" if job["error"] else "done"

    threading.Thread(target=go, daemon=True).start()
    return jid


def job(jid):
    return _jobs.get(jid)
