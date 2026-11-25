"""SceneForge -- Flask backend.

Hand-built layered scenes: a library of backdrops and cut-out character sprites (generated through
PromptForge or uploaded), a scene editor where YOU place them, and a PNG export. Binds 127.0.0.1 only
and is embedded as an <iframe> in the agent-manager dashboard (Forges group).
"""

import io
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from flask import Flask, jsonify, request, send_file, send_from_directory  # noqa: E402
from PIL import Image  # noqa: E402

from core import arrange, cut, gen, poses, split, squad, store, work  # noqa: E402

_HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(_HERE)
WEB_DIR = os.path.join(ROOT, "web")
BACKLOG = os.path.join(ROOT, "Docs", "BACKLOG.md")
PORT = int(os.environ.get("SCENEFORGE_PORT", "7439"))
MAX_UPLOAD = 40 * 1024 * 1024

INFO = {
    "tagline": "Build scenes like old-school image layers: a backdrop plus cut-out characters you place yourself",
    "role": "A hands-on compositor. Generates (through PromptForge) or imports backdrops and character sprites, cuts sprites out, lets you erase stray bits by hand, and arranges them on a canvas with feet, size, flip, shadow and tint. Exports PNG frames that StoryForge/VideoForge can use.",
    "port": 7439,
    "consumes": "PromptForge `/api/generate` (backdrops, sprites); CharacterForge via PromptForge (characters, conditions)",
    "consumed_by": "StoryForge (planned: shots reference scenes), VideoForge",
    "deps": ["PromptForge on :7430 and ComfyUI for generating; uploads and the editor work without them",
             "rembg isnet-anime model in .models (downloaded on first cut-out)"],
    "risks": ["Generated sprites sometimes arrive with a companion animal or a prop attached; use the eraser or Keep main figure.",
              "Browser preview and server export share one formula but are separate code: check the exported PNG."],
    "routes": [
        {"method": "GET", "path": "/api/options", "desc": "characters, conditions, expressions, styles, poses for the forms"},
        {"method": "GET", "path": "/api/backgrounds | /api/sprites", "desc": "asset library"},
        {"method": "PATCH", "path": "/api/backgrounds|sprites/<id>", "desc": "{name?, origin?, scale?}: rename, set a sprite's size factor scale 0.2-5 (null clears it; layer h is multiplied by it), and/or record where the asset came from in another forge, origin {forge, slug, file?} (null clears it); shows in the asset's meta"},
        {"method": "POST", "path": "/api/backgrounds|sprites/generate", "desc": "PromptForge job -> {job_id}; sprites also take `text` (the character's look as raw keywords, instead of the CharacterForge preset; only accepted with a run pose, run_0..run_7) and the full pose list"},
        {"method": "POST", "path": "/api/backgrounds|sprites/upload?name=", "desc": "raw image body (sprites: ?cutout=1 to cut out)"},
        {"method": "POST", "path": "/api/sprites/detect", "desc": "image body -> boxes of the separate figures in it; ?people=1 finds one box per person with OpenPose instead (CPU, a minute or two, for crowds whose figures touch)"},
        {"method": "GET", "path": "/api/work/<id>", "desc": "state of a background step started with ?async=1 on /api/sprites/detect or /api/sprites/split: {status: queued|running|done|error, elapsed, result|error}; kept an hour"},
        {"method": "POST", "path": "/api/sprites/split?boxes=[[x,y,w,h(,character)]..]&name=", "desc": "image with several characters -> one cut-out sprite per character; boxes sharing a character number are parts of it and extra parts claim their pixels (rembg, overlaps trimmed with PhotoCraft object outlines when its CLI is installed)"},
        {"method": "PUT", "path": "/api/sprites/<id>/image", "desc": "replace a sprite with an edited PNG (eraser)"},
        {"method": "POST", "path": "/api/sprites/<id>/regenerate", "desc": "{prompt, denoise 0.3-0.9 (0.55), pose (hold the pose with OpenPose)} -> {job_id}: redraw the whole sprite through PromptForge img2img with the sprite as the reference, then cut it out; /api/jobs/<id> reports the stage, /api/regenerate/<job>/image previews it, POST /api/regenerate/<job>/save {name} keeps it as a NEW sprite (meta.parent = the original)"},
        {"method": "POST", "path": "/api/sprites/<id>/suggest", "desc": "{hint?} -> {id}: CharacterForge has Agent Manager describe the sprite (vision model) and write a redraw prompt + which existing character it is (ablated writer model); GET /api/suggest/<id> -> {status: describing|writing|done|error, proposal{match, confidence, reason, name, species, species_phrase, outfit, prompt, negative}}"},
        {"method": "POST", "path": "/api/sprites/<id>/monochrome", "desc": "{contrast 0.5-3 (1.2), name?} -> the NEW sprite's meta: a black-and-white copy (greyscale, contrast about mid grey, alpha kept) linked by meta.parent, keeping scale and origin; the original is untouched"},
        {"method": "POST", "path": "/api/sprites/<id>/clean|recut|restore", "desc": "keep main figure / re-run cut-out / undo manual edits"},
        {"method": "GET", "path": "/api/jobs/<id>", "desc": "generation job progress"},
        {"method": "GET|POST", "path": "/api/scenes", "desc": "list / save scenes"},
        {"method": "POST", "path": "/api/scenes/<id>/export", "desc": "composite on the server -> PNG; ?crop=x,y,w,h (fractions of the scene) exports just that window (a camera on a bigger scene), ?size=WxH resizes to exactly that; POST ?save=1 also writes exports/<scene id>.png, or exports/<scene id>--<name>.png with ?name=<shot> so several shots of one scene sit side by side"},
        {"method": "POST", "path": "/api/scenes/<id>/arrange", "desc": "{mode:'surround', focal, radius, depth, arc_start, arc_end, depth_scale, facing, min_gap}: fan the other layers around one; figures on the same row that would overlap are pushed apart (min_gap, a fraction of the width, default 0.02)"},
    ],
}

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = MAX_UPLOAD


