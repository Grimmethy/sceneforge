import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ["SCENEFORGE_DATA"] = tempfile.mkdtemp(prefix="sf-test-")

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import cut, store  # noqa: E402


def png(color, size=(100, 100), mode="RGB"):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


class AppTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def test_health_and_library_round_trip(self):
        self.assertTrue(self.c.get("/api/health").get_json()["ok"])
        r = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (200, 100)))
        self.assertEqual(r.status_code, 200)
        bid = r.get_json()["id"]
        listed = {x["id"]: x for x in self.c.get("/api/backgrounds").get_json()}
        self.assertIn(bid, listed)
        self.assertEqual(listed[bid]["name"], "Field")
        self.assertEqual(self.c.get("/api/backgrounds/%s/image" % bid).status_code, 200)
        s = self.c.post("/api/sprites/upload?name=Goat", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()
        self.assertEqual(self.c.get("/api/sprites/%s/image" % s["id"]).status_code, 200)
        self.assertEqual(self.c.patch("/api/sprites/%s" % s["id"], json={"name": "Goat 2"}).get_json()["name"], "Goat 2")
        self.assertEqual(self.c.delete("/api/sprites/%s" % s["id"]).status_code, 200)
        self.assertNotIn(s["id"], [a["id"] for a in self.c.get("/api/sprites").get_json()])

    def test_saved_scene_template_text_for_the_backdrop_form(self):
        import json as _json
        from unittest import mock
        from core import gen
        with mock.patch.object(gen, "_req", return_value=_json.dumps({"value": " a classroom, desks "}).encode()) as req:
            r = self.c.get("/api/locations/high school classroom")
        self.assertEqual(r.get_json(), {"name": "high school classroom", "text": "a classroom, desks"})
        self.assertEqual(req.call_args[0][2], {"action": "get", "target": "backgrounds", "key": "high school classroom"})
        with mock.patch.object(gen, "_req", return_value=_json.dumps({"value": ""}).encode()):
            self.assertEqual(self.c.get("/api/locations/nope").status_code, 404)

    def test_rejects_bad_input(self):
        self.assertEqual(self.c.post("/api/backgrounds/upload", data=b"not an image").status_code, 400)
        self.assertEqual(self.c.get("/api/bogus").status_code, 404)
        self.assertEqual(self.c.get("/api/sprites/..%2Fx/image").status_code, 404)
        self.assertEqual(self.c.post("/api/sprites/generate", json={}).status_code, 400)

    def test_scene_save_validates_and_exports(self):
        bid = self.c.post("/api/backgrounds/upload?name=B", data=png((50, 50, 200), (320, 180))).get_json()["id"]
        sid = self.c.post("/api/sprites/upload?name=S", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Test"}).get_json()
        sc.update(background={"id": bid}, width=640, height=360,
                  layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}, {"id": "b", "sprite": "gone", "x": 0.2}])
        saved = self.c.put("/api/scenes/" + sc["id"], json=sc).get_json()
        self.assertEqual(len(saved["layers"]), 2)
        r = self.c.post("/api/scenes/%s/export" % sc["id"])
        self.assertEqual(r.status_code, 200)
        img = Image.open(io.BytesIO(r.data)).convert("RGB")
        self.assertEqual(img.size, (640, 360))
        self.assertNotEqual(img.getpixel((320, 250)), img.getpixel((10, 10)))      # sprite body over the sky
        bad = dict(sc, layers=[{"sprite": "x", "h": "tall"}])
        self.assertEqual(self.c.put("/api/scenes/" + sc["id"], json=bad).status_code, 400)

    def test_eraser_edit_and_restore(self):
        sid = self.c.post("/api/sprites/upload?name=E", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        edited = Image.new("RGBA", (40, 100), (255, 0, 0, 255))
        edited.paste((0, 0, 0, 0), (0, 0, 40, 50))
        buf = io.BytesIO()
        edited.save(buf, "PNG")
        self.assertEqual(self.c.put("/api/sprites/%s/image" % sid, data=buf.getvalue()).status_code, 200)
        cur = Image.open(io.BytesIO(self.c.get("/api/sprites/%s/image" % sid).data))
        self.assertEqual(cur.getpixel((5, 5))[3], 0)
        self.assertEqual(self.c.post("/api/sprites/%s/restore" % sid).status_code, 200)
        cur = Image.open(io.BytesIO(self.c.get("/api/sprites/%s/image" % sid).data))
        self.assertEqual(cur.getpixel((5, 5))[3], 255)

    def test_concurrent_exports_no_collision(self):
        """Two threads exporting the same scene must not collide: each gets a valid PNG, and no
        file is left behind in data/exports (the composite is rendered into an in-memory buffer)."""
        import threading
        bid = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (320, 180))).get_json()["id"]
        sid = self.c.post("/api/sprites/upload?name=Goat", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Test"}).get_json()
        sc.update(background={"id": bid}, width=320, height=180,
                  layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}])
        saved = self.c.put("/api/scenes/" + sc["id"], json=sc).get_json()
        self.assertEqual(saved.get("width"), 320)
        self.assertEqual(saved.get("height"), 180)
        scene_id = sc["id"]

        results = []
        errors = []

        def export():
            try:
                r = self.c.post("/api/scenes/%s/export" % scene_id)
                results.append(r)
            except Exception as e:
                errors.append(e)

        t1 = threading.Thread(target=export)
        t2 = threading.Thread(target=export)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        self.assertEqual(len(errors), 0, "No errors during concurrent export: %s" % errors)
        self.assertEqual(len(results), 2)
        for r in results:
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers.get("Content-Type"), "image/png")
            img = Image.open(io.BytesIO(r.data)).convert("RGB")
            self.assertEqual(img.size, (320, 180))

        exports_dir = os.path.join(forge.store.DATA, "exports")
        left = [f for f in (os.listdir(exports_dir) if os.path.isdir(exports_dir) else []) if f.startswith(scene_id)]
        self.assertEqual(left, [], "a plain export must write nothing to data/exports (rendering is in-memory)")

    def _scene(self, w=320, h=180):
        bid = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (w, h))).get_json()["id"]
        sid = self.c.post("/api/sprites/upload?name=Goat", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Save"}).get_json()
        sc.update(background={"id": bid}, width=w, height=h, layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}])
        self.c.put("/api/scenes/" + sc["id"], json=sc)
        return sc["id"]

    def _exported(self, scene_id):
        d = os.path.join(forge.store.DATA, "exports")
        return sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.startswith(scene_id))

    def test_export_save_writes_png_and_returns_path(self):
        scene_id = self._scene(320, 180)
        r = self.c.post("/api/scenes/%s/export?save=1" % scene_id)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json(), {"ok": True, "path": "exports/%s.png" % scene_id, "name": scene_id, "width": 320, "height": 180})
        path = os.path.join(forge.store.DATA, "exports", scene_id + ".png")
        img = Image.open(path)
        self.assertEqual(img.size, (320, 180))
        self.assertNotEqual(img.convert("RGB").getpixel((160, 140)), img.convert("RGB").getpixel((5, 5)))   # the sprite is in it
        self.c.post("/api/scenes/%s/export?save=1" % scene_id)       # again: overwrites, no temp file left
        self.assertEqual(self._exported(scene_id), [scene_id + ".png"])

    def test_export_save_concurrent_leaves_one_valid_file(self):
        import threading
        scene_id = self._scene()
        codes = []
        ts = [threading.Thread(target=lambda: codes.append(self.c.post("/api/scenes/%s/export?save=1" % scene_id).status_code)) for _ in range(4)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        self.assertEqual(codes, [200] * 4)
        self.assertEqual(self._exported(scene_id), [scene_id + ".png"])
        Image.open(os.path.join(forge.store.DATA, "exports", scene_id + ".png")).load()

    def test_export_save_failure_leaves_no_temp_file(self):
        from unittest import mock
        scene_id = self._scene()
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            c = forge.app.test_client()
            with self.assertRaises(OSError):
                forge.app.config["PROPAGATE_EXCEPTIONS"] = True
                c.post("/api/scenes/%s/export?save=1" % scene_id)
        forge.app.config["PROPAGATE_EXCEPTIONS"] = None
        self.assertEqual(self._exported(scene_id), [])

    def test_export_save_only_on_post_with_save_and_known_scene(self):
        scene_id = self._scene()
        self.assertEqual(self.c.post("/api/scenes/%s/export" % scene_id).mimetype, "image/png")
        r = self.c.get("/api/scenes/%s/export?save=1" % scene_id)
        self.assertEqual(r.mimetype, "image/png")
        self.assertEqual(self._exported(scene_id), [])
        self.assertEqual(self.c.post("/api/scenes/nope/export?save=1").status_code, 404)


class CutTest(unittest.TestCase):
    def test_keep_main_figure_drops_far_blob_keeps_near_small_one(self):
        im = Image.new("RGBA", (300, 200), (0, 0, 0, 0))
        im.paste((0, 0, 0, 255), (10, 10, 110, 190))        # figure
        im.paste((0, 0, 0, 255), (114, 100, 124, 110))      # a held prop right beside it
        im.paste((0, 0, 0, 255), (250, 150, 290, 190))      # a stray far away
        a = cut.keep_main_figure(im).split()[3]
        self.assertEqual(a.getpixel((50, 50)), 255)
        self.assertEqual(a.getpixel((119, 105)), 255)
        self.assertEqual(a.getpixel((270, 170)), 0)

    def test_flip_and_missing_assets(self):
        sc = {"width": 100, "height": 100, "background": None,
              "layers": [{"sprite": "s", "x": .5, "y": 1.0, "h": .5, "flip": True, "shadow": False, "tint": 0, "opacity": 1},
                         {"sprite": "missing", "x": .5, "y": 1.0, "h": .5, "flip": False, "shadow": False, "tint": 0, "opacity": 1}]}
        spr = Image.new("RGBA", (20, 40), (0, 0, 255, 255))
        spr.paste((255, 0, 0, 255), (0, 0, 10, 40))          # red left half, blue right half
        out = cut.composite(sc, lambda i: None, lambda i: spr if i == "s" else None)
        self.assertEqual(out.getpixel((60, 75)), (255, 0, 0))   # flipped: red is now on the right
        self.assertEqual(out.getpixel((40, 75)), (0, 0, 255))


class SplitTest(unittest.TestCase):
    """Splitting a multi-character image: per-box crops, PhotoCraft outlines trim a neighbour's leak."""

    def setUp(self):
        self.c = forge.app.test_client()
        from core import split
        self.split = split

    def fake_cut(self, imgs):      # opaque everywhere: every crop "leaks" its neighbours
        return [i.convert("RGBA") for i in imgs]

    def test_boxes_are_clamped_and_tiny_ones_refused(self):
        self.assertEqual(self.split.clamp_box((-10, -10, 50, 50), (100, 100)), (0, 0, 40, 40))
        with self.assertRaises(ValueError):
            self.split.clamp_box((10, 10, 3, 50), (100, 100))

    def test_neighbour_outline_is_subtracted(self):
        import numpy as np
        from unittest import mock
        img = Image.new("RGB", (100, 40), (50, 50, 50))
        m0, m1 = np.zeros((40, 100), bool), np.zeros((40, 100), bool)
        m0[:, :40] = True
        m1[:, 45:] = True
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), \
                mock.patch.object(self.split, "cli_path", return_value="x"), \
                mock.patch.object(self.split, "object_mask", side_effect=[m0, m1]):
            sprites, used = self.split.split_characters(img, [(0, 0, 50, 40), (50, 0, 50, 40)])
        self.assertTrue(used)
        self.assertGreater(sprites[0].width, 30)
        self.assertLess(sprites[0].width, 45)                # the padded crop reached to x=54; the neighbour's outline (from 45) is cut off

    def test_extra_box_joins_a_character_and_claims_its_pixels(self):
        import numpy as np
        from unittest import mock
        img = Image.new("RGB", (100, 40), (50, 50, 50))
        pig, goat_body, goat_head = (np.zeros((40, 100), bool) for _ in range(3))
        pig[:, :70] = True                     # the pig's outline wrongly also covers the goat's head (x 50..70)
        goat_body[:, 75:] = True
        goat_head[:, 50:70] = True
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), \
                mock.patch.object(self.split, "cli_path", return_value="x"), \
                mock.patch.object(self.split, "object_mask", side_effect=[pig, goat_body, goat_head]):
            sprites, used = self.split.split_characters(
                img, [(0, 0, 70, 40, 1), (75, 0, 25, 40, 2), (50, 0, 28, 40, 2)])
        self.assertEqual(len(sprites), 2)                    # two characters from three boxes
        self.assertLess(sprites[0].width, 52)                # the pig lost the head region it also "covered"
        self.assertGreater(sprites[1].width, 40)             # the goat spans head (x 50) to body (x 100)

    def test_claim_stays_inside_its_box(self):
        import numpy as np
        from unittest import mock
        img = Image.new("RGB", (100, 40), (50, 50, 50))
        pig = np.zeros((40, 100), bool); pig[:, :40] = True
        goat = np.zeros((40, 100), bool); goat[:, 60:] = True
        spill = np.zeros((40, 100), bool); spill[:, 20:] = True      # the part's outline spills over the pig (x 20..40)
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), \
                mock.patch.object(self.split, "cli_path", return_value="x"), \
                mock.patch.object(self.split, "object_mask", side_effect=[pig, goat, spill]):
            sprites, _ = self.split.split_characters(img, [(0, 0, 40, 40, 1), (60, 0, 40, 40, 2), (50, 0, 20, 40, 2)])
        self.assertGreater(sprites[0].width, 35)             # the pig keeps its body: the claim was cut to the box (x 50..70)

    def test_box_shapes_are_validated(self):
        with self.assertRaises(ValueError):
            self.split.parse_boxes([[0, 0, 20]], (100, 100))
        keys = [k for _, k in self.split.parse_boxes([[0, 0, 20, 20], [0, 0, 20, 20, 3], [30, 0, 20, 20, 3]], (100, 100))]
        self.assertEqual(keys[1], keys[2])
        self.assertNotEqual(keys[0], keys[1])

    def test_preview_returns_pngs_and_saves_nothing(self):
        import base64
        from unittest import mock
        before = len(self.c.get("/api/sprites").get_json())
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), mock.patch.object(self.split, "cli_path", return_value=None):
            r = self.c.post("/api/sprites/split?preview=1&name=pv&boxes=[[0,0,40,80],[60,0,40,80]]", data=png((9, 9, 9), (100, 80)))
        j = r.get_json()
        self.assertEqual(r.status_code, 200)
        self.assertEqual([s["name"] for s in j["sprites"]], ["pv-1", "pv-2"])
        raw = base64.b64decode(j["sprites"][0]["png"].split(",", 1)[1])
        self.assertEqual(Image.open(io.BytesIO(raw)).size, (j["sprites"][0]["w"], j["sprites"][0]["h"]))
        self.assertEqual(len(self.c.get("/api/sprites").get_json()), before)

    def wait_work(self, jid, timeout=10):
        import time
        end = time.time() + timeout
        while time.time() < end:
            j = self.c.get("/api/work/" + jid).get_json()
            if j["status"] in ("done", "error"):
                return j
            time.sleep(0.02)
        self.fail("background step never finished")

    def test_async_preview_is_a_background_job_with_the_same_result(self):
        """A phone cuts a long request when its tab goes to the background ('Failed to fetch'), so the slow steps can run as jobs."""
        from unittest import mock
        body = png((9, 9, 9), (100, 80))
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), mock.patch.object(self.split, "cli_path", return_value=None):
            direct = self.c.post("/api/sprites/split?preview=1&name=pv&boxes=[[0,0,40,80],[60,0,40,80]]", data=body).get_json()
            r = self.c.post("/api/sprites/split?preview=1&name=pv&async=1&boxes=[[0,0,40,80],[60,0,40,80]]", data=body)
            self.assertEqual(r.status_code, 202)
            j = self.wait_work(r.get_json()["job_id"])
        self.assertEqual(j["status"], "done")
        self.assertEqual([x["name"] for x in j["result"]["sprites"]], [x["name"] for x in direct["sprites"]])
        self.assertIn("elapsed", j)

    def test_async_detect_returns_boxes_and_a_failed_step_reports_why(self):
        from unittest import mock
        with mock.patch.object(self.split, "detect_boxes", return_value=[[1, 2, 30, 40]]):
            jid = self.c.post("/api/sprites/detect?async=1", data=png((9, 9, 9), (100, 80))).get_json()["job_id"]
            j = self.wait_work(jid)
        self.assertEqual((j["status"], j["result"]["boxes"], j["result"]["method"]), ("done", [[1, 2, 30, 40]], "blobs"))
        with mock.patch.object(self.split, "detect_people", side_effect=ValueError("ComfyUI is not installed")):
            jid = self.c.post("/api/sprites/detect?async=1&people=1", data=png((9, 9, 9), (100, 80))).get_json()["job_id"]
            e = self.wait_work(jid)
        self.assertEqual(e["status"], "error")
        self.assertIn("ComfyUI is not installed", e["error"])
        self.assertNotIn("result", e)

    def test_a_crashing_step_still_ends_in_error_not_a_forever_running_job(self):
        from core import work
        jid = work.start(lambda: 1 / 0, "boom")
        j = self.wait_work(jid)
        self.assertEqual(j["status"], "error")
        self.assertIn("division by zero", j["error"])

    def test_unknown_job_is_404_and_old_jobs_are_pruned(self):
        from core import work
        self.assertEqual(self.c.get("/api/work/nope").status_code, 404)
        ids = [work.start(lambda: ({"n": i}, 200), "t") for i in range(work.MAX_JOBS + 3)]
        self.assertLessEqual(len(work._jobs), work.MAX_JOBS)
        self.assertIsNone(work.get(ids[0]))                      # the oldest went

    def test_people_become_boxes_and_small_detections_are_dropped(self):
        def person(nose, neck, extra):
            kps = [None] * 18
            kps[0], kps[1] = nose + [0.9], neck + [0.9]
            for i, pt in enumerate(extra, 2):
                kps[i] = pt + [0.8]
            return {"kps": kps, "parts": 2 + len(extra), "score": 5.0}
        ppl = [person([300, 100], [300, 160], [[250, 170], [350, 170]]),
               person([100, 120], [100, 180], [[60, 190], [140, 190]]),
               {"kps": [[5, 5, 1]] + [None] * 17, "parts": 1, "score": 0.5}]       # a stray point: not a person
        boxes = self.split.people_to_boxes(ppl, (500, 400))
        self.assertEqual(len(boxes), 2)
        self.assertLess(boxes[0][0], boxes[1][0])                          # left to right
        x, y, w, h = boxes[0]
        self.assertTrue(x <= 60 and x + w >= 140 and y <= 120 and y + h > 190)   # covers its keypoints and extends below them

    def test_detect_people_route_reports_missing_comfyui(self):
        from unittest import mock
        with mock.patch.object(self.split, "comfy_python", return_value=None):
            r = self.c.post("/api/sprites/detect?people=1", data=png((9, 9, 9), (100, 80)))
        self.assertEqual(r.status_code, 503)
        self.assertIn("OpenPose", r.get_json()["error"])

    def test_detect_people_route_returns_boxes(self):
        from unittest import mock
        with mock.patch.object(self.split, "detect_people", return_value=[[1, 2, 30, 40]]):
            j = self.c.post("/api/sprites/detect?people=1", data=png((9, 9, 9), (100, 80))).get_json()
        self.assertEqual((j["boxes"], j["method"]), ([[1, 2, 30, 40]], "people"))

    def test_transparent_images_are_flattened_onto_white(self):
        img = Image.new("RGBA", (4, 1), (0, 0, 0, 0))            # transparent, with black stored underneath
        img.putpixel((0, 0), (200, 10, 10, 255))
        out = self.split.flat_rgb(img)
        self.assertEqual((out.getpixel((0, 0)), out.getpixel((3, 0))), ((200, 10, 10), (255, 255, 255)))
        self.assertEqual(self.split.flat_rgb(Image.new("RGB", (2, 2), (5, 6, 7))).getpixel((0, 0)), (5, 6, 7))

    def test_a_character_with_nothing_left_is_skipped_not_fatal(self):
        import numpy as np
        from unittest import mock
        img = Image.new("RGB", (100, 40), (50, 50, 50))
        big = np.zeros((40, 100), bool); big[:, :] = True
        small = np.zeros((40, 100), bool); small[:, 10:30] = True      # inside the big one's outline: it is claimed entirely
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), \
                mock.patch.object(self.split, "cli_path", return_value="x"), \
                mock.patch.object(self.split, "object_mask", side_effect=[big, None]):
            sprites, used = self.split.split_characters(img, [(0, 0, 100, 40), (10, 0, 20, 40)])
        self.assertIsNotNone(sprites[0])
        self.assertIsNone(sprites[1])
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), mock.patch.object(self.split, "cli_path", return_value="x"), \
                mock.patch.object(self.split, "object_mask", side_effect=[big, None]):
            j = self.c.post("/api/sprites/split?preview=1&name=e&boxes=[[0,0,100,40],[10,0,20,40]]", data=png((9, 9, 9), (100, 40))).get_json()
        self.assertEqual([s["name"] for s in j["sprites"]], ["e-1"])
        self.assertEqual(j["skipped"], [2])

    def test_split_route_saves_one_sprite_per_box(self):
        from unittest import mock
        with mock.patch.object(cut, "cut_out_many", self.fake_cut), mock.patch.object(self.split, "cli_path", return_value=None):
            r = self.c.post("/api/sprites/split?name=crowd&boxes=[[0,0,40,80],[60,0,40,80]]", data=png((9, 9, 9), (100, 80)))
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual([m["name"] for m in j["sprites"]], ["crowd-1", "crowd-2"])
        self.assertFalse(j["photocraft"])
        self.assertEqual(self.c.get("/api/sprites/%s/image" % j["sprites"][1]["id"]).status_code, 200)

    def test_split_route_rejects_a_bad_box(self):
        r = self.c.post("/api/sprites/split?boxes=[[0,0,2,2]]", data=png((9, 9, 9), (100, 80)))
        self.assertEqual(r.status_code, 400)


