"""Export a cropped window of a scene (crop, size, name). No GPU, no network."""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image, ImageChops  # noqa: E402

import app as forge  # noqa: E402
from core import store  # noqa: E402


def png(color, size, mode="RGB"):
    b = io.BytesIO()
    Image.new(mode, size, color).save(b, "PNG")
    return b.getvalue()


def striped_png(size):
    im = Image.new("RGB", size)
    for x in range(size[0]):
        for y in range(size[1]):
            im.putpixel((x, y), ((x * 255) // size[0], (y * 255) // size[1], 120))
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


class CropTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = forge.app.test_client()
        bid = cls.c.post("/api/backgrounds/upload?name=Wide", data=striped_png((1200, 400))).get_json()["id"]
        spr = cls.c.post("/api/sprites/upload?name=S", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = cls.c.post("/api/scenes", json={"name": "Wide scene"}).get_json()
        sc.update(width=1200, height=400, background={"id": bid},
                  layers=[{"id": "a", "sprite": spr, "x": 0.2, "y": 0.9, "h": 0.5}, {"id": "b", "sprite": spr, "x": 0.8, "y": 0.9, "h": 0.5}])
        cls.c.put("/api/scenes/" + sc["id"], json=sc)
        cls.sid = sc["id"]
        cls.url = "/api/scenes/%s/export" % cls.sid
        cls.full = Image.open(io.BytesIO(cls.c.post(cls.url).data)).convert("RGB")

    def img(self, qs, method="post"):
        r = getattr(self.c, method)(self.url + qs)
        self.assertEqual(r.status_code, 200, qs)
        return Image.open(io.BytesIO(r.data)).convert("RGB")

    def same(self, a, b):
        self.assertEqual(a.size, b.size)
        self.assertIsNone(ImageChops.difference(a, b).getbbox())

    def test_crop_equals_the_same_box_of_the_full_export(self):
        self.assertEqual(self.full.size, (1200, 400))
        self.same(self.img("?crop=0.25,0,0.5,1"), self.full.crop((300, 0, 900, 400)))
        self.same(self.img("?crop=0,0.25,0.3,0.5"), self.full.crop((0, 100, 360, 300)))
        self.same(self.img("?crop=0,0,1,1"), self.full)
        self.same(self.img("?crop=0.5,0.5,0.5,0.5", "get"), self.full.crop((600, 200, 1200, 400)))

    def test_size_resizes_to_exactly_wxh_alone_and_with_crop(self):
        self.assertEqual(self.img("?size=300x100").size, (300, 100))
        self.assertEqual(self.img("?crop=0,0,0.4,1&size=768x1152").size, (768, 1152))
        self.same(self.img("?size=1200x400"), self.full)           # a no-op size does not resample

    def test_bad_crop_is_400_naming_crop(self):
        for bad in ("0,0,1", "0,0,1,1,1", "a,b,c,d", "0,0,nan,1", "0,0,inf,1", "-0.1,0,0.5,1", "0,0,0,1", "0,0,1,0",
                    "0.6,0,0.5,1", "0,0.6,1,0.5", ""):
            r = self.c.post(self.url + "?crop=" + bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("crop", r.get_json()["error"], bad)

    def test_bad_size_is_400_naming_size(self):
        for bad in ("10x10", "100", "5000x100", "axb", "0x0", "100x100x1", ""):
            r = self.c.post(self.url + "?size=" + bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("size", r.get_json()["error"], bad)

    def exported(self):
        d = os.path.join(store.DATA, "exports")
        return sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if f.startswith(self.sid))

    def test_save_with_name_writes_the_cropped_file_beside_the_plain_one(self):
        r = self.c.post(self.url + "?save=1&crop=0,0,0.4,1&size=768x1152&name=left-wide")
        self.assertEqual(r.get_json(), {"ok": True, "path": "exports/%s--left-wide.png" % self.sid, "name": self.sid + "--left-wide",
                                        "width": 768, "height": 1152})
        self.c.post(self.url + "?save=1&crop=0.6,0,0.4,1&name=right")
        self.assertEqual(self.c.post(self.url + "?save=1").get_json()["name"], self.sid)
        self.assertEqual(self.exported(), [self.sid + "--left-wide.png", self.sid + "--right.png", self.sid + ".png"])
        self.assertEqual(Image.open(os.path.join(store.DATA, "exports", self.sid + "--left-wide.png")).size, (768, 1152))
        self.assertEqual(Image.open(os.path.join(store.DATA, "exports", self.sid + "--right.png")).size, (480, 400))
        self.assertEqual(Image.open(os.path.join(store.DATA, "exports", self.sid + ".png")).size, (1200, 400))

    def test_bad_names_are_400_naming_name_and_write_nothing(self):
        before = self.exported()
        for bad in ("../x", "a b", "", "x" * 50, "-x", "a/b"):
            r = self.c.post(self.url + "?save=1&name=" + bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertIn("name", r.get_json()["error"], bad)
        self.assertEqual(self.exported(), before)
        self.assertEqual(self.c.post(self.url + "?name=a%20b").status_code, 200)      # without save the name is ignored

    def test_get_with_crop_never_writes(self):
        before = self.exported()
        self.img("?crop=0,0,0.5,1&save=1&name=nope", "get")
        self.assertEqual(self.exported(), before)

    def test_no_new_parameters_is_byte_identical_to_the_full_export(self):
        a = self.c.post(self.url).data
        b = self.c.get(self.url).data
        self.assertEqual(a, b)
        self.same(Image.open(io.BytesIO(a)).convert("RGB"), self.full)


if __name__ == "__main__":
    unittest.main()