@app.after_request
def _no_frame_block(resp):
    resp.headers.pop("X-Frame-Options", None)
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.errorhandler(store.StoreError)
def _bad(e):
    return jsonify({"error": str(e)}), 400


def read_backlog():
    out, section = [], None
    if not os.path.exists(BACKLOG):
        return out
    with open(BACKLOG, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if line.startswith("## "):
                section = {"section": line[3:].strip(), "items": []}
                out.append(section)
            m = re.match(r"\s*- \[( |x)\] (.*)", line)
            if m and section is not None:
                section["items"].append({"done": m.group(1) == "x", "text": m.group(2).strip()})
    return out


@app.route("/")
def index():
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    if path.startswith("api/"):
        return jsonify({"error": "not found"}), 404
    if os.path.isfile(os.path.join(WEB_DIR, path)):
        return send_from_directory(WEB_DIR, path)
    return send_from_directory(WEB_DIR, "index.html")


@app.route("/api/health")
def health():
    return jsonify({"ok": True, "app": "sceneforge", "stub": False})


@app.route("/api/sceneforge/config")
def config():
    return jsonify({**INFO, "url": os.environ.get("SCENEFORGE_URL", "http://localhost:%d" % PORT)})


@app.route("/api/backlog")
def backlog():
    return jsonify(read_backlog())


@app.route("/api/options")
def options():
    try:
        return jsonify(gen.pf_options())
    except Exception as e:
        return jsonify({"error": "PromptForge is not reachable (%s)" % (e,), "characters": [], "expressions": [], "styles": [],
                        "checkpoints": [], "poses": poses.names() + ["none"]}), 200   # the real pose library, not a copy that goes stale


@app.route("/api/locations/<path:name>")
def location(name):
    """A saved scene template (PromptForge Setting entry) -> its text, for the Backdrops form's template picker."""
    try:
        return jsonify({"name": name, "text": gen.location_text(name)})
    except ValueError as e:
        return jsonify({"error": str(e)}), 404
    except Exception as e:
        return jsonify({"error": "PromptForge is not reachable (%s)" % (e,)}), 502


# assets -----------------------------------------------------------------------------------------

def _kind(kind):
    if kind not in store.KINDS:
        raise store.StoreError("unknown asset kind")
    return kind


def _body_image():
    data = request.get_data()
    if not data:
        raise store.StoreError("send the image as the request body")
    try:
        return cut.load(data)
    except Exception:
        raise store.StoreError("that is not a readable image")


@app.route("/api/<kind>", methods=["GET"])
def assets(kind):
    if kind not in store.KINDS:
        return jsonify({"error": "not found"}), 404
    return jsonify(store.list_assets(kind))


@app.route("/api/<kind>/<aid>/image")
def asset_image(kind, aid):
    _kind(kind)
    p = store.asset_path(kind, aid, orig=request.args.get("orig") == "1")
    if not os.path.isfile(p):
        return jsonify({"error": "not found"}), 404
    return send_file(p, mimetype="image/png")


_ORIGIN_RE = {"forge": re.compile(r"^[a-z][a-z0-9_-]{0,30}$"), "slug": re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,80}$"),
              "file": re.compile(r"^[A-Za-z0-9][A-Za-z0-9_./-]{0,200}$")}


