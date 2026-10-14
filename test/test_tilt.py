"""Layer tilt (`rot`, degrees, clockwise positive, about the feet): the saved scene and the server export. No model, no GPU."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ["SCENEFORGE_DATA"] = tempfile.mkdtemp(prefix="sf-test-")

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import cut, store  # noqa: E402

BG = (214, 208, 196)   # the plain frame composite() uses when a scene has no backdrop
RED, BLUE = (255, 0, 0), (0, 0, 255)
W = H = 400
FEET = (200, 200)      # x=0.5, y=0.5 of a 400x400 scene


def layer(**kw):
    ly = {"id": "a", "sprite": "bar", "x": 0.5, "y": 0.5, "h": 0.25, "flip": False, "shadow": False, "tint": 0.0, "opacity": 1.0}
    ly.update(kw)
    return ly


def render(sprite, **kw):
    """Composite one layer of `sprite` (a 100px-tall RGBA image at h=0.25) on the plain 400x400 frame."""
    scene = {"width": W, "height": H, "background": None, "layers": [layer(**kw)]}
    return cut.composite(scene, lambda _id: None, lambda _id: sprite)


def bar():
    return Image.new("RGBA", (20, 100), RED + (255,))


def near(px, want, tol=6):
    return all(abs(a - b) <= tol for a, b in zip(px, want))


class CleanSceneTest(unittest.TestCase):
    def clean(self, **ly):
        return store.clean_scene({"id": "s1", "layers": [dict({"sprite": "bar"}, **ly)]})["layers"][0]

    def test_default_is_zero_and_always_present(self):
        self.assertEqual(self.clean()["rot"], 0.0)

    def test_in_range_kept_and_limits_clamped(self):
        self.assertEqual(self.clean(rot=-33.5)["rot"], -33.5)
        self.assertEqual(self.clean(rot=180)["rot"], 180.0)
        self.assertEqual(self.clean(rot=-180)["rot"], -180.0)
        self.assertEqual(self.clean(rot=500)["rot"], 180.0)
        self.assertEqual(self.clean(rot=-500)["rot"], -180.0)

    def test_non_numeric_and_non_finite_are_rejected(self):
        for bad in ("lean", None, [1], float("nan"), float("inf"), float("-inf")):
            with self.assertRaises(store.StoreError, msg=repr(bad)):
                self.clean(rot=bad)

    def test_route_answers_400_and_round_trips_rot(self):
        c = forge.app.test_client()
        sc = c.post("/api/scenes", json={"name": "T"}).get_json()
        sc["layers"] = [{"sprite": "bar", "rot": 12}]
        saved = c.put("/api/scenes/" + sc["id"], json=sc).get_json()
        self.assertEqual(saved["layers"][0]["rot"], 12.0)
        self.assertEqual(c.get("/api/scenes/" + sc["id"]).get_json()["layers"][0]["rot"], 12.0)
        sc["layers"] = [{"sprite": "bar", "rot": "lean"}]
        self.assertEqual(c.put("/api/scenes/" + sc["id"], json=sc).status_code, 400)


class CompositeTiltTest(unittest.TestCase):
    def test_zero_and_missing_rot_are_pixel_identical(self):
        a, b = render(bar()), render(bar(), rot=0.0)
        self.assertEqual(a.tobytes(), b.tobytes())
        scene = {"width": W, "height": H, "background": None, "layers": [layer()]}
        self.assertNotIn("rot", scene["layers"][0])   # an old scene: the key is absent
        self.assertEqual(cut.composite(scene, lambda _i: None, lambda _i: bar()).tobytes(), a.tobytes())

    def test_90_extends_right_and_minus_90_left(self):
        r = render(bar(), rot=90)
        self.assertTrue(near(r.getpixel((250, 200)), RED))
        self.assertTrue(near(r.getpixel((200, 150)), BG))      # the old upright spot is empty
        self.assertTrue(near(r.getpixel((150, 200)), BG))
        l = render(bar(), rot=-90)
        self.assertTrue(near(l.getpixel((150, 200)), RED))
        self.assertTrue(near(l.getpixel((250, 200)), BG))

    def test_180_extends_down_and_45_lies_on_the_diagonal(self):
        d = render(bar(), rot=180)
        self.assertTrue(near(d.getpixel((200, 250)), RED))
        self.assertTrue(near(d.getpixel((200, 150)), BG))
        t = render(bar(), rot=45)
        self.assertTrue(near(t.getpixel((250, 150)), RED))     # 70 px along a bar leaning right
        self.assertTrue(near(t.getpixel((200, 150)), BG))
        self.assertTrue(near(t.getpixel((150, 150)), BG))

    def test_the_feet_stay_covered_at_every_angle(self):
        import math
        for deg in (-135, -60, -30, 15, 45, 90, 170, 180, -180):
            t = math.radians(deg)
            px = render(bar(), rot=deg).getpixel((round(FEET[0] + 5 * math.sin(t)), round(FEET[1] - 5 * math.cos(t))))
            self.assertTrue(near(px, RED), "rot %s: %r" % (deg, px))

    def test_flip_is_applied_before_the_tilt(self):
        two = Image.new("RGBA", (40, 100), BLUE + (255,))
        two.paste(Image.new("RGBA", (20, 100), RED + (255,)), (20, 0))     # left half blue, right half red
        plain = render(two, rot=90)       # clockwise: the left (blue) edge goes to the upper side
        self.assertTrue(near(plain.getpixel((250, 190)), BLUE))
        self.assertTrue(near(plain.getpixel((250, 210)), RED))
        flipped = render(two, rot=90, flip=True)
        self.assertTrue(near(flipped.getpixel((250, 190)), RED))
        self.assertTrue(near(flipped.getpixel((250, 210)), BLUE))

    def test_the_shadow_does_not_follow_the_tilt(self):
        calls = {}
        for deg in (0, 45, 90):
            with mock.patch.object(cut, "_shadow", wraps=cut._shadow) as sh:
                render(bar(), rot=deg, shadow=True)
            calls[deg] = sh.call_args.args
        self.assertEqual(calls[0], calls[45])
        self.assertEqual(calls[0], calls[90])
        self.assertEqual(calls[0][1:3], (200, 198))   # centred on the feet, as before

    def test_nothing_is_clipped_at_180(self):
        r = render(bar(), rot=180)
        reds = [(x, y) for y in range(190, 310) for x in range(185, 215) if near(r.getpixel((x, y)), RED)]
        self.assertGreaterEqual(len(reds), 20 * 100 * 0.95)


if __name__ == "__main__":
    unittest.main()
