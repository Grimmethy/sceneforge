"""Banner overlay: banner.render_banner() sets lettering on a ribbon, burst or scroll with PIL (never an image model), the `banner`
scene layer is cleaned by store.clean_scene and drawn on top of the sprites by cut.composite. No model, no GPU, no network.

Run: .venv/bin/python -m unittest discover -s test   (or as modules: python -m unittest test.test_banner)
"""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import banner, cut, store  # noqa: E402

STYLES = banner.default_styles()


def pixels(im):
    """The image's pixels as tuples (getdata is deprecated in newer Pillow)."""
    n = len(im.getbands())
    raw = im.tobytes()
    return [tuple(raw[i:i + n]) for i in range(0, len(raw), n)]


class RenderTest(unittest.TestCase):
    def test_default_styles_match_the_contract(self):
        w, c = STYLES["whimsical_ribbon"], STYLES["comic_burst"]
        self.assertEqual((w["shape"], w["fill"], w["outline"], w["wobble"]), ("ribbon", "#ffd23f", "#2b2d42", 0.35))
        self.assertEqual((c["shape"], c["fill"], c["outline"], c["wobble"]), ("burst", "#ff595e", "#1d1d1d", 0.2))
        for s in STYLES.values():
            self.assertEqual(banner.check_style(s)["id"], s["id"])

    def test_same_inputs_same_bytes(self):
        a = banner.render_banner("BONK!", STYLES["whimsical_ribbon"], seed=3, height_px=120)
        b = banner.render_banner("BONK!", STYLES["whimsical_ribbon"], seed=3, height_px=120)
        self.assertEqual(a.tobytes(), b.tobytes())
        self.assertEqual(a.mode, "RGBA")

    def test_different_seeds_differ_when_wobble_is_positive(self):
        a = banner.render_banner("BONK!", STYLES["whimsical_ribbon"], seed=1, height_px=120)
        b = banner.render_banner("BONK!", STYLES["whimsical_ribbon"], seed=2, height_px=120)
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_zero_wobble_ignores_the_seed(self):
        flat = dict(STYLES["whimsical_ribbon"], wobble=0.0)
        self.assertEqual(banner.render_banner("BONK!", flat, 1, 120).tobytes(), banner.render_banner("BONK!", flat, 2, 120).tobytes())

    def test_each_shape_renders_with_its_colours(self):
        for shape in banner.SHAPES:
            st = dict(STYLES["comic_burst"], shape=shape)
            im = banner.render_banner("POW", st, 0, 100)
            self.assertEqual(im.height, 100)
            px = set(pixels(im))
            self.assertIn((255, 89, 94, 255), px, shape)              # the fill
            self.assertTrue(any(p[3] == 0 for p in px), shape)         # transparent outside the shape

    def test_long_text_stays_inside_the_image(self):
        for shape in banner.SHAPES:
            st = dict(STYLES["whimsical_ribbon"], shape=shape)
            text = "TRUE STRIKE! " * 8
            w, h, box = banner.layout(text, st, 128)
            self.assertLessEqual(w, banner.MAX_W)
            self.assertGreaterEqual(box[0], 0)
            self.assertGreaterEqual(box[1], 0)
            self.assertLessEqual(box[2], w)
            self.assertLessEqual(box[3], h)
            self.assertGreaterEqual(w - (box[2] - box[0]), 2 * 0.5 * h, shape)      # side room for the shape's tails, rolls or spikes
            self.assertEqual(banner.render_banner(text, st, 0, 128).size, (w, h))

    def test_missing_font_falls_back(self):
        st = dict(STYLES["whimsical_ribbon"], font="NoSuchFont-Regular.ttf")
        self.assertEqual(banner.render_banner("OOF", st, 0, 80).height, 80)

    def test_bad_styles_are_refused(self):
        for bad in (None, {}, dict(STYLES["comic_burst"], shape="blob"), dict(STYLES["comic_burst"], fill="red"), dict(STYLES["comic_burst"], outline="#12")):
            with self.assertRaises(ValueError):
                banner.check_style(bad)


def sprite_layer():
    return {"id": "L1", "sprite": "s", "x": 0.5, "y": 1.0, "h": 1.0, "flip": False, "shadow": False, "tint": 0, "opacity": 1, "rot": 0}


