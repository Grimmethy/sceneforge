"""Asking PromptForge for pictures. SceneForge never runs a model itself: backdrops and sprites are
PromptForge `/api/generate` jobs (one at a time), and the cut-out is a local CPU/ONNX step."""

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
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


def location_text(name):
    """The saved PromptForge scene template (a Setting entry) called `name`, as the text the Backdrops form
    fills in. ValueError when it does not exist, so the route answers 404 instead of generating from nothing."""
    d = json.loads(_req(PF_URL, "/api/entry", {"action": "get", "target": "backgrounds", "key": name}, timeout=15))
    text = (d.get("value") or "").strip()
    if not text:
        raise ValueError("no saved scene template called %r" % (name,))
    return text


def _outfit(name):
    try:
        d = json.loads(_req(CF_URL, "/api/characters/" + name, timeout=10)).get("default_outfit")
    except Exception:
        return {}
    return dict(zip(("gender", "genre", "subgenre", "key"), d)) if isinstance(d, list) and len(d) == 4 else {}


# A tag that describes something the character HOLDS or CARRIES ("(holding a whip:1.1)", "carrying a stone block", "ledger at belt").
# CharacterForge weights these up, so a negative prompt cannot beat them; `no_props` drops them. Heuristic: a tag that starts with a
# carrying verb, or says "at belt" (a ledger hanging there; "rope belt" is clothing and stays).
_PROP_TAG = re.compile(r"^\(*\s*(holding|carrying|wielding|gripping|clutching|hauling|dragging|lugging)\b|\bat (his |her |the )?belt\b", re.I)


def split_tags(text):
    """Split a comma-separated keyword string into tags, leaving commas inside parentheses alone: '(a, b:1.1), c' -> ['(a, b:1.1)', 'c']."""
    out, depth, cur = [], 0, []
    for ch in str(text or ""):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        if ch == "," and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    out.append("".join(cur).strip())
    return [t for t in out if t]


def strip_props(text):
    """The keyword string without its prop tags (see _PROP_TAG)."""
    return ", ".join(t for t in split_tags(text) if not _PROP_TAG.search(t))


def _no_props_character(name, condition, expression):
    """(a PromptForge `custom` character entry, extra negative text) for `name` with its props left out. Raises ValueError."""
    try:
        rec = json.loads(_req(CF_URL, "/api/characters/" + name, timeout=10))
    except Exception as e:
        raise ValueError("no_props needs CharacterForge for %s (%s: %s)" % (name, e.__class__.__name__, e))
    if not isinstance(rec, dict) or not rec.get("keywords"):
        raise ValueError("CharacterForge has no keywords for %s" % name)
    want = str(condition or "").strip().lower()
    cond = next((c for c in rec.get("conditions") or [] if str(c.get("id")) == want), {}) if want else {}
    text = ", ".join(x for x in (strip_props(rec["keywords"]), strip_props(cond.get("keywords"))) if x)
    negative = ", ".join(x for x in (str(rec.get("negative_add") or ""), str(cond.get("negative") or "")) if x)
    return {"source": "custom", "name": name, "text": text, "expression": expression or "flat", "weight": 1, "outfit": _outfit(name), "colors": {}}, negative


import logging
logger = logging.getLogger(__name__)

# How long generate() waits for one PromptForge job before giving up. The default sits well above the slowest legitimate job on record
# (a first image took 430 s on a card shared with the resident model, and jobs queue behind pipeline work for longer: Docs/PHONE_WALKTHROUGH_2026-10-16.md
# F14/F18, F22). SCENEFORGE_PF_TIMEOUT_S overrides it; 0 or less disables the cap.
PF_TIMEOUT_S_DEFAULT = 1800
PF_HEARTBEAT_S = 30


def _pf_timeout_s():
    try:
        return float(os.environ.get("SCENEFORGE_PF_TIMEOUT_S", PF_TIMEOUT_S_DEFAULT))
    except ValueError:
        return float(PF_TIMEOUT_S_DEFAULT)


def generate(spec):
    """One PromptForge generation, synchronously: (png bytes, result). Raises RuntimeError."""
    j = json.loads(_req(PF_URL, "/api/generate", spec))
    pid = j.get("job_id") or j.get("id")
    if not pid:
        raise RuntimeError(j.get("error") or "PromptForge did not accept the job")
    start = time.monotonic()
    timeout_s = _pf_timeout_s()
    last_heartbeat = start
    last_status = "pending"
    while True:
        if timeout_s > 0 and time.monotonic() - start > timeout_s:
            logger.error("PromptForge job %s still %s after %ds; giving up", pid, last_status, int(time.monotonic() - start))
            raise RuntimeError("PromptForge job %s timed out after %ds (last status: %s)" % (pid, int(timeout_s), last_status))
        r = json.loads(_req(PF_URL, "/api/job/" + pid))
        last_status = r.get("status") or "unknown"
        if time.monotonic() - last_heartbeat > PF_HEARTBEAT_S and last_status not in ("done", "error", "failed"):
            logger.warning("PromptForge job %s still %s after %ds", pid, last_status, int(time.monotonic() - start))
            last_heartbeat = time.monotonic()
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


