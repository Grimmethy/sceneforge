"""Crowd sets: POST /api/sprites/generate with `variants` makes one sprite per item, each with its own pose/action/expression/seed.

PromptForge (gen.generate), the CharacterForge outfit lookup and the cut-out are stubbed: no GPU, no model, no network.
A crowd needs two swinging, one kicking and one jeering, all the same character; `batch` only changes the seed.

Run: .venv/bin/python -m unittest discover -s test   (or as modules: python -m unittest test.test_variants)
"""
import io
import os
import sys
import tempfile
import time
import unittest
import urllib.error
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import cut, gen, store  # noqa: E402


def png_bytes():
    buf = io.BytesIO()
    Image.new("RGBA", (16, 16), (255, 255, 255, 255)).save(buf, "PNG")
    return buf.getvalue()


BASE = {"character": "Overseer_pig", "style": "watercolor", "cfg": 5.5, "negative": "blurry", "cutout": False}


class Harness:
    """Patches the outside world and records every spec that would have gone to PromptForge."""

    def __init__(self, fail_at=None, exc=None):
        self.specs = []
        self.fail_at = fail_at          # 0-based index of the generate() call that raises
        self.exc = exc

    def generate(self, spec):
        i = len(self.specs)
        self.specs.append(spec)
        if self.fail_at is not None and i == self.fail_at:
            raise self.exc
        return png_bytes(), {"images": ["x.png"], "prompt_used": {"positive": "stub prompt %d" % i}}

    def __enter__(self):
        self.patches = [mock.patch.object(gen, "generate", side_effect=self.generate),
                        mock.patch.object(gen, "_outfit", return_value={})]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *a):
        for p in self.patches:
            p.stop()


def wait(jid, timeout=15):
    t0 = time.time()
    while time.time() - t0 < timeout:
        j = gen.job(jid)
        if j["status"] != "running":
            return j
        time.sleep(0.02)
    raise AssertionError("job did not finish")


class VariantResolutionTest(unittest.TestCase):
    def test_each_item_overrides_pose_action_expression_and_seed_and_inherits_the_rest(self):
        params = dict(BASE, variants=[
            {"pose": "club_swing", "action": "swinging a heavy club", "expression": "angry", "seed": 11},
            {"pose": "kick", "action": "kicking", "seed": 22},
            {"pose": "fist_raised", "expression": "smug"},
        ])
        with Harness() as h:
            j = wait(gen.start_variants(params))
        self.assertEqual(j["status"], "done")
        self.assertEqual(len(h.specs), 3)
        s0, s1, s2 = h.specs
        self.assertEqual([s["seed"] for s in (s0, s1)], [11, 22])
        self.assertIn("swinging a heavy club", s0["setting"])
        self.assertEqual(s0["characters"][0]["expression"], "angry")
        self.assertEqual(s2["characters"][0]["expression"], "smug")
        self.assertEqual(s1["characters"][0]["expression"], "flat")                     # unset: the default, not the neighbour's
        self.assertNotEqual(s0["skeleton"], s1["skeleton"])                             # different pose, different skeleton
        self.assertNotEqual(s1["skeleton"], s2["skeleton"])
        for s in h.specs:                                                               # inherited from the top level
            self.assertEqual(s["characters"][0]["name"], "Overseer_pig")
            self.assertEqual(s["style"], "watercolor")
            self.assertEqual(s["cfg"], 5.5)
            self.assertIn("blurry", s["negative"])

    def test_an_item_never_inherits_the_top_level_seed_and_items_get_distinct_random_seeds(self):
        params = dict(BASE, seed=999, variants=[{"pose": "stand"}, {"pose": "stand"}, {"pose": "stand"}])
        with Harness() as h:
            wait(gen.start_variants(params))
        seeds = [s["seed"] for s in h.specs]
        self.assertNotIn(999, seeds)
        self.assertEqual(len(set(seeds)), 3)

    def test_an_explicit_zero_seed_is_kept_but_none_and_empty_inherit(self):
        with Harness():
            items = gen.resolve_variants(dict(BASE, variants=[{"seed": 0}, {"seed": 1}, {"seed": None}, {"seed": ""}]))
        self.assertEqual(items[0]["params"]["seed"], 0)
        self.assertEqual(items[0]["spec"]["seed"], 0)
        self.assertEqual(items[1]["spec"]["seed"], 1)
        for it in items[2:]:                       # omitted: no seed in params, a fresh random one in the spec
            self.assertNotIn("seed", it["params"])
            self.assertIsInstance(it["spec"]["seed"], int)

    def test_an_empty_pose_inherits_the_base_pose_or_stand(self):
        with Harness():
            items = gen.resolve_variants(dict(BASE, variants=[{"pose": ""}]))
            self.assertEqual(items[0]["pose"], "stand")
            items = gen.resolve_variants(dict(BASE, pose="kick", variants=[{"pose": ""}, {"pose": None}]))
        self.assertEqual([it["pose"] for it in items], ["kick", "kick"])

    def test_resolve_rejects_bad_requests_and_names_the_item(self):
        bad = [
            ({"variants": [{"pose": "no_such_pose"}]}, "variant 1"),
            ({"variants": [{"pose": "stand"}, {"posee": "stand"}]}, "variant 2"),      # a typo'd field is rejected, not ignored
            ({"variants": []}, "1"),
            ({"variants": [{"pose": "stand"}] * 9}, "8"),
            ({"variants": ["stand"]}, "variant 1"),
            ({"variants": "stand"}, "list"),
        ]
        for extra, needle in bad:
            with self.subTest(extra=str(extra)[:50]):
                with self.assertRaises(ValueError) as cm:
                    gen.resolve_variants(dict(BASE, **extra))
                self.assertIn(needle, str(cm.exception))

    def test_seed_zero_is_kept_and_the_next_item_does_not_inherit_the_top_level_seed(self):
        items = gen.resolve_variants(dict(BASE, seed=7, variants=[{"seed": 0}, {}]))
        self.assertEqual(items[0]["params"]["seed"], 0)
        self.assertEqual(items[0]["spec"]["seed"], 0)
        self.assertNotEqual(items[1]["spec"]["seed"], 7)

    def test_two_items_with_seed_zero_both_keep_zero(self):
        items = gen.resolve_variants(dict(BASE, variants=[{"seed": 0}, {"seed": 0}]))
        for it in items:
            self.assertEqual(it["params"]["seed"], 0)
            self.assertEqual(it["spec"]["seed"], 0)

    def test_seed_none_or_empty_string_gets_a_fresh_seed_and_no_seed_key_in_params(self):
        for val in (None, ""):
            with self.subTest(seed=val):
                items = gen.resolve_variants(dict(BASE, variants=[{"seed": val}]))
                self.assertNotIn("seed", items[0]["params"])
                self.assertIsInstance(items[0]["spec"]["seed"], int)


class VariantApiTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def post(self, kind, body):
        with Harness() as h:
            r = self.c.post("/api/%s/generate" % kind, json=body)
            if r.status_code == 200:
                wait(r.get_json()["job_id"])
        return r, h

    def test_a_valid_request_returns_a_job_id_and_generates_one_sprite_per_item(self):
        r, h = self.post("sprites", dict(BASE, variants=[{"pose": "club_swing"}, {"pose": "kick"}]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(h.specs), 2)

    def test_invalid_requests_are_400_and_generate_nothing(self):
        cases = [
            ("sprites", dict(BASE, variants=[{"pose": "no_such_pose"}])),
            ("sprites", dict(BASE, variants=[{"pose": "stand", "bogus": 1}])),
            ("sprites", dict(BASE, variants=[])),
            ("sprites", dict(BASE, variants=[{"pose": "stand"}] * 9)),
            ("sprites", dict(BASE, variants=["stand"])),
            ("sprites", dict(BASE, variants=[{"pose": "stand"}], batch=2)),            # both: ambiguous
            ("backgrounds", {"text": "a village", "variants": [{"pose": "stand"}]}),     # sprites only
            ("sprites", {"variants": [{"pose": "stand"}]}),                             # no character
        ]
        for kind, body in cases:
            with self.subTest(kind=kind, body=str(body)[:60]):
                r, h = self.post(kind, body)
                self.assertEqual(r.status_code, 400, r.get_data(as_text=True)[:200])
                self.assertIn("error", r.get_json())
                self.assertEqual(h.specs, [], "nothing may reach PromptForge")

    def test_the_single_sprite_route_answers_400_for_an_unknown_pose_not_500(self):
        r, h = self.post("sprites", dict(BASE, pose="no_such_pose"))
        self.assertEqual(r.status_code, 400)
        self.assertEqual(h.specs, [])


class VariantJobTest(unittest.TestCase):
    def test_sprites_are_named_per_item_and_the_job_reports_per_item_results(self):
        params = dict(BASE, variants=[{"pose": "club_swing", "name": "Pig A"}, {"pose": "kick"}, {"pose": "fist_raised", "name": "Pig C"}])
        with Harness():
            j = wait(gen.start_variants(params))
        self.assertEqual(j["status"], "done")
        self.assertEqual((j["total"], j["failed"]), (3, 0))
        self.assertEqual([it["status"] for it in j["items"]], ["ok", "ok", "ok"])
        self.assertEqual([it["name"] for it in j["items"]], ["Pig A", "Overseer_pig kick 2", "Pig C"])   # default '<character> <pose> <n>'
        self.assertEqual(j["done"], [it["id"] for it in j["items"]])
        meta = store.get_meta("sprites", j["items"][1]["id"])
        self.assertEqual(meta["name"], "Overseer_pig kick 2")
        self.assertEqual(meta["variant_set"], j["id"])
        self.assertEqual(meta["variant_index"], 2)
        self.assertEqual(meta["params"]["pose"], "kick")                                   # the variant's own params are stored
        self.assertEqual(meta["source"], "generated")

    def test_an_item_specific_cutout_failure_is_recorded_and_the_other_items_carry_on(self):
        calls = {"n": 0}

        def keep(img):
            calls["n"] += 1
            if calls["n"] == 2:
                raise ValueError("the cut-out is empty")
            return img.convert("RGBA")

        params = dict(BASE, cutout=True, variants=[{"pose": "stand"}, {"pose": "kick"}, {"pose": "fist_raised"}])
        with Harness() as h, mock.patch.object(cut, "cut_out", side_effect=lambda im: im.convert("RGBA")), \
                mock.patch.object(cut, "keep_main_figure", side_effect=keep):
            j = wait(gen.start_variants(params))
        self.assertEqual(len(h.specs), 3, "item 3 must still be generated")
        self.assertEqual([it["status"] for it in j["items"]], ["ok", "error", "ok"])
        self.assertIn("empty", j["items"][1]["error"])
        self.assertEqual(j["failed"], 1)
        self.assertEqual(j["status"], "done")
        self.assertEqual(len(j["done"]), 2)
        # an item that failed leaves NOTHING behind: no blank half-processed sprite in the library
        ids = {m["id"] for m in store.list_assets("sprites")}
        self.assertEqual(sum(1 for it in j["items"] if it["id"] in ids), 2)
        self.assertEqual({it["id"] for it in j["items"] if it["status"] == "ok"} - ids, set())
        names_in_library = [m["name"] for m in store.list_assets("sprites") if m.get("variant_set") == j["id"]]
        self.assertEqual(sorted(names_in_library), sorted(it["name"] for it in j["items"] if it["status"] == "ok"))

    def test_promptforge_unreachable_stops_the_job_and_skips_the_rest(self):
        for exc in (urllib.error.URLError("connection refused"), ConnectionRefusedError("refused"), RuntimeError("generation failed")):
            with self.subTest(exc=type(exc).__name__):
                params = dict(BASE, variants=[{"pose": "stand"}, {"pose": "kick"}, {"pose": "fist_raised"}])
                with Harness(fail_at=1, exc=exc) as h:
                    j = wait(gen.start_variants(params))
                self.assertEqual(len(h.specs), 2, "nothing may be generated after the stop")
                self.assertEqual([it["status"] for it in j["items"]], ["ok", "error", "skipped"])
                self.assertEqual(j["status"], "error")
                self.assertTrue(j["error"])
                self.assertEqual(len(j["done"]), 1)                                        # the first sprite stays saved and listed

    def test_every_item_failing_locally_ends_in_error(self):
        params = dict(BASE, cutout=True, variants=[{"pose": "stand"}, {"pose": "kick"}])
        with Harness(), mock.patch.object(cut, "cut_out", side_effect=ValueError("the cut-out is empty")):
            j = wait(gen.start_variants(params))
        self.assertEqual([it["status"] for it in j["items"]], ["error", "error"])
        self.assertEqual(j["status"], "error")
        self.assertIn("empty", j["error"])


class ExistingBatchPathUnchangedTest(unittest.TestCase):
    def test_batch_still_repeats_one_spec_with_new_seeds(self):
        with Harness() as h:
            j = wait(gen.start("sprites", dict(BASE, pose="club_swing", action="swinging"), batch=3))
        self.assertEqual(j["status"], "done")
        self.assertEqual(len(h.specs), 3)
        self.assertEqual(len({s["seed"] for s in h.specs}), 3)
        for s in h.specs:
            self.assertEqual(s["skeleton"], h.specs[0]["skeleton"])
            self.assertIn("swinging", s["setting"])
        self.assertNotIn("items", j)                                                        # the old job shape is untouched

    def test_batch_still_ends_on_the_first_error_of_any_kind(self):
        with Harness(fail_at=1, exc=ValueError("the cut-out is empty")) as h:
            j = wait(gen.start("sprites", dict(BASE), batch=3))
        self.assertEqual(len(h.specs), 2)
        self.assertEqual(j["status"], "error")
        self.assertEqual(len(j["done"]), 1)


if __name__ == "__main__":
    unittest.main()