class RegenerateTest(unittest.TestCase):
    """Sprite -> PromptForge /api/regenerate -> cut out -> preview -> saved as a NEW sprite linked to the original (fake PromptForge)."""

    def setUp(self):
        import http.server
        import threading
        from core import gen
        self.gen = gen
        self.seen = {}
        test = self
        result = png((10, 160, 10), (64, 96))

        class PF(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, body, ctype="application/json"):
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                test.seen["body"] = self.rfile.read(int(self.headers["Content-Length"]))
                self._send(b'{"job_id":"j1","seed":5}')

            def do_GET(self):
                if self.path.endswith("result.png"):
                    self._send(result, "image/png")
                else:
                    self._send(b'{"status":"done"}')

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), PF)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.real_sleep = gen.time.sleep       # gen.time IS the time module: patching sleep below must not stop wait()
        self.old = (gen.PF_URL, cut.cut_out, cut.keep_main_figure, gen.time.sleep)
        gen.PF_URL = "http://127.0.0.1:%d" % self.srv.server_port
        cut.cut_out = lambda img: img.convert("RGBA")
        cut.keep_main_figure = lambda img, **k: img
        gen.time.sleep = lambda s: None
        self.c = forge.app.test_client()

    def tearDown(self):
        self.srv.shutdown()
        self.gen.PF_URL, cut.cut_out, cut.keep_main_figure, self.gen.time.sleep = self.old

    def wait(self, jid):
        for _ in range(200):
            j = self.c.get("/api/jobs/" + jid).get_json()
            if j["status"] != "running":
                return j
            self.real_sleep(0.02)
        self.fail("job never finished")

    def test_needs_a_prompt_and_a_real_sprite(self):
        s = self.c.post("/api/sprites/upload?name=Pig", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()
        self.assertEqual(self.c.post("/api/sprites/%s/regenerate" % s["id"], json={}).status_code, 400)
        self.assertEqual(self.c.post("/api/sprites/nope/regenerate", json={"prompt": "pig"}).status_code, 404)

    def test_preview_then_save_links_to_the_original(self):
        s = self.c.post("/api/sprites/upload?name=Pig", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()
        r = self.c.post("/api/sprites/%s/regenerate" % s["id"], json={"prompt": "pig gentleman", "denoise": 5})
        j = self.wait(r.get_json()["job_id"])
        self.assertEqual(j["status"], "done", j)
        self.assertEqual(j["params"]["denoise"], 0.9)                 # clamped
        self.assertIn(b'name="prompt"', self.seen["body"])
        self.assertEqual(self.c.get("/api/regenerate/%s/image" % j["id"]).status_code, 200)
        before = len(self.c.get("/api/sprites").get_json())
        m = self.c.post("/api/regenerate/%s/save" % j["id"], json={"name": "Pig v2"}).get_json()
        self.assertEqual((m["name"], m["parent"], m["source"]), ("Pig v2", s["id"], "regenerated"))
        self.assertEqual(len(self.c.get("/api/sprites").get_json()), before + 1)
        self.assertEqual(self.c.post("/api/regenerate/zzz/save", json={}).status_code, 404)

    def test_promptforge_down_reports_the_error(self):
        s = self.c.post("/api/sprites/upload?name=Pig", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()
        self.gen.PF_URL = "http://127.0.0.1:1"
        j = self.wait(self.c.post("/api/sprites/%s/regenerate" % s["id"], json={"prompt": "pig"}).get_json()["job_id"])
        self.assertEqual(j["status"], "error")
        self.assertTrue(j["error"])


class SuggestTest(unittest.TestCase):
    """Suggest prompt: the sprite goes to CharacterForge (fake here) flattened onto grey, status is proxied."""

    def setUp(self):
        import http.server
        import threading
        from core import gen
        self.gen, self.seen = gen, {}
        test = self

        class CF(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _send(self, code, body):
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self):
                test.seen["path"] = self.path
                test.seen["body"] = self.rfile.read(int(self.headers["Content-Length"]))
                self._send(200, b'{"id":"r1"}')

            def do_GET(self):
                if self.path.endswith("/r1"):
                    self._send(200, b'{"id":"r1","status":"done","proposal":{"prompt":"pig, coat"}}')
                else:
                    self._send(404, b'{"error":"unknown request"}')

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), CF)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.old = gen.CF_URL
        gen.CF_URL = "http://127.0.0.1:%d" % self.srv.server_port
        self.c = forge.app.test_client()

    def tearDown(self):
        self.srv.shutdown()
        self.gen.CF_URL = self.old

    def test_sprite_is_flattened_and_sent_with_its_name(self):
        s = self.c.post("/api/sprites/upload?name=Pig", data=png((200, 0, 0, 0), (40, 100), "RGBA")).get_json()
        r = self.c.post("/api/sprites/%s/suggest" % s["id"], json={"hint": "keep the pot"})
        self.assertEqual(r.get_json(), {"id": "r1"})
        self.assertIn("hint=keep+the+pot", self.seen["path"])
        self.assertIn("name=Pig", self.seen["path"])
        sent = Image.open(io.BytesIO(self.seen["body"]))
        self.assertEqual(sent.mode, "RGB")                              # transparency flattened for the vision model
        self.assertEqual(sent.getpixel((5, 5)), (200, 200, 200))
        self.assertEqual(self.c.post("/api/sprites/nope/suggest", json={}).status_code, 404)

    def test_status_is_proxied_and_unknown_is_404(self):
        self.assertEqual(self.c.get("/api/suggest/r1").get_json()["proposal"]["prompt"], "pig, coat")
        self.assertEqual(self.c.get("/api/suggest/zzz").status_code, 404)

    def test_characterforge_down_is_a_clear_503(self):
        s = self.c.post("/api/sprites/upload?name=Pig", data=png((200, 0, 0, 255), (40, 100), "RGBA")).get_json()
        self.gen.CF_URL = "http://127.0.0.1:1"
        r = self.c.post("/api/sprites/%s/suggest" % s["id"], json={})
        self.assertEqual(r.status_code, 503)
        self.assertIn("CharacterForge", r.get_json()["error"])

    def test_negative_from_a_suggestion_is_kept_with_the_defaults(self):
        spec = self.gen.regenerate_spec({"prompt": "pig", "negative": "extra tail"})
        self.assertTrue(spec["negative"].startswith("extra tail, "))
        self.assertIn("nsfw", spec["negative"])


if __name__ == "__main__":
    unittest.main()
