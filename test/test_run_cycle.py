"""The eight-frame run cycle (poses run_0..run_7) and the custom character look (`text`) for sprite generation. No GPU, no network."""
import hashlib
import json
import math
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

import app as forge  # noqa: E402
from core import gen, poses  # noqa: E402

RUN = ["run_%d" % i for i in range(8)]
LIMBS = ("sho", "elb", "wri", "hip", "knee", "ank")


def pts(name):
    k = poses.people(name)[0]["pose_keypoints_2d"]
    return {n: (k[i * 3] * poses.SPRITE_W, k[i * 3 + 1] * poses.SPRITE_H) for i, n in enumerate(poses.ORDER)}


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class RunPosesTest(unittest.TestCase):
    def test_eight_poses_one_person_each_in_range_and_listed(self):
        for n in RUN:
            self.assertIn(n, poses.names())
            people = poses.people(n)
            self.assertEqual(len(people), 1, n)
            k = people[0]["pose_keypoints_2d"]
            self.assertEqual(len(k), 54, n)
            for i, v in enumerate(k):
                if i % 3 != 2:
                    self.assertTrue(0.03 < v < 0.97, "%s value %d out of range with a margin: %s" % (n, i, v))

    def test_frame_i_plus_4_is_frame_i_with_the_legs_and_arms_swapped(self):
        for i in range(8):
            a, b = pts("run_%d" % i), pts("run_%d" % ((i + 4) % 8))
            for s, o in (("r", "l"), ("l", "r")):
                for limb in ("hip", "knee", "ank"):                  # legs: exactly mirrored in time
                    for axis in (0, 1):
                        self.assertAlmostEqual(a[s + "_" + limb][axis], b[o + "_" + limb][axis], delta=1e-6, msg="%d %s %d" % (i, limb, axis))
                for limb in ("elb", "wri"):                          # arms: the same, measured from their own shoulder (near and far shoulders differ)
                    for axis in (0, 1):
                        self.assertAlmostEqual(a[s + "_" + limb][axis] - a[s + "_sho"][axis], b[o + "_" + limb][axis] - b[o + "_sho"][axis],
                                               delta=1e-6, msg="%d %s %d" % (i, limb, axis))

    def test_the_cycle_closes_smoothly_no_joint_jumps_between_neighbouring_frames(self):
        for i in range(8):
            a, b = pts("run_%d" % i), pts("run_%d" % ((i + 1) % 8))
            for j in poses.ORDER:
                self.assertLess(dist(a[j], b[j]) / poses.SPRITE_W, 0.45, "%d -> %d joint %s jumps" % (i, (i + 1) % 8, j))

    def test_segment_lengths_are_constant_the_body_does_not_stretch(self):
        want = {}
        for n in RUN:
            p = pts(n)
            for s in "rl":
                for name, (a, b) in {"thigh": ("hip", "knee"), "shin": ("knee", "ank"), "upper": ("sho", "elb"), "fore": ("elb", "wri")}.items():
                    d = dist(p[s + "_" + a], p[s + "_" + b])
                    want.setdefault(name, d)
                    self.assertAlmostEqual(d / want[name], 1.0, delta=0.005, msg="%s %s %s" % (n, s, name))
        self.assertAlmostEqual(want["thigh"] / poses.SPRITE_H, 0.19, delta=0.002)       # authored in height units
        self.assertAlmostEqual(want["shin"] / poses.SPRITE_H, 0.20, delta=0.002)

    def test_elbows_are_bent_about_ninety_degrees_and_knees_bend(self):
        for n in RUN:
            p = pts(n)
            for s in "rl":
                u = (p[s + "_elb"][0] - p[s + "_sho"][0], p[s + "_elb"][1] - p[s + "_sho"][1])
                f = (p[s + "_wri"][0] - p[s + "_elb"][0], p[s + "_wri"][1] - p[s + "_elb"][1])
                ang = math.degrees(math.acos((u[0] * f[0] + u[1] * f[1]) / (math.hypot(*u) * math.hypot(*f))))
                self.assertAlmostEqual(ang, 85.0, delta=1.0, msg="%s %s elbow angle" % (n, s))
        bent = []
        for n in RUN:
            p = pts(n)
            t = (p["r_knee"][0] - p["r_hip"][0], p["r_knee"][1] - p["r_hip"][1])
            sh = (p["r_ank"][0] - p["r_knee"][0], p["r_ank"][1] - p["r_knee"][1])
            bent.append(math.degrees(math.acos((t[0] * sh[0] + t[1] * sh[1]) / (math.hypot(*t) * math.hypot(*sh)))))
        self.assertGreater(max(bent), 80.0)       # the swinging knee folds
        self.assertGreater(min(bent), 10.0)       # the planted knee is never locked straight

    def test_opposite_arm_and_leg_swing_together(self):
        for n in RUN:
            p = pts(n)
            leg_fwd_r = p["r_ank"][0] > p["l_ank"][0]
            arm_fwd_r = p["r_wri"][0] > p["l_wri"][0]
            if abs(p["r_ank"][0] - p["l_ank"][0]) > 80 and abs(p["r_wri"][0] - p["l_wri"][0]) > 40:
                self.assertNotEqual(leg_fwd_r, arm_fwd_r, n)

    def test_the_stride_actually_changes_and_legs_cross(self):
        spread = [abs(pts(n)["r_ank"][0] - pts(n)["l_ank"][0]) for n in RUN]
        self.assertGreater(max(spread) - min(spread), 0.2 * poses.SPRITE_W)
        signs = {pts(n)["r_ank"][0] > pts(n)["l_ank"][0] for n in RUN}
        self.assertEqual(signs, {True, False})

    def test_registration_the_lowest_ankle_of_the_whole_cycle_is_the_ground_line(self):
        low = [max(pts(n)["r_ank"][1], pts(n)["l_ank"][1]) / poses.SPRITE_H for n in RUN]
        self.assertAlmostEqual(max(low), 0.89, delta=1e-6)
        self.assertAlmostEqual(low[0], 0.89, delta=1e-6)       # the two contact frames
        self.assertAlmostEqual(low[4], 0.89, delta=1e-6)
        for n, y in zip(RUN, low):                              # a bouncy sprint: airborne in between, never more than 0.14 of the canvas up
            self.assertGreater(y, 0.89 - 0.14, n)

    def test_facing_right_and_leaning_forward_in_every_frame(self):
        for n in RUN:
            p = pts(n)
            self.assertGreater(p["nose"][0], (p["r_hip"][0] + p["l_hip"][0]) / 2 + 60, n)
            self.assertGreater(p["neck"][0], p["r_hip"][0], n)
            self.assertLess(p["nose"][1], p["neck"][1], n)

    def test_the_body_bobs_highest_in_flight(self):
        hip = [pts(n)["r_hip"][1] for n in RUN]
        self.assertLess(hip[2], hip[0])
        self.assertLess(hip[6], hip[4])
        self.assertLess(hip[2], hip[1])

    def test_older_poses_are_untouched(self):
        for n in ("stand", "cower", "arm_up", "club_swing", "kick", "fist_raised", "curled_ground", "lounge_sit", "leap", "get_up"):
            self.assertIn(n, poses.POSES)
        before = hashlib.sha256(json.dumps(poses.people("club_swing"), sort_keys=True).encode()).hexdigest()
        self.assertEqual(before, hashlib.sha256(json.dumps(poses.POSES["club_swing"] and
                         [{"pose_keypoints_2d": poses._person(**poses._club_swing())}], sort_keys=True).encode()).hexdigest())


