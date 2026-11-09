"""Monochrome copy of a sprite: cut.monochrome (pure) and POST /api/sprites/<id>/monochrome. No GPU, no network."""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import cut, store  # noqa: E402


def sprite_png():
    im = Image.new("RGBA", (4, 2), (0, 0, 0, 0))
    px = im.load()
    px[0, 0] = (255, 0, 0, 255)          # red
    px[1, 0] = (0, 0, 255, 255)          # blue
    px[2, 0] = (200, 180, 40, 128)       # a semi-transparent edge pixel
    px[3, 0] = (230, 230, 230, 255)      # light
    px[0, 1] = (20, 20, 20, 255)         # dark
    return cut.to_png(im)


class PureTest(unittest.TestCase):
    def setUp(self):
        self.src = cut.load(sprite_png()).convert("RGBA")

    def test_opaque_pixels_are_grey_and_alpha_is_untouched(self):
        out = cut.monochrome(self.src)
        a, b = self.src.load(), out.load()
        for y in range(2):
            for x in range(4):
                self.assertEqual(b[x, y][3], a[x, y][3], (x, y))
                self.assertTrue(b[x, y][0] == b[x, y][1] == b[x, y][2], (x, y, b[x, y]))
        self.assertEqual(b[2, 0][3], 128)                   # the semi-transparent edge keeps its alpha
        self.assertEqual(b[1, 1][3], 0)                     # a fully transparent pixel stays transparent

    def test_luminance_not_a_channel_average(self):
        im = Image.new("RGBA", (2, 1))
        im.putpixel((0, 0), (255, 0, 0, 255)); im.putpixel((1, 0), (0, 0, 255, 255))
        out = cut.monochrome(im, contrast=1.0).load()
        self.assertEqual(out[0, 0][0], 76)                  # PIL's L for pure red (0.299 * 255)
        self.assertEqual(out[1, 0][0], 29)                  # and for pure blue (0.114 * 255)
        self.assertNotEqual(out[0, 0][0], out[1, 0][0])

    def test_contrast_one_keeps_luminance_and_two_spreads_it(self):
        base = self.src.convert("L").load()
        same = cut.monochrome(self.src, contrast=1.0).load()
        self.assertEqual([same[x, 0][0] for x in (3,)] + [same[0, 1][0]], [base[3, 0], base[0, 1]])
        hi = cut.monochrome(self.src, contrast=2.0).load()
        self.assertGreater(hi[3, 0][0], base[3, 0])        # light gets lighter
        self.assertLess(hi[0, 1][0], base[0, 1])           # dark gets darker
        self.assertEqual(cut.monochrome(self.src, contrast=3.0).load()[3, 0][0], 255)     # clamped


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()
        self.sid = self.c.post("/api/sprites/upload?name=Lucky", data=sprite_png()).get_json()["id"]

    def test_creates_a_new_linked_sprite_and_leaves_the_original(self):
        self.c.patch("/api/sprites/" + self.sid, json={"scale": 0.5, "origin": {"forge": "characterforge", "slug": "Lucky"}})
        before = open(store.asset_path("sprites", self.sid), "rb").read()
        r = self.c.post("/api/sprites/%s/monochrome" % self.sid, json={})
        self.assertEqual(r.status_code, 200)
        m = r.get_json()
        self.assertNotEqual(m["id"], self.sid)
        self.assertEqual((m["parent"], m["source"], m["contrast"], m["scale"]), (self.sid, "monochrome", 1.2, 0.5))
        self.assertEqual(m["origin"], {"forge": "characterforge", "slug": "Lucky"})
        self.assertTrue(m["name"].endswith("B&W"))
        img = Image.open(store.asset_path("sprites", m["id"])).convert("RGBA")
        self.assertTrue(all(p[0] == p[1] == p[2] for p in img.getdata() if p[3]))
        self.assertEqual(open(store.asset_path("sprites", self.sid), "rb").read(), before)
        self.assertIn(m["id"], [s["id"] for s in self.c.get("/api/sprites").get_json()])

    def test_custom_name_and_contrast_and_two_calls_make_two_sprites(self):
        a = self.c.post("/api/sprites/%s/monochrome" % self.sid, json={"name": "Lucky ink", "contrast": 2}).get_json()
        b = self.c.post("/api/sprites/%s/monochrome" % self.sid).get_json()
        self.assertEqual((a["name"], a["contrast"]), ("Lucky ink", 2.0))
        self.assertNotEqual(a["id"], b["id"])
        self.assertNotIn("scale", b)                       # nothing to copy: not invented

    def test_bad_contrast_is_400_and_unknown_sprite_404(self):
        for bad in ("x", 0.4, 3.5, True, [1], None, float("inf")):
            r = self.c.post("/api/sprites/%s/monochrome" % self.sid, json={"contrast": bad})
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("contrast", r.get_json()["error"])
        self.assertEqual(self.c.post("/api/sprites/nope/monochrome", json={}).status_code, 404)
        self.assertEqual(sum(1 for s in self.c.get("/api/sprites").get_json() if s.get("parent") == self.sid), 0)


if __name__ == "__main__":
    unittest.main()
