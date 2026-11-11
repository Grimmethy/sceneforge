"""Battle stage: battle.battle_stage() puts the near side lower-left, larger, showing its back, and the far side upper-right, smaller,
showing its front. Pure functions, no model, no GPU, no network.

Run: .venv/bin/python -m unittest discover -s test   (or as modules: python -m unittest test.test_battle)
"""
import copy
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from core import battle  # noqa: E402


def layer(lid, **extra):
    ly = {"id": lid, "sprite": "spr_" + lid, "x": 0.5, "y": 0.9, "h": 0.4, "flip": True, "shadow": True, "tint": 0.14, "opacity": 1.0, "rot": 0.0}
    ly.update(extra)
    return ly


def scene(*layers):
    return {"id": "s", "name": "s", "width": 1344, "height": 768, "background": None, "layers": list(layers)}


def by_id(sc):
    return {ly["id"]: ly for ly in sc["layers"]}


class BattleStageTest(unittest.TestCase):
    def setUp(self):
        self.sc = scene(layer("a"), layer("b"), layer("c"), layer("d"), layer("e"), layer("f"), layer("bystander", x=0.5, y=0.7))

    def test_near_is_lower_larger_and_left_of_far(self):
        out = by_id(battle.battle_stage(self.sc, ["a", "b"], ["c", "d"]))
        for n in ("a", "b"):
            for f in ("c", "d"):
                self.assertGreater(out[n]["y"], out[f]["y"])
                self.assertGreater(out[n]["h"], out[f]["h"])
                self.assertLess(out[n]["x"], out[f]["x"])

    def test_scale_follows_depth_scale(self):
        out = by_id(battle.battle_stage(self.sc, ["a"], ["c"], depth_scale=0.5))
        self.assertAlmostEqual(out["a"]["h"], 0.4 * 1.5)
        self.assertAlmostEqual(out["c"]["h"], 0.4 * 0.5)

    def test_three_per_side_fit_inside_the_scene_without_overlapping_columns(self):
        out = by_id(battle.battle_stage(self.sc, ["a", "b", "c"], ["d", "e", "f"]))
        for side in (("a", "b", "c"), ("d", "e", "f")):
            xs = [out[i]["x"] for i in side]
            self.assertEqual(xs, sorted(xs))
            self.assertEqual(len(set(xs)), 3)
            self.assertTrue(all(0.03 < x < 0.97 for x in xs))
        self.assertLess(max(out[i]["x"] for i in "abc"), min(out[i]["x"] for i in "def"))

    def test_views_and_flip(self):
        out = by_id(battle.battle_stage(self.sc, ["a"], ["c"]))
        self.assertEqual(out["a"]["view"], "back")
        self.assertEqual(out["c"]["view"], "front")
        self.assertFalse(out["a"]["flip"])
        self.assertFalse(out["c"]["flip"])
        self.assertNotIn("view_fallback", out["a"])      # no `views`: the sprite stays, nothing fell back

    def test_views_choose_the_matching_sprite(self):
        sc = scene(layer("a", views={"front": "a_front", "back": "a_back"}), layer("c", views={"front": "c_front", "back": "c_back"}))
        out = by_id(battle.battle_stage(sc, ["a"], ["c"]))
        self.assertEqual(out["a"]["sprite"], "a_back")
        self.assertEqual(out["c"]["sprite"], "c_front")
        self.assertNotIn("view_fallback", out["a"])
        self.assertNotIn("view_fallback", out["c"])

    def test_missing_view_falls_back_and_says_so(self):
        sc = scene(layer("a", views={"front": "a_front"}), layer("c", views={"back": "c_back"}))
        out = by_id(battle.battle_stage(sc, ["a"], ["c"]))
        self.assertEqual(out["a"]["sprite"], "a_front")       # wanted back, only front exists
        self.assertTrue(out["a"]["view_fallback"])
        self.assertEqual(out["c"]["sprite"], "c_back")
        self.assertTrue(out["c"]["view_fallback"])

    def test_a_stale_fallback_flag_is_cleared(self):
        sc = scene(layer("a", views={"front": "a_front", "back": "a_back"}, view_fallback=True), layer("c"))
        self.assertNotIn("view_fallback", by_id(battle.battle_stage(sc, ["a"], ["c"]))["a"])

    def test_unlisted_layers_are_untouched(self):
        out = by_id(battle.battle_stage(self.sc, ["a"], ["c"]))
        self.assertEqual(out["bystander"], by_id(self.sc)["bystander"])
        self.assertEqual(out["b"], by_id(self.sc)["b"])

    def test_far_layers_are_drawn_behind_near_ones(self):
        out = battle.battle_stage(self.sc, ["a"], ["c"])
        ids = [ly["id"] for ly in out["layers"]]
        self.assertLess(ids.index("c"), ids.index("a"))

    def test_value_errors(self):
        for near, far in ((["a", "b", "c", "d"], []), ([], ["a", "b", "c", "d"]), (["a"], ["a"]), (["a", "a"], []), (["nope"], []), ([], ["nope"])):
            with self.assertRaises(ValueError, msg=(near, far)):
                battle.battle_stage(self.sc, near, far)
        with self.assertRaises(ValueError):
            battle.battle_stage(self.sc, ["a"], ["c"], depth_scale=1.5)

    def test_input_is_not_mutated(self):
        sc = scene(layer("a", views={"front": "a_front", "back": "a_back"}), layer("c"))
        before = copy.deepcopy(sc)
        out = battle.battle_stage(sc, ["a"], ["c"])
        self.assertEqual(sc, before)
        self.assertIsNot(out, sc)
        self.assertIsNot(out["layers"][0], sc["layers"][0])


if __name__ == "__main__":
    unittest.main()
