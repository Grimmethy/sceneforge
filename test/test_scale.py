"""Per-sprite scale: PATCH /api/sprites/<id> {scale}, used by the export composite and by surround. No GPU, no network."""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import arrange, cut  # noqa: E402

RED = (255, 0, 0, 255)


def png(size=(40, 100), margin=None):
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    box = (0, 0) + size if margin is None else margin
    im.paste(RED, box)
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def red_height(img):
    """Pixel height of the red figure in a rendered RGB frame."""
    px = img.convert("RGB").load()
    ys = [y for y in range(img.height) for x in range(0, img.width, 2) if px[x, y][0] > 180 and px[x, y][1] < 90 and px[x, y][2] < 90]      # the default tint dulls the red a little
    return max(ys) - min(ys) + 1 if ys else 0


class ScaleRouteTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def sprite(self, **kw):
        return self.c.post("/api/sprites/upload?name=S", data=png(**kw)).get_json()["id"]

    def meta(self, sid):
        return [m for m in self.c.get("/api/sprites").get_json() if m["id"] == sid][0]

    def test_patch_sets_and_clears_scale_without_touching_the_name(self):
        sid = self.sprite()
        r = self.c.patch("/api/sprites/" + sid, json={"scale": 1.5})
        self.assertEqual(r.status_code, 200)
        self.assertEqual((self.meta(sid)["scale"], self.meta(sid)["name"]), (1.5, "S"))
        self.assertEqual(self.c.patch("/api/sprites/" + sid, json={"scale": None}).status_code, 200)
        self.assertNotIn("scale", self.meta(sid))
        self.assertEqual(self.c.patch("/api/sprites/" + sid, json={"scale": 2, "origin": {"forge": "characterforge", "slug": "X"}}).status_code, 200)
        self.assertEqual(self.c.patch("/api/sprites/" + sid, json={"scale": None}).status_code, 200)
        self.assertIn("origin", self.meta(sid))          # clearing scale leaves origin alone

    def test_bad_scale_is_400_and_stores_nothing(self):
        sid = self.sprite()
        for bad in (0.1, 6, "big", True, [1], {"a": 1}, float("inf")):
            r = self.c.patch("/api/sprites/" + sid, json={"scale": bad})
            self.assertEqual(r.status_code, 400, bad)
        self.assertNotIn("scale", self.meta(sid))
        self.assertEqual(self.c.patch("/api/sprites/" + sid, json={"scale": 0.2}).status_code, 200)
        self.assertEqual(self.c.patch("/api/sprites/" + sid, json={"scale": 5}).status_code, 200)

    def test_scale_is_for_sprites_only(self):
        bid = self.c.post("/api/backgrounds/upload?name=B", data=png()).get_json()["id"]
        r = self.c.patch("/api/backgrounds/" + bid, json={"scale": 2})
        self.assertEqual(r.status_code, 400)
        self.assertIn("sprites only", r.get_json()["error"])

    def test_export_uses_the_sprites_scale(self):
        blue = io.BytesIO(); Image.new("RGB", (400, 300), (0, 0, 200)).save(blue, "PNG")
        bid = self.c.post("/api/backgrounds/upload?name=B", data=blue.getvalue()).get_json()["id"]
        sid = self.sprite()
        sc = self.c.post("/api/scenes", json={"name": "Scaled"}).get_json()
        sc.update(width=400, height=300, background={"id": bid}, layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.95, "h": 0.4}])
        self.c.put("/api/scenes/" + sc["id"], json=sc)
        shot = lambda: Image.open(io.BytesIO(self.c.post("/api/scenes/%s/export" % sc["id"]).data))
        self.assertAlmostEqual(red_height(shot()), 120, delta=2)
        self.c.patch("/api/sprites/" + sid, json={"scale": 0.5})
        self.assertAlmostEqual(red_height(shot()), 60, delta=2)

    def test_arrange_aspect_is_the_cropped_content_and_spread_uses_scale(self):
        margin = self.sprite(size=(200, 100), margin=(80, 0, 120, 100))          # a 40x100 figure inside wide transparent margins
        sc = self.c.post("/api/scenes", json={"name": "Aspect"}).get_json()
        sc.update(width=1000, height=500, layers=[{"id": "F", "sprite": margin, "x": 0.5, "y": 0.5, "h": 0.4},
                                                  {"id": "A", "sprite": margin, "x": 0.5, "y": 0.5, "h": 0.4}])
        self.c.put("/api/scenes/" + sc["id"], json=sc)
        def gap(scale):
            self.c.patch("/api/sprites/" + margin, json={"scale": scale})
            r = self.c.post("/api/scenes/%s/arrange" % sc["id"], json={"mode": "surround", "focal": "F", "radius": 0.03, "min_gap": 0})
            lay = {ly["id"]: ly for ly in r.get_json()["layers"]}
            return abs(lay["A"]["x"] - lay["F"]["x"])
        # content aspect 0.4: width 0.4*500*0.4 = 80 px = 0.08 of the width (the full image would give 0.2)
        self.assertAlmostEqual(gap(1.0), 0.08, places=3)
        self.assertAlmostEqual(gap(2.0), 0.16, places=3)


class ScaleUnitTest(unittest.TestCase):
    def test_composite_scales_dict_is_optional_and_per_sprite(self):
        spr = lambda i: Image.open(io.BytesIO(png()))
        scene = {"width": 200, "height": 200, "background": None, "layers": [
            {"id": "a", "sprite": "big", "x": 0.25, "y": 0.9, "h": 0.5, "flip": False, "tint": 0, "opacity": 1, "shadow": False},
            {"id": "b", "sprite": "small", "x": 0.75, "y": 0.9, "h": 0.5, "flip": False, "tint": 0, "opacity": 1, "shadow": False}]}
        plain = cut.composite(scene, lambda i: None, spr)
        self.assertEqual(red_height(plain), 100)
        scaled = cut.composite(scene, lambda i: None, spr, scales={"small": 0.5})
        left = scaled.crop((0, 0, 100, 200)); right = scaled.crop((100, 0, 200, 200))
        self.assertEqual((red_height(left), red_height(right)), (100, 50))

    def test_spread_scales_widen_the_box_and_the_row_test(self):
        def lay(i, x, y, h, spr):
            return {"id": i, "sprite": spr, "x": x, "y": y, "h": h}
        layers = [lay("F", 0.5, 0.9, 0.4, "f"), lay("A", 0.52, 0.9, 0.4, "a")]
        arrange._spread(layers, layers[0], {"f": 0.5, "a": 0.5}, 1000, 500, 0.0, {"a": 2.0})
        self.assertAlmostEqual(layers[1]["x"] - 0.5, 0.05 + 0.1, places=6)       # half widths 0.05 and 0.1 (drawn height 0.4*2); unscaled it would be 0.1
        # a big-scaled figure whose feet are 0.1 apart still counts as the same row (0.35 of its drawn height 0.8 = 0.28)
        layers = [lay("F", 0.5, 0.5, 0.2, "f"), lay("A", 0.52, 0.6, 0.2, "a")]
        arrange._spread(layers, layers[0], {"f": 0.5, "a": 0.5}, 1000, 500, 0.0, {"f": 4.0, "a": 4.0})
        self.assertGreater(layers[1]["x"], 0.52)


if __name__ == "__main__":
    unittest.main()
