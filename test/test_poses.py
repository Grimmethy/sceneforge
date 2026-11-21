"""Single-person pose skeletons: the four action poses for crowd sprites, checked in PIXEL space on the real sprite canvas.

Pose coordinates are fractions of the canvas, so a shape's real proportions depend on the canvas aspect. Sprites are generated on a
portrait 896x1152 canvas (gen.sprite_spec); poses copied from StoryForge's landscape 1344x768 design come out too narrow and tall
(shoulder span 9% of figure height instead of ~23%). These tests measure in pixels so that cannot happen again.

Run: .venv/bin/python -m unittest discover -s test
"""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

import app as forge  # noqa: E402
from core import gen, poses  # noqa: E402

NEW = ("club_swing", "kick", "fist_raised", "curled_ground")
UPRIGHT = ("club_swing", "kick", "fist_raised")


def pts(name):
    """{joint: (x_px, y_px)} for the single person of a pose, on the sprite canvas."""
    people = poses.people(name)
    assert len(people) == 1, "%s must be exactly one person" % name
    k = people[0]["pose_keypoints_2d"]
    return {n: (k[i * 3] * poses.SPRITE_W, k[i * 3 + 1] * poses.SPRITE_H) for i, n in enumerate(poses.ORDER)}


def golden(name):
    return hashlib.sha256(json.dumps(poses.people(name), sort_keys=True).encode()).hexdigest()[:16]


class NewPosesTest(unittest.TestCase):
    def test_each_new_pose_is_one_person_with_54_values_in_range_and_is_listed(self):
        for n in NEW:
            self.assertIn(n, poses.names())
            people = poses.people(n)
            self.assertEqual(len(people), 1, n)
            k = people[0]["pose_keypoints_2d"]
            self.assertEqual(len(k), 54, n)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in k), "%s has a value outside 0..1" % n)

    def test_sprite_canvas_constants_match_what_gen_uses(self):
        spec = gen.sprite_spec({"character": "Nobody", "pose": "none"})
        self.assertEqual((poses.SPRITE_W, poses.SPRITE_H), (spec["width"], spec["height"]))

    def test_upright_poses_have_realistic_proportions_in_pixels(self):
        # shoulder span / neck-to-hip-midpoint length: ~0.65 for a real front-facing person; the old landscape-authored poses read ~0.35
        for n in UPRIGHT:
            p = pts(n)
            span = abs(p["l_sho"][0] - p["r_sho"][0])
            hip = ((p["l_hip"][0] + p["r_hip"][0]) / 2, (p["l_hip"][1] + p["r_hip"][1]) / 2)
            torso = ((p["neck"][0] - hip[0]) ** 2 + (p["neck"][1] - hip[1]) ** 2) ** 0.5
            self.assertGreater(span / torso, 0.5, "%s is too narrow for its canvas (%.2f)" % (n, span / torso))
            self.assertLess(span / torso, 0.95, "%s is too wide for its canvas (%.2f)" % (n, span / torso))

    def test_upright_poses_fit_the_canvas_with_a_margin(self):
        for n in NEW:
            for j, (x, y) in pts(n).items():
                self.assertGreater(x, 0.02 * poses.SPRITE_W, "%s %s too far left" % (n, j))
                self.assertLess(x, 0.98 * poses.SPRITE_W, "%s %s too far right" % (n, j))
                self.assertGreater(y, 0.02 * poses.SPRITE_H, "%s %s too high" % (n, j))
                self.assertLess(y, 0.98 * poses.SPRITE_H, "%s %s too low" % (n, j))

    def test_club_swing_a_wrist_is_well_above_the_head_and_the_torso_leans(self):
        p = pts("club_swing")
        top = min(p["l_wri"][1], p["r_wri"][1])
        self.assertLess(top, p["nose"][1] - 0.08 * poses.SPRITE_H)                 # the club hand is clearly overhead
        hip_x = (p["l_hip"][0] + p["r_hip"][0]) / 2
        self.assertGreater(abs(p["neck"][0] - hip_x), 0.04 * poses.SPRITE_H)        # a lean, not a straight-up stance

    def test_kick_one_ankle_is_above_the_other_knee_and_well_forward(self):
        p = pts("kick")
        raised, stand = ("r", "l") if p["r_ank"][1] < p["l_ank"][1] else ("l", "r")
        self.assertLess(p[raised + "_ank"][1], p[stand + "_knee"][1])                # the kicking ankle is above the standing knee
        self.assertGreater(abs(p[raised + "_ank"][0] - p[stand + "_ank"][0]), 0.2 * poses.SPRITE_H)   # and reaches well out to the side
        self.assertGreater(p[stand + "_ank"][1], 0.8 * poses.SPRITE_H)               # the other foot is planted low

    def test_fist_raised_a_wrist_is_at_or_above_the_nose_and_the_other_arm_is_down(self):
        p = pts("fist_raised")
        up, down = ("l", "r") if p["l_wri"][1] < p["r_wri"][1] else ("r", "l")
        self.assertLessEqual(p[up + "_wri"][1], p["nose"][1])
        self.assertGreater(p[down + "_wri"][1], p[down + "_sho"][1] + 0.15 * poses.SPRITE_H)

    def test_curled_ground_is_wide_not_tall_with_both_hands_by_the_head(self):
        p = pts("curled_ground")
        xs = [v[0] for v in p.values()]
        ys = [v[1] for v in p.values()]
        self.assertGreater((max(xs) - min(xs)) / (max(ys) - min(ys)), 1.8)           # lying down: at least 1.8x wider than tall in pixels
        self.assertGreater(min(ys), 0.4 * poses.SPRITE_H)                            # on the ground: the whole figure sits in the lower part
        for w in ("r_wri", "l_wri"):                                                  # arms over the head
            d = ((p[w][0] - p["nose"][0]) ** 2 + (p[w][1] - p["nose"][1]) ** 2) ** 0.5
            self.assertLess(d, 0.12 * poses.SPRITE_H, w)
        self.assertLess(p["nose"][0], (p["r_hip"][0] + p["l_hip"][0]) / 2)           # head at the left, hips to the right