def _check_origin(o):
    """Validate an asset's `origin` {forge, slug, file?}: where in another forge it came from. None clears it."""
    if o is None:
        return None
    if not isinstance(o, dict):
        raise store.StoreError("origin must be an object {forge, slug, file?} or null")
    extra = sorted(set(o) - set(_ORIGIN_RE))
    if extra:
        raise store.StoreError("origin has unknown key(s): %s" % ", ".join(extra))
    out = {}
    for k, rx in _ORIGIN_RE.items():
        if k not in o:
            if k == "file":
                continue
            raise store.StoreError("origin.%s is required" % k)
        v = o[k]
        if not isinstance(v, str) or not rx.match(v) or (k == "file" and ".." in v.split("/")):
            raise store.StoreError("origin.%s is not valid: %r" % (k, v))
        out[k] = v
    return out


def _check_scale(v):
    """A sprite's size factor: a finite number 0.2..5 (layer h is multiplied by it), or None to clear it."""
    if v is None:
        return None
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or not 0.2 <= v <= 5:
        raise store.StoreError("scale must be a number from 0.2 to 5 (or null to clear it): %r" % (v,))
    return float(v)


def _scales(scene):
    """{sprite id: scale} for the sprites a scene uses that have a scale set."""
    out = {}
    for ly in scene["layers"]:
        if ly.get("type") == "banner":
            continue
        m = store.get_meta("sprites", ly["sprite"]) if ly["sprite"] not in out else None
        if m and m.get("scale"):
            out[ly["sprite"]] = float(m["scale"])
    return out


@app.route("/api/<kind>/<aid>", methods=["PATCH", "DELETE"])
def asset_edit(kind, aid):
    _kind(kind)
    if request.method == "DELETE":
        store.delete_asset(kind, aid)
        return jsonify({"ok": True})
    body = request.get_json(silent=True) or {}
    name = str(body.get("name") or "").strip()
    has_origin = "origin" in body
    has_scale = "scale" in body
    if not name and not has_origin and not has_scale:
        raise store.StoreError("name is required")
    fields = {}
    drop = []
    if has_scale:
        if kind != "sprites":
            raise store.StoreError("scale is for sprites only")
        scale = _check_scale(body["scale"])
        if scale is None:
            drop.append("scale")
        else:
            fields["scale"] = scale
    if name:
        fields["name"] = name[:80]
    if has_origin:
        origin = _check_origin(body["origin"])
        if origin is None:
            drop.append("origin")
        else:
            fields["origin"] = origin
    return jsonify(store.update_meta(kind, aid, drop=tuple(drop), **fields))


@app.route("/api/<kind>/generate", methods=["POST"])
def asset_generate(kind):
    _kind(kind)
    b = request.get_json(silent=True) or {}
    if "variants" in b:    # a crowd set: one sprite per item, each with its own pose/action/expression/seed (sprites only)
        if kind != "sprites":
            return jsonify({"error": "variants are for sprites only"}), 400
        if "batch" in b:
            return jsonify({"error": "send either variants or batch, not both"}), 400
        try:
            return jsonify({"job_id": gen.start_variants(b)})
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    if kind == "sprites":
        # Validate sprite params (text/pose) before starting the job
        try:
            spec = gen.sprite_spec(b)
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
        jid = gen.start("sprites", spec, batch=max(1, min(8, int(b.get("batch") or 1))))
    else:
        try:
            jid = gen.start(kind, b, batch=max(1, min(8, int(b.get("batch") or 1))))
        except ValueError as e:
            return jsonify({"error": str(e)}), 400
    return jsonify({"job_id": jid})