MAX_TEXT = 1500
RUN_POSES = tuple("run_%d" % i for i in range(8))


def sprite_spec(p):
    name = str(p.get("character") or "").strip()
    if not name:
        raise ValueError("pick a character")
    pose = p.get("pose") or "stand"
    action = str(p.get("action") or "").strip()
    extra_negative = ""
    text = str(p.get("text") or "").strip()      # the character's look given directly (an outfit CharacterForge does not have), instead of a preset
    if len(text) > MAX_TEXT:
        raise ValueError("text is too long (%d characters at most)" % MAX_TEXT)
    if text and p.get("no_props"):
        raise ValueError("text and no_props cannot be combined")
    if text and pose not in RUN_POSES:
        raise ValueError("text can only be used with the run poses (run_0..run_7)")
    if text:
        character = {"source": "custom", "name": name, "text": text, "expression": p.get("expression") or "flat", "weight": 1,
                     "outfit": {}, "colors": {}}
    elif p.get("no_props"):   # the character without what it holds (whip, stone block...), as raw keywords, not a preset
        character, extra_negative = _no_props_character(name, p.get("condition"), p.get("expression"))
    else:
        character = {"source": "preset", "name": name, "condition": p.get("condition") or "",
                     "expression": p.get("expression") or "flat", "weight": 1, "outfit": _outfit(name), "colors": {}}
    spec = {"characters": [character],
            "theme": "none", "style": p.get("style") or "watercolor",
            "setting": (action + ", " if action else "") + SPRITE_SETTING, "seed": _seed(p), "batch": 1,
            "cfg": float(p.get("cfg") or 4.5), "model": p.get("model") or DEFAULT_MODEL,
            "negative": ", ".join(x for x in (DEFAULT_NEGATIVE, SPRITE_NEGATIVE, extra_negative, p.get("negative")) if x),
            "width": 896, "height": 1152}
    if pose != "none":
        try:
            people = poses.people(pose)
        except KeyError:
            raise ValueError("unknown pose %r (have: %s)" % (pose, ", ".join(poses.names() + ["none"])))   # was a KeyError: a 500 from the route
        spec["skeleton"] = {"people": people}
        cs, ce = p.get("cn_strength"), p.get("cn_end")   # an explicit 0 is a real value, only absent/None/"" mean the default
        spec["cn_strength"] = float(0.9 if cs in (None, "") else cs)
        spec["cn_end"] = float(0.8 if ce in (None, "") else ce)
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


# crowd sets -------------------------------------------------------------------------------------------------------------------
# `batch` repeats ONE spec with fresh seeds, so a crowd made with it is one pose eight times. A crowd set gives every sprite its own
# pose/action/expression/seed (two swinging, one kicking, one jeering) for ONE character so they read as one gang.
# start() above is deliberately untouched; start_variants() is its own path with per-item results.
MAX_VARIANTS = 8
VARIANT_FIELDS = ("pose", "action", "expression", "condition", "seed", "name")


def _given(v):
    # 0, 0.0 and False are real values (e.g. seed 0); only None and "" mean "not given".
    return v is not None and not (isinstance(v, str) and v == "")


def resolve_variants(params):
    """[{params, name, pose, spec}] for a crowd set, every item validated NOW (raises ValueError naming the item) so a bad item fails
    the request instead of the job. An item inherits everything from the top level except `seed` (it uses its own or a fresh random
    one, so two items cannot share a seed by accident) and `name`."""
    items = params.get("variants")
    if not isinstance(items, list):
        raise ValueError("variants must be a list of 1 to %d items" % MAX_VARIANTS)
    if not 1 <= len(items) <= MAX_VARIANTS:
        raise ValueError("a crowd set takes 1 to %d variants, got %d" % (MAX_VARIANTS, len(items)))
    base = {k: v for k, v in params.items() if k not in ("variants", "batch", "seed", "name")}
    out = []
    for i, it in enumerate(items, 1):
        if not isinstance(it, dict):
            raise ValueError("variant %d must be an object like {pose, action, expression}" % i)
        unknown = sorted(set(it) - set(VARIANT_FIELDS))
        if unknown:
            raise ValueError("variant %d: unknown field %s (allowed: %s)" % (i, ", ".join(unknown), ", ".join(VARIANT_FIELDS)))
        p = dict(base)
        p.update({k: v for k, v in it.items() if _given(v)})
        try:
            spec = sprite_spec(p)
        except ValueError as e:
            raise ValueError("variant %d: %s" % (i, e))
        pose = p.get("pose") or "stand"
        name = str(p.get("name") or "").strip() or "%s %s %d" % (p["character"], pose, i)
        out.append({"params": p, "name": name, "pose": pose, "spec": spec})
    return out


