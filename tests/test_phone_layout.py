"""Phone width: the Scenes editor stacks to one column (backdrop picker, then canvas, then layers). F1."""
import re
import unittest
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "web" / "style.css"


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


class PhoneLayoutTest(unittest.TestCase):
    def test_phone_width_stacks_scenes_to_one_column(self):
        block = _media_block(CSS.read_text(encoding="utf-8"), "@media (max-width: 600px)")
        self.assertRegex(block, r"\.editor\s*\{\s*grid-template-columns\s*:\s*1fr\s*\}")

    def test_phone_width_orders_picker_canvas_layers(self):
        block = _media_block(CSS.read_text(encoding="utf-8"), "@media (max-width: 600px)")
        self.assertIn(".editor>.panel:first-child{order:1}", block)
        self.assertIn("#stageWrap{order:2}", block)
        self.assertIn(".editor>.panel:last-child{order:3}", block)


if __name__ == "__main__":
    unittest.main()