@app.route("/api/jobs/<jid>")
def job_get(jid):
    j = gen.job(jid)
    return (jsonify(j), 200) if j else (jsonify({"error": "unknown job"}), 404)


@app.route("/api/<kind>/upload", methods=["POST"])
def asset_upload(kind):
    _kind(kind)
    img = _body_image()
    name = request.args.get("name") or "upload"
    if kind == "backgrounds":
        m = store.save_asset(kind, cut.to_png(img.convert("RGB")), name, {"source": "upload"})
    else:
        if request.args.get("cutout") == "1":
            png = cut.to_png(cut.cut_out(img))
        else:
            png = cut.to_png(img.convert("RGBA"))
        m = store.save_asset(kind, png, name, {"source": "upload"}, orig_bytes=png)
    return jsonify(m)


def _detect_step(img, people):
    """-> (payload, http status). Shared by the direct route and the background job."""
    if people:      # OpenPose heads+shoulders -> one box per person (slow, CPU)
        try:
            return {"size": list(img.size), "boxes": split.detect_people(img), "method": "people"}, 200
        except ValueError as e:
            return {"error": str(e)}, 503
    return {"size": list(img.size), "boxes": split.detect_boxes(img), "method": "blobs"}, 200


def _split_step(img, boxes_arg, photocraft, base, preview):
    """-> (payload, http status): cut the characters out (and save them, unless preview)."""
    try:
        boxes = json.loads(boxes_arg or "[]")
        if not boxes:
            boxes = split.detect_boxes(img)
        if not boxes or len(boxes) > 12:
            return {"error": "give 1 to 12 boxes"}, 400
        sprites, used = split.split_characters(img, boxes, photocraft)
    except (ValueError, TypeError) as e:
        return {"error": str(e)}, 400
    skipped = [n for n, sp in enumerate(sprites, 1) if sp is None]      # characters with nothing left; the rest still go through
    if not [sp for sp in sprites if sp is not None]:
        return {"error": "nothing was left of any character: check the boxes (are they on the figures?)"}, 400
    if preview:     # nothing is saved: the page shows these and saves the ones you keep
        import base64
        return {"photocraft": used, "skipped": skipped, "sprites": [
            {"name": "%s-%d" % (base, n), "w": sp.width, "h": sp.height,
             "png": "data:image/png;base64," + base64.b64encode(cut.to_png(sp)).decode()}
            for n, sp in enumerate(sprites, 1) if sp is not None]}, 200
    metas = []
    for n, sp in enumerate(sprites, 1):
        if sp is None:
            continue
        png = cut.to_png(sp)
        metas.append(store.save_asset("sprites", png, "%s-%d" % (base, n), {"source": "split", "photocraft": used}, orig_bytes=png))
    return {"sprites": metas, "photocraft": used, "skipped": skipped}, 200


@app.route("/api/sprites/detect", methods=["POST"])
def sprites_detect():
    """Boxes for the separate figures in an image, for the split panel to start from. ?async=1 runs it as a background job
    (-> 202 {job_id}, poll /api/work/<id>): a phone cuts a long request when its tab goes to the background."""
    img = _body_image()
    people = request.args.get("people") == "1"
    if request.args.get("async") == "1":
        return jsonify({"job_id": work.start(lambda: _detect_step(img, people), "people" if people else "blobs")}), 202
    payload, code = _detect_step(img, people)
    return jsonify(payload), code


@app.route("/api/sprites/split", methods=["POST"])
def sprites_split():
    """One image with several characters -> one cut-out sprite per character (?boxes=[[x,y,w,h(,character)],...]). ?preview=1 returns the sprites as data URLs and saves nothing. ?async=1: background job, see /api/work/<id>."""
    img = _body_image()
    args = (request.args.get("boxes"), request.args.get("photocraft", "1") != "0", request.args.get("name") or "split", request.args.get("preview") == "1")
    if request.args.get("async") == "1":
        return jsonify({"job_id": work.start(lambda: _split_step(img, *args), "split")}), 202
    payload, code = _split_step(img, *args)
    return jsonify(payload), code