def start_variants(params):
    """Run a crowd set on a background thread, one item at a time. Returns the job id.

    Job: the usual {id, kind, status, total, done, error, started} plus failed (count) and items [{index, name, pose, status, id, error}]
    with status pending | ok | error | skipped. A PromptForge that is unreachable or fails the job (OSError, RuntimeError) is SYSTEMIC: that
    item errors, the rest are skipped and the job ends 'error'. Anything specific to one item after the picture came back (an empty
    cut-out) is recorded on that item and the set carries on. The job ends 'done' if at least one sprite was made, else 'error'."""
    items = resolve_variants(params)
    jid = uuid.uuid4().hex[:10]
    job = {"id": jid, "kind": "sprites", "status": "running", "total": len(items), "done": [], "error": None, "failed": 0,
           "started": int(time.time()),
           "items": [{"index": n, "name": it["name"], "pose": it["pose"], "status": "pending", "id": None, "error": None}
                     for n, it in enumerate(items, 1)]}
    with _lock:
        _jobs[jid] = job

    def go():
        stopped = False
        for n, it in enumerate(items):
            row = job["items"][n]
            if stopped:
                row["status"] = "skipped"
                continue
            try:
                png, r = generate(it["spec"])
            except (OSError, RuntimeError) as e:   # PromptForge/ComfyUI unreachable or refused the job: every later item would fail the same way
                row["status"], row["error"] = "error", str(e) or e.__class__.__name__
                job["failed"] += 1
                job["error"] = row["error"]
                stopped = True
                continue
            except Exception as e:
                row["status"], row["error"] = "error", str(e) or e.__class__.__name__
                job["failed"] += 1
                continue
            try:
                p = it["params"]
                img = cut.load(png)
                meta = {"source": "generated", "params": {k: v for k, v in p.items() if k != "name"}, "seed": it["spec"]["seed"],
                        "prompt": (r.get("prompt_used") or {}).get("positive", ""), "variant_set": jid, "variant_index": n + 1}
                orig = cut.to_png(cut.cut_out(img)) if p.get("cutout", True) else cut.to_png(img.convert("RGBA"))
                meta["raw_png"] = False
                shown = orig
                if p.get("cutout", True) and p.get("keep_main", True):
                    shown = cut.to_png(cut.keep_main_figure(cut.load(orig)))   # may raise ('the cut-out is empty'): done BEFORE saving, so a failed item leaves no blank sprite behind
                m = store.save_asset("sprites", shown, it["name"], meta, orig_bytes=orig)   # same end state as start(): the cleaned figure, the untouched cut-out kept as .orig
                row["status"], row["id"] = "ok", m["id"]
                job["done"].append(m["id"])
            except Exception as e:                 # this item only: an empty cut-out, an undecodable picture...
                row["status"], row["error"] = "error", str(e) or e.__class__.__name__
                job["failed"] += 1
        if not stopped and not job["done"]:
            job["error"] = next((x["error"] for x in job["items"] if x["error"]), "every item failed")
        job["status"] = "error" if (stopped or not job["done"]) else "done"

    threading.Thread(target=go, daemon=True).start()
    return jid


# regenerate -------------------------------------------------------------------------------------------------------------------
# Redraw a whole sprite with the sprite itself as the reference (PromptForge /api/regenerate: img2img, optional openpose hold),
# cut the result out again, and keep it as a PREVIEW until the page saves it as a new sprite linked to the original.
REGEN_DEFAULTS = {"denoise": 0.55, "pose": True}
_regen = {}      # job id -> PNG bytes of the cut-out result


def _multipart(fields, files):
    boundary = "----sceneforge" + uuid.uuid4().hex
    out = []
    for k, v in fields.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (boundary, k, v)).encode())
    for k, (fn, data) in files.items():
        out.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\nContent-Type: image/png\r\n\r\n" % (boundary, k, fn)).encode())
        out += [data, b"\r\n"]
    out.append(("--%s--\r\n" % boundary).encode())
    return b"".join(out), "multipart/form-data; boundary=" + boundary