GRANARY = ("lounge_sit", "leap", "get_up")


def span_px(p):
    xs = [v[0] for v in p.values()]
    ys = [v[1] for v in p.values()]
    return max(xs) - min(xs), max(ys) - min(ys)


class GranaryPosesTest(unittest.TestCase):
    """lounge_sit, leap and get_up: the granary sequence's lounging pigs, the pigs that pounce, and the pig climbing back to his feet."""

    def test_each_is_one_person_with_54_values_in_range_inside_the_margin_and_listed(self):
        for n in GRANARY:
            self.assertIn(n, poses.names())
            k = poses.people(n)[0]["pose_keypoints_2d"]
            self.assertEqual((len(poses.people(n)), len(k)), (1, 54), n)
            self.assertTrue(all(0.0 <= v <= 1.0 for v in k), n)
            for j, (x, y) in pts(n).items():
                self.assertTrue(0.02 * poses.SPRITE_W < x < 0.98 * poses.SPRITE_W, "%s %s x=%d" % (n, j, x))
                self.assertTrue(0.02 * poses.SPRITE_H < y < 0.98 * poses.SPRITE_H, "%s %s y=%d" % (n, j, y))

    def test_shoulders_are_a_realistic_width_in_pixels(self):
        for n in GRANARY:
            p = pts(n)
            span = ((p["l_sho"][0] - p["r_sho"][0]) ** 2 + (p["l_sho"][1] - p["r_sho"][1]) ** 2) ** 0.5
            hip = ((p["l_hip"][0] + p["r_hip"][0]) / 2, (p["l_hip"][1] + p["r_hip"][1]) / 2)
            torso = ((p["neck"][0] - hip[0]) ** 2 + (p["neck"][1] - hip[1]) ** 2) ** 0.5
            self.assertTrue(0.5 < span / torso < 0.95, "%s shoulder/torso %.2f" % (n, span / torso))

    def test_lounge_sit_is_seated_leaning_back_with_a_hand_behind_the_head(self):
        p = pts("lounge_sit")
        hip_y = (p["l_hip"][1] + p["r_hip"][1]) / 2
        hip_x = (p["l_hip"][0] + p["r_hip"][0]) / 2
        self.assertGreater(hip_y, 0.55 * poses.SPRITE_H)                                  # seated: the hips are low
        self.assertLess(max(p["r_ank"][1], p["l_ank"][1]), 0.85 * poses.SPRITE_H)         # not standing: the feet are not at the floor line
        self.assertGreater(abs(p["neck"][0] - hip_x), 0.04 * poses.SPRITE_H)              # leaning back, not upright
        up = min(p["l_wri"][1], p["r_wri"][1])
        self.assertLess(up, p["nose"][1] + 0.04 * poses.SPRITE_H)                         # one hand up behind the head
        w, h = span_px(p)
        self.assertGreater(w / h, 0.9)                                                    # a lounger is wide for its height

    def test_leap_is_a_horizontal_pounce_arms_forward_legs_trailing_off_the_ground(self):
        p = pts("leap")
        w, h = span_px(p)
        self.assertGreater(w / h, 1.4)                                                    # a body stretched across the frame
        hip_x = (p["l_hip"][0] + p["r_hip"][0]) / 2
        for wri in ("l_wri", "r_wri"):
            self.assertLess(p[wri][0], p["nose"][0] - 0.05 * poses.SPRITE_H)             # both hands reach out ahead of the head
        for ank in ("l_ank", "r_ank"):
            self.assertGreater(p[ank][0], hip_x + 0.12 * poses.SPRITE_H)                 # the legs trail behind
            self.assertLess(p[ank][1], 0.7 * poses.SPRITE_H)                              # and no foot is on the ground
        self.assertGreater(p["nose"][1], p["neck"][1] - 0.03 * poses.SPRITE_H)            # head forward and down, not thrown back

    def test_get_up_one_hand_on_the_floor_one_knee_down_leaning_forward(self):
        p = pts("get_up")
        floor = 0.8 * poses.SPRITE_H
        self.assertGreater(max(p["l_wri"][1], p["r_wri"][1]), floor)                     # a hand pressed on the floor
        self.assertGreater(max(p["l_knee"][1], p["r_knee"][1]), floor)                   # one knee on the ground
        self.assertLess(min(p["l_knee"][1], p["r_knee"][1]), 0.78 * poses.SPRITE_H)      # the other knee up: a foot is planted
        hip_x = (p["l_hip"][0] + p["r_hip"][0]) / 2
        self.assertGreater(abs(p["neck"][0] - hip_x), 0.08 * poses.SPRITE_H)             # hunched forward over the legs
        self.assertTrue(0.3 * poses.SPRITE_H < p["nose"][1] < 0.55 * poses.SPRITE_H)    # head lower than a standing figure's