class SceneLayerTest(unittest.TestCase):
    def banner_layer(self, **extra):
        ly = {"id": "B1", "type": "banner", "text": "BONK!", "style": STYLES["comic_burst"], "x": 0.5, "y": 0.5, "h": 0.5, "rotation": 0, "seed": 1}
        ly.update(extra)
        return ly

    def scene(self, *layers):
        return {"id": "sc", "name": "sc", "width": 400, "height": 200, "background": None, "layers": list(layers)}

    def test_clean_scene_keeps_a_banner_layer_and_a_sprite_layer(self):
        out = store.clean_scene(self.scene(sprite_layer(), self.banner_layer(text="x" * 90, h=9, rotation=400)))
        self.assertEqual(out["layers"][0]["sprite"], "s")
        b = out["layers"][1]
        self.assertEqual((b["type"], len(b["text"]), b["h"], b["rotation"], b["seed"]), ("banner", 60, 1.0, 180.0, 1))
        self.assertEqual(b["style"], banner.check_style(STYLES["comic_burst"]))

    def test_clean_scene_refuses_a_bad_banner(self):
        for bad in (self.banner_layer(text="  "), self.banner_layer(style={"shape": "blob"}), self.banner_layer(style=None)):
            with self.assertRaises(store.StoreError):
                store.clean_scene(self.scene(bad))

    def test_clean_scene_keeps_battle_view_keys(self):
        ly = dict(sprite_layer(), view="back", views={"front": "f", "back": "b", "junk": "x"}, view_fallback=True)
        got = store.clean_scene(self.scene(ly))["layers"][0]
        self.assertEqual((got["view"], got["views"], got["view_fallback"]), ("back", {"front": "f", "back": "b"}, True))
        self.assertNotIn("view", store.clean_scene(self.scene(sprite_layer()))["layers"][0])

    def test_composite_draws_the_banner_over_a_sprite_that_fills_the_scene(self):
        spr = Image.new("RGBA", (40, 40), (0, 0, 255, 255))
        sc = store.clean_scene(self.scene(sprite_layer(), self.banner_layer(h=0.6, text="WWW")))
        plain = cut.composite(store.clean_scene(self.scene(sprite_layer())), lambda i: None, lambda i: spr)
        out = cut.composite(sc, lambda i: None, lambda i: spr)
        red = [p for p in pixels(out) if p[0] > 200 and p[2] < 150]
        self.assertGreater(len(red), 200)                                              # the burst's red fill is over the blue sprite
        self.assertFalse([p for p in pixels(plain) if p[0] > 200 and p[2] < 150])
        # a sprite listed after the banner does not cover it
        swapped = store.clean_scene(self.scene(self.banner_layer(h=0.6, text="WWW"), sprite_layer()))
        self.assertEqual(cut.composite(swapped, lambda i: None, lambda i: spr).tobytes(), out.tobytes())

    def test_a_scene_with_only_a_banner_composites(self):
        out = cut.composite(store.clean_scene(self.scene(self.banner_layer())), lambda i: None, lambda i: None)
        self.assertEqual(out.size, (400, 200))


class RouteTest(unittest.TestCase):
    """A saved scene with a banner layer exports, keeps the banner on reload, and is not arranged (arrange moves sprites only)."""

    def setUp(self):
        self.c = forge.app.test_client()
        buf = io.BytesIO()
        Image.new("RGBA", (40, 100), (0, 0, 255, 255)).save(buf, "PNG")
        spr = self.c.post("/api/sprites/upload?name=P", data=buf.getvalue()).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Bonk"}).get_json()
        sc.update(width=600, height=300, layers=[
            {"id": "F", "sprite": spr, "x": 0.5, "y": 0.9, "h": 0.5}, {"id": "G", "sprite": spr, "x": 0.2, "y": 0.9, "h": 0.4},
            {"id": "B1", "type": "banner", "text": "BONK!", "style": STYLES["whimsical_ribbon"], "x": 0.5, "y": 0.2, "h": 0.25, "seed": 4}])
        self.sid = self.c.put("/api/scenes/" + sc["id"], json=sc).get_json()["id"]

    def test_banner_layer_survives_save_and_exports(self):
        got = self.c.get("/api/scenes/" + self.sid).get_json()
        self.assertEqual([ly.get("type") for ly in got["layers"]], [None, None, "banner"])
        r = self.c.get("/api/scenes/%s/export" % self.sid)
        self.assertEqual(r.status_code, 200)
        im = Image.open(io.BytesIO(r.data)).convert("RGB")
        self.assertTrue(any(p[0] > 200 and p[1] > 180 and p[2] < 120 for p in pixels(im)))      # the ribbon's yellow

    def test_arrange_refuses_a_scene_with_a_banner(self):
        r = self.c.post("/api/scenes/%s/arrange" % self.sid, json={"mode": "surround", "focal": "F"})
        self.assertEqual(r.status_code, 400)
        self.assertIn("banner", r.get_json()["error"])


if __name__ == "__main__":
    unittest.main()