def regenerate_spec(params):
    """Validated form -> the PromptForge fields. ValueError for a missing prompt."""
    prompt = str(params.get("prompt") or "").strip()
    if not prompt:
        raise ValueError("describe the character: the prompt is what keeps the species and outfit")
    try:
        denoise = float(params.get("denoise", REGEN_DEFAULTS["denoise"]))
    except (TypeError, ValueError):
        raise ValueError("denoise must be a number")
    return {"prompt": prompt, "negative": ", ".join(t for t in (str(params.get("negative") or "").strip(), DEFAULT_NEGATIVE, SPRITE_NEGATIVE) if t),
            "denoise": round(min(0.9, max(0.3, denoise)), 2), "pose": "1" if params.get("pose", True) else "0",
            "seed": int(params.get("seed") or -1), "model": params.get("model") or DEFAULT_MODEL}


def start_regenerate(aid, params):
    spec = regenerate_spec(params)
    if not store.get_meta("sprites", aid):
        raise KeyError(aid)
    with open(store.asset_path("sprites", aid), "rb") as fh:
        src = fh.read()
    jid = uuid.uuid4().hex[:10]
    j = {"id": jid, "kind": "regenerate", "sprite": aid, "status": "running", "stage": "sending to PromptForge", "error": None,
         "params": spec, "started": int(time.time())}
    with _lock:
        _jobs[jid] = j

    def go():
        try:
            body, ctype = _multipart(spec, {"image": (aid + ".png", src)})
            req = urllib.request.Request(PF_URL + "/api/regenerate", data=body, headers={"Content-Type": ctype})
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    pf = json.loads(r.read())
            except urllib.error.HTTPError as e:
                raise RuntimeError(json.loads(e.read() or b"{}").get("error") or "PromptForge refused the request")
            j["seed"] = pf.get("seed")
            for _ in range(400):                      # ~20 min: a cold ComfyUI start is slow
                time.sleep(3)
                st = json.loads(_req(PF_URL, "/api/job/" + pf["job_id"], timeout=30))
                j["stage"] = {"starting-comfyui": "starting ComfyUI / claiming the GPU", "queued": "queued in ComfyUI",
                              "running": "generating"}.get(st.get("status"), st.get("status") or "waiting")
                if st.get("status") == "error":
                    raise RuntimeError(st.get("error") or "generation failed")
                if st.get("status") == "done":
                    break
            else:
                raise RuntimeError("timed out waiting for PromptForge")
            j["stage"] = "cutting out"
            with urllib.request.urlopen(PF_URL + "/api/regenerate/%s/result.png" % pf["job_id"], timeout=60) as r:
                img = cut.load(r.read())
            out = cut.keep_main_figure(cut.cut_out(img))
            _regen[jid] = cut.to_png(out)
            j["w"], j["h"] = out.size
            j["stage"] = "ready"
            j["status"] = "done"
        except Exception as e:  # PromptForge/ComfyUI down, cut-out failure...
            j["error"] = str(e) or e.__class__.__name__
            j["status"] = "error"

    threading.Thread(target=go, daemon=True).start()
    return jid


def suggest_start(aid, hint=""):
    """Send the sprite (flattened onto light grey, long side <= 1024: a vision model reads transparency badly) to
    CharacterForge, which has Agent Manager describe it and write a redraw prompt. Returns CharacterForge's request id."""
    from PIL import Image
    meta = store.get_meta("sprites", aid)
    if not meta:
        raise KeyError(aid)
    img = cut.load(open(store.asset_path("sprites", aid), "rb").read()).convert("RGBA")
    flat = Image.new("RGB", img.size, (200, 200, 200))
    flat.paste(img, mask=img.getchannel("A"))
    flat.thumbnail((1024, 1024))
    q = urllib.parse.urlencode({"hint": hint or "", "name": meta.get("name") or ""})
    req = urllib.request.Request(CF_URL + "/api/regen?" + q, data=cut.to_png(flat), headers={"Content-Type": "image/png"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())["id"]
    except urllib.error.HTTPError as e:
        raise ValueError(json.loads(e.read() or b"{}").get("error") or "CharacterForge refused the picture")
    except urllib.error.URLError:
        raise ValueError("CharacterForge is not reachable (it describes the sprite through Agent Manager)")


def suggest_status(rid):
    """CharacterForge's {status: describing|writing|done|error, proposal?, description?, error?} for a request, or None."""
    try:
        return json.loads(_req(CF_URL, "/api/regen/" + urllib.parse.quote(rid, safe=""), timeout=15))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    except urllib.error.URLError:
        raise ValueError("CharacterForge is not reachable")


def regen_png(jid):
    return _regen.get(jid)


def job(jid):
    return _jobs.get(jid)
