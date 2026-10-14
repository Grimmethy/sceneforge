"""`no_props`: generate a character sprite WITHOUT the props its CharacterForge definition holds (a weighted '(holding a whip:1.1)' or
'(carrying a stone block:1.1)' beats any negative prompt). The character's keywords are fetched from CharacterForge, the prop tags are
dropped, and the rest goes to PromptForge as `source: custom`. No model, no GPU, no network (CharacterForge is stubbed).

Run: .venv/bin/python -m unittest discover -s test   (or as modules: python -m unittest test.test_props)
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from core import gen  # noqa: E402

# the real CharacterForge keyword strings, 2026-10-14
OVERSEER = ("1other, anthro, furry, pig, (snout:1.1), pink skin, small tusks, curly tail, floppy ears, male, tall, heavy build, stern expression, "
            "(plain linen shirt with rolled sleeves:1.2), (brown wool waistcoat with pewter buttons, buttoned up:1.1), dark knee breeches, "
            "sturdy leather boots, simple dark brown flat cloth cap, modest working-gentleman clothes, (holding a whip:1.1), ledger at belt, looking down")
PEASANT = ("1other, anthro, furry, goat, caprine, (goat horns:1.1), long ears, fur, tail, male, broad shoulders, strong, rough linen tunic, "
           "rope belt, bare forearms, sunburnt, short hair, (carrying a stone block:1.1)")
RECORDS = {
    "Overseer_pig": {"keywords": OVERSEER, "negative_add": "human face, fedora", "conditions": []},
    "Peasant_A_goat": {"keywords": PEASANT, "negative_add": "human face", "conditions": [
        {"id": "bruised", "keywords": "bruised face, black eye, bandaged hand", "negative": "smiling, clean clothes"},
        {"id": "resolved", "keywords": "lit by firelight, determined expression, (holding a torch:1.1), straightened", "negative": ""}]},
}


def fake_cf(base, path, body=None, timeout=60):
    name = path.rsplit("/", 1)[-1]
    if base != gen.CF_URL or name not in RECORDS:
        raise OSError("unreachable or unknown: %s%s" % (base, path))
    return json.dumps(RECORDS[name]).encode()


def tags(text):
    return [t.strip() for t in gen.split_tags(text)]


class StripPropsTest(unittest.TestCase):
    def test_the_overseers_whip_and_ledger_go_and_everything_else_stays(self):
        kept = tags(gen.strip_props(OVERSEER))
        self.assertNotIn("(holding a whip:1.1)", kept)
        self.assertNotIn("ledger at belt", kept)
        for want in ("(snout:1.1)", "simple dark brown flat cloth cap", "(brown wool waistcoat with pewter buttons, buttoned up:1.1)",
                     "sturdy leather boots", "looking down", "1other"):
            self.assertIn(want, kept)
        self.assertEqual(len(kept), len(tags(OVERSEER)) - 2)

    def test_the_peasants_stone_block_goes(self):
        kept = tags(gen.strip_props(PEASANT))
        self.assertFalse(any("stone block" in t for t in kept))
        self.assertIn("rope belt", kept)               # clothing is not a prop, even though it says belt
        self.assertEqual(len(kept), len(tags(PEASANT)) - 1)

    def test_commas_inside_parentheses_do_not_split_a_tag(self):
        self.assertEqual(tags("a, (b, c:1.1), d"), ["a", "(b, c:1.1)", "d"])
        self.assertEqual(gen.strip_props("a, (holding a lantern, high:1.2), d"), "a, d")

    def test_other_prop_verbs_and_blank_input(self):
        self.assertEqual(gen.strip_props("x, wielding an axe, clutching a bag, gripping a rope, y"), "x, y")
        self.assertEqual(gen.strip_props(""), "")
        self.assertEqual(gen.strip_props(None), "")


class SpriteSpecTest(unittest.TestCase):
    def spec(self, **p):
        with mock.patch.object(gen, "_req", side_effect=fake_cf):
            return gen.sprite_spec(dict({"character": "Overseer_pig"}, **p))

    def test_default_is_unchanged_a_preset_character(self):
        ch = self.spec()["characters"][0]
        self.assertEqual((ch["source"], ch["name"]), ("preset", "Overseer_pig"))
        self.assertNotIn("text", ch)

    def test_no_props_sends_custom_text_without_the_props(self):
        s = self.spec(no_props=True, expression="angry")
        ch = s["characters"][0]
        self.assertEqual((ch["source"], ch["expression"]), ("custom", "angry"))
        self.assertNotIn("whip", ch["text"])
        self.assertNotIn("ledger", ch["text"])
        self.assertIn("simple dark brown flat cloth cap", ch["text"])
        self.assertIn("human face", s["negative"])              # the character's negative_add still applies

    def test_no_props_keeps_the_condition_and_its_negative_but_not_its_prop(self):
        bruised = self.spec(character="Peasant_A_goat", condition="bruised", no_props=True)
        self.assertIn("bruised face", bruised["characters"][0]["text"])
        self.assertNotIn("stone block", bruised["characters"][0]["text"])
        self.assertIn("clean clothes", bruised["negative"])
        resolved = self.spec(character="Peasant_A_goat", condition="resolved", no_props=True)
        self.assertIn("lit by firelight", resolved["characters"][0]["text"])
        self.assertNotIn("torch", resolved["characters"][0]["text"])

    def test_no_props_with_characterforge_down_or_unknown_is_a_clear_error(self):
        with mock.patch.object(gen, "_req", side_effect=OSError("down")):
            with self.assertRaisesRegex(ValueError, "CharacterForge"):
                gen.sprite_spec({"character": "Overseer_pig", "no_props": True})
        with mock.patch.object(gen, "_req", side_effect=fake_cf):
            with self.assertRaisesRegex(ValueError, "Nobody_pig"):
                gen.sprite_spec({"character": "Nobody_pig", "no_props": True})

    def test_a_crowd_set_inherits_no_props(self):
        with mock.patch.object(gen, "_req", side_effect=fake_cf):
            items = gen.resolve_variants({"character": "Overseer_pig", "no_props": True,
                                          "variants": [{"pose": "kick"}, {"pose": "club_swing"}]})
        self.assertEqual([i["spec"]["characters"][0]["source"] for i in items], ["custom", "custom"])
        self.assertTrue(all("whip" not in i["spec"]["characters"][0]["text"] for i in items))


if __name__ == "__main__":
    unittest.main()