@app.route("/api/work/<jid>")
def work_get(jid):
    """State of a background step: {status: queued|running|done|error, elapsed, result?, error?}."""
    j = work.get(jid)
    return (jsonify(j), 200) if j else (jsonify({"error": "unknown job (it may be over an hour old)"}), 404)


@app.route("/api/sprites/<aid>/image", methods=["PUT"])
def sprite_replace(aid):
    img = _body_image().convert("RGBA")
    if not store.get_meta("sprites", aid):
        return jsonify({"error": "not found"}), 404
    store.save_asset("sprites", cut.to_png(img), None, {"edited": True}, aid=aid)
    return jsonify(store.get_meta("sprites", aid))


@app.route("/api/sprites/<aid>/regenerate", methods=["POST"])
def sprite_regenerate(aid):
    """Redraw the whole sprite with itself as the reference (PromptForge img2img). Returns a job id; /api/jobs/<id> reports the stage."""
    try:
        return jsonify({"job_id": gen.start_regenerate(aid, request.get_json(silent=True) or {})})
    except KeyError:
        return jsonify({"error": "not found"}), 404
    except ValueError as e:
        return jsonify({"error": str(e)}), 400


@app.route("/api/sprites/<aid>/suggest", methods=["POST"])
def sprite_suggest(aid):
    """Ask CharacterForge (-> Agent Manager: vision model describes the sprite, writer model writes a prompt and says which character it is). {hint?} -> {id}."""
    try:
        return jsonify({"id": gen.suggest_start(aid, str((request.get_json(silent=True) or {}).get("hint") or ""))})
    except KeyError:
        return jsonify({"error": "not found"}), 404
    except ValueError as e:
        return jsonify({"error": str(e)}), 503


@app.route("/api/suggest/<rid>")
def suggest_get(rid):
    try:
        st = gen.suggest_status(rid)
    except ValueError as e:
        return jsonify({"error": str(e)}), 503
    return (jsonify(st), 200) if st else (jsonify({"error": "unknown request"}), 404)


@app.route("/api/regenerate/<jid>/image")
def regenerate_preview(jid):
    png = gen.regen_png(jid)
    return send_file(io.BytesIO(png), mimetype="image/png") if png else (jsonify({"error": "no result"}), 404)


@app.route("/api/regenerate/<jid>/save", methods=["POST"])
def regenerate_save(jid):
    """Keep a finished regeneration as a NEW sprite (the original is untouched), linked back to it by `parent`."""
    png, j = gen.regen_png(jid), gen.job(jid)
    if not png or not j:
        return jsonify({"error": "no finished regeneration with that id"}), 404
    parent = store.get_meta("sprites", j["sprite"]) or {}
    name = (request.get_json(silent=True) or {}).get("name") or ("%s-regen" % parent.get("name", "sprite"))
    return jsonify(store.save_asset("sprites", png, name, {"source": "regenerated", "parent": j["sprite"], "params": j["params"],
                                                         "seed": j.get("seed")}, orig_bytes=png))


@app.route("/api/sprites/<aid>/monochrome", methods=["POST"])
def sprite_monochrome(aid):
    """A greyscale copy of a sprite as a NEW sprite linked back by `parent` (the original is untouched); keeps its scale and origin."""
    meta = store.get_meta("sprites", aid)
    if not meta:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True) or {}
    contrast = b.get("contrast", 1.2)
    if isinstance(contrast, bool) or not isinstance(contrast, (int, float)) or not math.isfinite(contrast) or not 0.5 <= contrast <= 3:
        raise store.StoreError("contrast must be a number from 0.5 to 3: %r" % (contrast,))
    contrast = float(contrast)
    name = str(b.get("name") or "").strip()[:80] or ("%s B&W" % meta.get("name", aid))
    png = cut.to_png(cut.monochrome(cut.load(store.read_asset("sprites", aid)), contrast))
    new = {"source": "monochrome", "parent": aid, "contrast": contrast}
    for k in ("scale", "origin"):
        if meta.get(k) is not None:
            new[k] = meta[k]
    return jsonify(store.save_asset("sprites", png, name, new, orig_bytes=png))


