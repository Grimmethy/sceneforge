"""Phone width: the Scenes editor stacks to one column (backdrop picker, then canvas, then layers). F1."""
import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "web" / "style.css"

# The phone-width rules this file guards, as literal CSS text.
PHONE_RULES = [
    ".editor{grid-template-columns:1fr}",
    ".editor>.panel:first-child{order:1}",
    "#stageWrap{order:2}",
    ".editor>.panel:last-child{order:3}",
]


def _media_block(css, query):
    m = re.search(re.escape(query) + r"\s*\{", css)
    if not m:
        raise AssertionError(f"missing {query}")
    depth, i = 1, m.end()
    while i < len(css) and depth:
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        i += 1
    if depth:
        raise AssertionError("unclosed media block")
    return css[m.end():i - 1]


def _assert_phone_editor(css):
    """Raises AssertionError unless css has the phone-width Scenes rules in a max-width: 600px block."""
    block = _media_block(css, "@media (max-width: 600px)")
    if not re.search(r"\.editor\s*\{\s*grid-template-columns\s*:\s*1fr\s*\}", block):
        raise AssertionError("no 600px block sets .editor to one column")
    for rule in PHONE_RULES[1:]:
        if rule not in block:
            raise AssertionError(f"missing {rule}")


class PhoneLayoutTest(unittest.TestCase):
    def setUp(self):
        self.css = CSS.read_text(encoding="utf-8")

    def test_phone_width_stacks_scenes_to_one_column(self):
        block = _media_block(self.css, "@media (max-width: 600px)")
        self.assertRegex(block, r"\.editor\s*\{\s*grid-template-columns\s*:\s*1fr\s*\}")

    def test_phone_width_orders_picker_canvas_layers(self):
        block = _media_block(self.css, "@media (max-width: 600px)")
        self.assertIn(".editor>.panel:first-child{order:1}", block)
        self.assertIn("#stageWrap{order:2}", block)
        self.assertIn(".editor>.panel:last-child{order:3}", block)

    def test_removing_each_phone_rule_fails(self):
        for rule in PHONE_RULES:
            with self.subTest(rule=rule):
                self.assertIn(rule, self.css)
                with self.assertRaises(AssertionError):
                    # Remove every copy: the same order rules also sit in the 700px block, which comes first.
                    _assert_phone_editor(self.css.replace(rule, ""))

    def test_changing_breakpoint_from_600px_to_48px_fails(self):
        mutated = self.css.replace("@media (max-width: 600px)", "@media (max-width: 48px)", 1)
        self.assertNotEqual(mutated, self.css)
        with self.assertRaises(AssertionError):
            _assert_phone_editor(mutated)


if __name__ == "__main__":
    unittest.main()