class ControlNetStrengthTest(unittest.TestCase):
    """sprite_spec must keep an explicit 0 for cn_strength / cn_end; only absent, None or \"\" mean the default."""

    def spec(self, **kw):
        return gen.sprite_spec(dict({"character": "Nobody", "pose": "stand"}, **kw))

    def test_explicit_zero_is_kept(self):
        s = self.spec(cn_strength=0, cn_end=0)
        self.assertEqual((s["cn_strength"], s["cn_end"]), (0.0, 0.0))

    def test_absent_gives_the_defaults(self):
        s = self.spec()
        self.assertEqual((s["cn_strength"], s["cn_end"]), (0.9, 0.8))

    def test_none_and_empty_string_give_the_defaults(self):
        for v in (None, ""):
            s = self.spec(cn_strength=v, cn_end=v)
            self.assertEqual((s["cn_strength"], s["cn_end"]), (0.9, 0.8), repr(v))

    def test_non_zero_values_pass_through(self):
        s = self.spec(cn_strength=0.5, cn_end=0.3)
        self.assertEqual((s["cn_strength"], s["cn_end"]), (0.5, 0.3))

    def test_pose_none_has_no_control_net_keys(self):
        s = self.spec(pose="none", cn_strength=0)
        self.assertNotIn("cn_strength", s)
        self.assertNotIn("cn_end", s)


class ExistingPosesUnchangedTest(unittest.TestCase):
    def test_stand_cower_arm_up_are_byte_for_byte_what_they_were(self):
        self.assertEqual(golden("stand"), "1db4bb527d4bbd79")
        self.assertEqual(golden("cower"), "0a2d34c958018d04")
        self.assertEqual(golden("arm_up"), "21423779d7f59bc6")


class OptionsFallbackTest(unittest.TestCase):
    def test_pose_list_served_while_promptforge_is_down_matches_the_pose_library(self):
        c = forge.app.test_client()
        with mock.patch.object(gen, "pf_options", side_effect=RuntimeError("PromptForge is down")):
            r = c.get("/api/options")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.get_json()["poses"], poses.names() + ["none"])
        for n in NEW + GRANARY:
            self.assertIn(n, r.get_json()["poses"])


if __name__ == "__main__":
    unittest.main()