def _sprite_action_step(aid, action):
    """-> (payload, http status). Shared by the direct route and (future) background job."""
    if not store.get_meta("sprites", aid):
        return {"error": "not found"}, 404
    cur, orig = store.asset_path("sprites", aid), store.asset_path("sprites", aid, orig=True)
    if action == "clean":
        out = cut.keep_main_figure(cut.load(open(cur, "rb").read()))
    elif action == "restore":
        if not os.path.isfile(orig):
            return {"error": "no original kept for this sprite"}, 409
        out = cut.load(open(orig, "rb").read())
    elif action == "recut":
        out = cut.cut_out(cut.load(open(orig if os.path.isfile(orig) else cur, "rb").read()))
    else:
        return {"error": "unknown action"}, 404
    store.save_asset("sprites", cut.to_png(out), None, {"edited": action != "restore"}, aid=aid)
    return store.get_meta("sprites", aid), 200


@app.route("/api/sprites/<aid>/<action>", methods=["POST"])
def sprite_action(aid, action):
    payload, code = _sprite_action_step(aid, action)
    return jsonify(payload), code


# scenes -----------------------------------------------------------------------------------------

@app.route("/api/scenes", methods=["GET", "POST"])
def scenes():
    if request.method == "GET":
        return jsonify(store.list_scenes())
    b = request.get_json(silent=True) or {}
    s = store.blank_scene(str(b.get("name") or "Untitled scene"))
    return jsonify(store.save_scene(s))


@app.route("/api/scenes/<sid>", methods=["GET", "PUT", "DELETE"])
def scene(sid):
    if request.method == "DELETE":
        store.delete_scene(sid)
        return jsonify({"ok": True})
    if request.method == "PUT":
        b = request.get_json(silent=True) or {}
        b["id"] = sid
        return jsonify(store.save_scene(b))
    s = store.get_scene(sid)
    return (jsonify(s), 200) if s else (jsonify({"error": "not found"}), 404)


# (name, default, low, high) for the numbers /arrange accepts; out-of-range values are clamped, not errors
ARRANGE_NUMBERS = (("radius", 0.2, 0.03, 0.6), ("depth", 0.4, 0.1, 1.0), ("arc_start", 180.0, -720.0, 720.0),
                   ("arc_end", 180.0, -720.0, 720.0), ("depth_scale", 0.25, 0.0, 0.6))


def _number(b, name, default, lo, hi):
    v = b.get(name, default)
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise store.StoreError("%s must be a number" % name)
    return max(lo, min(hi, float(v)))


@app.route("/api/scenes/<sid>/arrange", methods=["POST"])
def scene_arrange(sid):
    s = store.get_scene(sid)
    if not s:
        return jsonify({"error": "not found"}), 404
    b = request.get_json(silent=True) or {}
    if b.get("mode") != "surround":
        raise store.StoreError("unknown mode %r (only 'surround')" % (b.get("mode"),))
    s = store.clean_scene(s)
    if len(s["layers"]) < 2:
        raise store.StoreError("arranging needs at least 2 layers")
    if any(ly.get("type") == "banner" for ly in s["layers"]):
        raise store.StoreError("remove the banner layers before arranging")
    focal = b.get("focal")
    if not isinstance(focal, str) or focal not in [ly["id"] for ly in s["layers"]]:
        raise store.StoreError("focal must be the id of a layer in this scene")
    nums = {name: _number(b, name, d, lo, hi) for name, d, lo, hi in ARRANGE_NUMBERS}
    facing = b.get("facing", "none")
    if facing not in ("none", "right", "left"):
        raise store.StoreError("facing must be none, right or left")
    gap = _number(b, "min_gap", 0.02, 0.0, 0.3)
    sprites = lambda aid: store.load_asset("sprites", aid)
    aspects = {}
    for ly in s["layers"]:
        im = sprites(ly["sprite"]) if ly["sprite"] not in aspects else None
        if im is None:
            continue
        try:
            im = cut.crop_to_content(im.convert("RGBA"))      # composite draws the cropped content, so the width is the content's
        except ValueError:
            continue
        aspects[ly["sprite"]] = im.size[0] / im.size[1]
    return jsonify(store.save_scene(arrange.surround(s, focal, facing=facing, aspects=aspects, min_gap=gap, scales=_scales(s), **nums)))


_SHOT_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,40}$")