class TextCharacterTest(unittest.TestCase):
    BASE = {"character": "Lucky_the_Pocket_Gnome", "pose": "run_0", "seed": 42}

    def test_text_makes_a_custom_character_and_asks_charcterforge_for_nothing(self):
        with mock.patch.object(gen, "_req", side_effect=AssertionError("CharacterForge must not be called")) as req:
            spec = gen.sprite_spec(dict(self.BASE, text="  1boy, solo, gnome, purple nightgown  ", expression="angry"))
        req.assert_not_called()
        c = spec["characters"][0]
        self.assertEqual((c["source"], c["name"], c["text"], c["expression"], c["weight"]), ("custom", "Lucky_the_Pocket_Gnome", "1boy, solo, gnome, purple nightgown", "angry", 1))
        self.assertEqual((c["outfit"], c["colors"]), ({}, {}))
        self.assertEqual(spec["seed"], 42)
        self.assertEqual(len(spec["skeleton"]["people"]), 1)

    def test_no_text_keeps_the_preset_path_exactly_as_before(self):
        with mock.patch.object(gen, "_outfit", return_value={"gender": "male"}):
            spec = gen.sprite_spec(dict(self.BASE))
            self.assertEqual(spec["characters"][0]["source"], "preset")
            self.assertEqual(gen.sprite_spec(dict(self.BASE, text="   ")), spec)       # blank text is absent
            self.assertEqual(gen.sprite_spec(dict(self.BASE, text="")), spec)

    def test_bad_text_is_a_value_error_naming_the_problem(self):
        with self.assertRaises(ValueError) as e:
            gen.sprite_spec(dict(self.BASE, text="x" * 1501))
        self.assertIn("text", str(e.exception))
        gen.sprite_spec(dict(self.BASE, text="x" * 1500))
        with self.assertRaises(ValueError) as e:
            gen.sprite_spec(dict(self.BASE, text="a look", no_props=True))
        self.assertIn("no_props", str(e.exception))

    def test_text_rejected_with_non_run_pose(self):
        base = {"character": "Lucky_the_Pocket_Gnome", "text": "1boy, gnome", "seed": 42}
        for bad_pose in ("stand", "none", "kick", "cower"):
            with self.assertRaises(ValueError) as ctx:
                gen.sprite_spec(dict(base, pose=bad_pose))
            self.assertIn("run pose", str(ctx.exception).lower())
        with self.assertRaises(ValueError):
            gen.sprite_spec(dict(base))   # omitted pose defaults to "stand"
        with self.assertRaises(ValueError):
            gen.sprite_spec(dict(base, pose=""))   # blank pose falls back to "stand"

    def test_text_accepted_with_every_run_pose(self):
        with mock.patch.object(gen, "_req", side_effect=AssertionError("CharacterForge must not be called")):
            for n in RUN:
                spec = gen.sprite_spec({"character": "Lucky_the_Pocket_Gnome", "pose": n, "seed": 42, "text": "1boy, gnome"})
                self.assertEqual(spec["characters"][0]["source"], "custom", n)
                self.assertEqual(spec["characters"][0]["text"], "1boy, gnome")

    def test_a_non_run_pose_without_text_is_unchanged(self):
        with mock.patch.object(gen, "_outfit", return_value={"gender": "male"}):
            spec = gen.sprite_spec({"character": "Lucky_the_Pocket_Gnome", "pose": "stand"})
            self.assertEqual(spec["characters"][0]["source"], "preset")
            spec = gen.sprite_spec({"character": "Lucky_the_Pocket_Gnome", "pose": "kick"})
            self.assertEqual(spec["characters"][0]["source"], "preset")

    def test_text_with_non_run_pose_returns_400_via_http(self):
        c = forge.app.test_client()
        r = c.post("/api/sprites/generate", json={"character": "Lucky_the_Pocket_Gnome", "text": "1boy, gnome", "pose": "stand"})
        self.assertEqual(r.status_code, 400, r.get_json())
        self.assertIn("text", r.get_json()["error"].lower())
        self.assertIn("run pose", r.get_json()["error"].lower())

    def test_a_cycle_set_gives_every_frame_the_same_text_and_its_own_pose_and_seed(self):
        params = {"character": "Lucky_the_Pocket_Gnome", "text": "1boy, gnome", "model": "novaFurryXL_ilV140.safetensors", "style": "none",
                  "variants": [{"pose": n, "seed": 42} for n in RUN]}
        items = gen.resolve_variants(params)
        self.assertEqual([it["pose"] for it in items], RUN)
        self.assertEqual({it["spec"]["characters"][0]["text"] for it in items}, {"1boy, gnome"})
        self.assertEqual({it["spec"]["seed"] for it in items}, {42})
        self.assertEqual({it["spec"]["model"] for it in items}, {"novaFurryXL_ilV140.safetensors"})
        self.assertEqual(len({json.dumps(it["spec"]["skeleton"]) for it in items}), 8)


if __name__ == "__main__":
    unittest.main()
