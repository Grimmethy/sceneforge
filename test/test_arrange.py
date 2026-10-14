"""Surround arrangement: arrange.surround() fans the other layers of a scene around a focal layer, and
POST /api/scenes/<sid>/arrange applies it to a saved scene. No model, no GPU, no network.

Run: .venv/bin/python -m unittest discover -s test   (or as modules: python -m unittest test.test_arrange)
"""
import copy
import io
import math
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import arrange  # noqa: E402


def layer(lid, x=0.5, y=0.9, h=0.4, flip=False, **extra):
    ly = {"id": lid, "sprite": "spr", "x": x, "y": y, "h": h, "flip": flip, "shadow": True, "tint": 0.14, "opacity": 1.0, "rot": 0.0}
    ly.update(extra)
    return ly


def scene(layers, w=1000, h=500):
    return {"id": "s1", "name": "T", "width": w, "height": h, "background": None, "layers": layers}


def ring_scene():
    """1000x500, focal F at (0.5, 0.8), four others O1..O4 (radius 0.2, depth 0.4 -> rx 200 px, ry 80 px)."""
    return scene([layer("F", 0.5, 0.8, 0.5), layer("O1", 0.1, 0.9), layer("O2", 0.2, 0.9, flip=True), layer("O3", 0.8, 0.9), layer("O4", 0.9, 0.9)])


def by_id(sc):
    return {ly["id"]: ly for ly in sc["layers"]}


class SurroundTest(unittest.TestCase):
    def test_full_ring_angles_and_positions(self):
        out = arrange.surround(ring_scene(), "F", radius=0.2, depth=0.4)
        b = by_id(out)
        # angles 180, 270, 0, 90 degrees in list order: left, behind, right, toward the viewer
        for lid, x, y in (("O1", 0.3, 0.8), ("O2", 0.5, 0.64), ("O3", 0.7, 0.8), ("O4", 0.5, 0.96)):
            self.assertAlmostEqual(b[lid]["x"], x, places=9, msg=lid)
            self.assertAlmostEqual(b[lid]["y"], y, places=9, msg=lid)
        self.assertEqual(b["F"], ring_scene()["layers"][0])      # the focal is untouched

    def test_input_scene_is_not_mutated(self):
        sc = ring_scene()
        before = copy.deepcopy(sc)
        out = arrange.surround(sc, "F", facing="right")
        self.assertEqual(sc, before)
        self.assertIsNot(out, sc)

    def test_arc_places_layers_in_the_middle_of_their_slices(self):
        sc = scene([layer("F", 0.5, 0.8, 0.5), layer("A"), layer("B")])
        b = by_id(arrange.surround(sc, "F", radius=0.2, depth=0.4, arc_start=200, arc_end=340))
        for lid, deg in (("A", 235.0), ("B", 305.0)):
            a = math.radians(deg)
            self.assertAlmostEqual(b[lid]["x"], 0.5 + 200 * math.cos(a) / 1000, places=9)
            self.assertAlmostEqual(b[lid]["y"], 0.8 + 80 * math.sin(a) / 500, places=9)

    def test_nearer_the_viewer_is_bigger(self):
        b = by_id(arrange.surround(ring_scene(), "F", depth_scale=0.25))
        self.assertAlmostEqual(b["O4"]["h"], 0.4 * 1.25)    # 90 degrees, toward the viewer
        self.assertAlmostEqual(b["O2"]["h"], 0.4 * 0.75)    # 270 degrees, behind
        self.assertAlmostEqual(b["O1"]["h"], 0.4)           # 180 degrees, level with the focal
        self.assertGreater(b["O4"]["h"], b["O2"]["h"])
        b0 = by_id(arrange.surround(ring_scene(), "F", depth_scale=0))
        self.assertTrue(all(b0[k]["h"] == 0.4 for k in ("O1", "O2", "O3", "O4")))

    def test_facing_rules(self):
        # O1 is left of the focal, O3 right of it, O2 and O4 exactly in line (270 and 90 degrees); O2 starts flipped, the rest not
        right = by_id(arrange.surround(ring_scene(), "F", facing="right"))
        self.assertEqual([right[k]["flip"] for k in ("O1", "O2", "O3", "O4")], [False, True, True, False])
        left = by_id(arrange.surround(ring_scene(), "F", facing="left"))
        self.assertEqual([left[k]["flip"] for k in ("O1", "O2", "O3", "O4")], [True, True, False, False])
        none = by_id(arrange.surround(ring_scene(), "F", facing="none"))
        self.assertEqual([none[k]["flip"] for k in ("O1", "O2", "O3", "O4")], [False, True, False, False])

    def test_sorted_by_y_with_stable_ties_and_includes_the_focal(self):
        out = arrange.surround(ring_scene(), "F")
        # O2 is furthest up the screen; F, O1, O3 tie at y 0.8 and keep their old order; O4 is nearest
        self.assertEqual([ly["id"] for ly in out["layers"]], ["O2", "F", "O1", "O3", "O4"])

    def test_level_layers_tie_even_when_float_noise_says_otherwise(self):
        # 640x360, radius 0.3, depth 0.5: the 360 degree slot's sin() is -2.4e-16, which puts y at 0.7999999999999999 (below the focal's 0.8)
        sc = scene([layer("F", 0.5, 0.8, 0.4), layer("A"), layer("B"), layer("C"), layer("D")], w=640, h=360)
        out = arrange.surround(sc, "F", radius=0.3, depth=0.5)
        self.assertNotEqual(by_id(out)["C"]["y"], 0.8)          # the noise is really there
        self.assertEqual([ly["id"] for ly in out["layers"]], ["B", "F", "A", "C", "D"])

    def test_clamps_keep_everyone_on_the_scene(self):
        for fx, fy in ((0.01, 0.3), (0.99, 0.99), (0.5, 0.25)):
            out = arrange.surround(scene([layer("F", fx, fy), layer("A"), layer("B"), layer("C")]), "F", radius=0.6, depth=1.0)
            for ly in out["layers"]:
                if ly["id"] != "F":
                    self.assertTrue(0.03 <= ly["x"] <= 0.97 and 0.25 <= ly["y"] <= 0.98, (fx, fy, ly["id"], ly["x"], ly["y"]))

    def test_no_others_returns_an_equal_scene(self):
        sc = scene([layer("F")])
        out = arrange.surround(sc, "F")
        self.assertEqual(out, sc)
        self.assertIsNot(out, sc)

    def test_everything_else_about_a_layer_is_kept(self):
        sc = scene([layer("F"), layer("A", rot=33.0, tint=0.3, opacity=0.5, shadow=False)])
        a = by_id(arrange.surround(sc, "F"))["A"]
        self.assertEqual((a["id"], a["sprite"], a["rot"], a["tint"], a["opacity"], a["shadow"]), ("A", "spr", 33.0, 0.3, 0.5, False))

    def test_unknown_focal_is_an_error(self):
        with self.assertRaises(ValueError):
            arrange.surround(ring_scene(), "nope")


class RouteTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()
        buf = io.BytesIO()
        Image.new("RGBA", (40, 100), (255, 0, 0, 255)).save(buf, "PNG")
        self.sprite = self.c.post("/api/sprites/upload?name=P", data=buf.getvalue()).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Ring"}).get_json()
        sc.update(width=1000, height=500, layers=[
            {"id": "F", "sprite": self.sprite, "x": 0.5, "y": 0.8, "h": 0.5},
            {"id": "A", "sprite": self.sprite, "x": 0.1, "y": 0.9, "h": 0.4, "rot": 20},
            {"id": "B", "sprite": self.sprite, "x": 0.9, "y": 0.9, "h": 0.4}])
        self.sid = self.c.put("/api/scenes/" + sc["id"], json=sc).get_json()["id"]
        self.url = "/api/scenes/%s/arrange" % self.sid

    def post(self, **body):
        return self.c.post(self.url, json=dict({"mode": "surround", "focal": "F"}, **body))

    def test_valid_request_saves_and_returns_the_arranged_scene(self):
        r = self.post(radius=0.2, depth=0.4, facing="right")
        self.assertEqual(r.status_code, 200)
        got = r.get_json()
        b = by_id(got)
        self.assertAlmostEqual(b["A"]["x"], 0.3, places=6)      # 2 others: full ring at 180 and 0 degrees
        self.assertAlmostEqual(b["B"]["x"], 0.7, places=6)
        self.assertEqual((b["A"]["flip"], b["B"]["flip"]), (False, True))
        self.assertEqual(b["A"]["rot"], 20.0)                    # a tilt survives
        self.assertEqual(self.c.get("/api/scenes/" + self.sid).get_json(), got)

    def test_bad_requests_are_400_with_a_message(self):
        for body in ({"mode": "spiral"}, {"mode": None}, {"focal": None}, {"focal": "nope"}, {"radius": "wide"}, {"depth": True},
                     {"arc_start": [1]}, {"depth_scale": float("nan")}, {"facing": "up"}):
            r = self.c.post(self.url, json=dict({"mode": "surround", "focal": "F"}, **body))
            self.assertEqual(r.status_code, 400, body)
            self.assertTrue(r.get_json().get("error"), body)

    def test_missing_focal_is_400(self):
        r = self.c.post(self.url, json={"mode": "surround"})
        self.assertEqual(r.status_code, 400)

    def test_fewer_than_two_layers_is_400(self):
        sc = self.c.get("/api/scenes/" + self.sid).get_json()
        sc["layers"] = sc["layers"][:1]
        self.c.put("/api/scenes/" + self.sid, json=sc)
        r = self.post()
        self.assertEqual(r.status_code, 400)
        self.assertIn("2", r.get_json()["error"])

    def test_unknown_scene_is_404(self):
        self.assertEqual(self.c.post("/api/scenes/nope/arrange", json={"mode": "surround", "focal": "F"}).status_code, 404)

    def test_out_of_range_numbers_are_clamped_not_errors(self):
        for body in ({"radius": 5}, {"radius": 0}, {"depth": 0}, {"depth": 9}, {"depth_scale": 9}, {"depth_scale": -1}, {"arc_start": 9999, "arc_end": -9999}):
            self.assertEqual(self.post(**body).status_code, 200, body)
        r = self.post(radius=5, depth=1.0)       # radius clamps to 0.6: A would be at 0.5-0.6 -> clamped on the scene anyway
        self.assertTrue(all(0.03 <= ly["x"] <= 0.97 for ly in r.get_json()["layers"] if ly["id"] != "F"))


if __name__ == "__main__":
    unittest.main()