def _crop_box(arg, W, H):
    """`crop=x,y,w,h` (fractions of the scene) -> the pixel box (left, top, right, bottom). StoreError naming crop when it is not a window inside the scene."""
    try:
        v = [float(t) for t in arg.split(",")]
    except ValueError:
        v = []
    if len(v) != 4 or not all(math.isfinite(t) for t in v):
        raise store.StoreError("crop must be four numbers x,y,w,h (fractions of the scene): %r" % arg)
    x, y, w, h = v
    eps = 1e-9
    if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > 1 + eps or y + h > 1 + eps:
        raise store.StoreError("crop must lie inside the scene (x,y >= 0, w,h > 0, x+w <= 1, y+h <= 1): %r" % arg)
    l, t = round(x * W), round(y * H)
    return l, t, max(l + 1, min(W, round((x + w) * W))), max(t + 1, min(H, round((y + h) * H)))


def _size_arg(arg):
    m = re.match(r"^(\d{1,5})x(\d{1,5})$", arg or "")
    if not m or not all(16 <= int(g) <= 4096 for g in m.groups()):
        raise store.StoreError("size must be WxH with each side 16 to 4096: %r" % arg)
    return int(m.group(1)), int(m.group(2))


@app.route("/api/scenes/<sid>/export", methods=["POST", "GET"])
def scene_export(sid):
    s = store.get_scene(sid)
    if not s:
        return jsonify({"error": "not found"}), 404
    s = store.clean_scene(s)
    crop, size = request.args.get("crop"), request.args.get("size")
    name = request.args.get("name")
    save = request.method == "POST" and request.args.get("save") == "1"
    box = _crop_box(crop, s["width"], s["height"]) if crop is not None else None
    wh = _size_arg(size) if size is not None else None
    if save and name is not None and not _SHOT_NAME.match(name):
        raise store.StoreError("name must be letters, digits, _ or - (1 to 41 characters, starting with a letter or digit): %r" % name)
    frame = cut.composite(s, lambda aid: store.load_asset("backgrounds", aid), lambda aid: store.load_asset("sprites", aid), scales=_scales(s))
    if box:
        frame = frame.crop(box)
    if wh and wh != frame.size:
        frame = frame.resize(wh, Image.LANCZOS)
    buf = io.BytesIO()
    frame.save(buf, "PNG")
    if save:
        # Explicit save for VideoForge's still picker: atomic (temp file in the same folder, then
        # os.replace) so concurrent saves of one scene never leave a torn file. Plain export writes nothing.
        stem = sid if name is None else "%s--%s" % (sid, name)
        d = store._dir("exports")
        final = os.path.join(d, stem + ".png")
        tmp = "%s.%d.%s.tmp" % (final, os.getpid(), os.urandom(4).hex())
        try:
            with open(tmp, "wb") as f:
                f.write(buf.getvalue())
            os.replace(tmp, final)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return jsonify({"ok": True, "path": "exports/" + stem + ".png", "name": stem,
                        "width": frame.size[0], "height": frame.size[1]})
    buf.seek(0)
    return send_file(buf, mimetype="image/png", download_name=sid + ".png", as_attachment=request.args.get("download") == "1")


# ---- squads: several member stills composed into one group image (core/squad.py) ----
def _image_roots():
    return tuple(r for r in (os.environ.get("SCENEFORGE_IMAGE_ROOTS") or "").split(os.pathsep) if r)


@app.route("/api/squads", methods=["GET"])
def squads_list():
    d = os.path.join(store.DATA, "squads")
    ids = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
    return jsonify(ids)


@app.route("/api/squads/compose", methods=["POST"])
def squads_compose():
    spec = request.get_json(silent=True)
    png, white, meta = squad.compose(spec, roots=_image_roots())
    sid = squad.save(png, white, meta, name=(spec or {}).get("name"))
    base = "/api/squads/%s" % sid
    return jsonify({"id": sid, "image": base + "/image", "white": base + "/image?variant=white", "layout_url": base + "/layout",
                    "path": "squads/%s.png" % sid, "layout": meta})


@app.route("/api/squads/<sid>/image")
def squads_image(sid):
    blob, ctype = squad.read(sid, "white" if request.args.get("variant") == "white" else None)
    return send_file(io.BytesIO(blob), mimetype=ctype)


@app.route("/api/squads/<sid>/layout")
def squads_layout(sid):
    blob, _ = squad.read(sid, "layout")
    return app.response_class(blob, mimetype="application/json")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=PORT, threaded=True)
