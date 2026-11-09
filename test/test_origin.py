"""Asset provenance: PATCH /api/<kind>/<id> {origin: {forge, slug, file?}} records which forge entry an asset came from. No GPU, no network."""
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402


def png():
    b = io.BytesIO()
    Image.new("RGBA", (20, 40), (200, 0, 0, 255)).save(b, "PNG")
    return b.getvalue()


class OriginTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()
        self.sid = self.c.post("/api/sprites/upload?name=Ett", data=png()).get_json()["id"]

    def patch(self, body, kind="sprites", aid=None):
        return self.c.patch("/api/%s/%s" % (kind, aid or self.sid), json=body)

    def meta(self, kind="sprites", aid=None):
        return [m for m in self.c.get("/api/" + kind).get_json() if m["id"] == (aid or self.sid)][0]

    def test_set_and_read_back_without_touching_the_name(self):
        r = self.patch({"origin": {"forge": "characterforge", "slug": "Ettercap", "file": "images/Ettercap/canon/a.png"}})
        self.assertEqual(r.status_code, 200)
        m = self.meta()
        self.assertEqual(m["origin"], {"forge": "characterforge", "slug": "Ettercap", "file": "images/Ettercap/canon/a.png"})
        self.assertEqual(m["name"], "Ett")
        self.assertEqual(m["source"], "upload")           # the old string key is untouched

    def test_file_is_optional_and_name_and_origin_can_go_together(self):
        self.patch({"name": "Ettercap A", "origin": {"forge": "promptforge", "slug": "a58c15f2_0.png"}})
        m = self.meta()
        self.assertEqual((m["name"], m["origin"]), ("Ettercap A", {"forge": "promptforge", "slug": "a58c15f2_0.png"}))

    def test_null_clears_it_and_a_plain_rename_keeps_it(self):
        self.patch({"origin": {"forge": "characterforge", "slug": "Ettercap"}})
        self.patch({"name": "Renamed"})
        self.assertIn("origin", self.meta())
        self.assertEqual(self.patch({"origin": None}).status_code, 200)
        self.assertNotIn("origin", self.meta())
        self.assertEqual(self.meta()["name"], "Renamed")

    def test_bad_values_are_400_naming_the_part(self):
        good = {"forge": "characterforge", "slug": "Ettercap"}
        cases = [("origin must be an object", "text"), ("origin must be an object", 5), ("origin.forge is required", {"slug": "x"}),
                 ("origin.slug is required", {"forge": "x"}), ("origin.forge is not valid", dict(good, forge="Bad Forge")),
                 ("origin.slug is not valid", dict(good, slug="has space")), ("origin.slug is not valid", dict(good, slug="a/b")),
                 ("origin.slug is not valid", dict(good, slug=7)), ("origin.file is not valid", dict(good, file="../x.png")),
                 ("origin.file is not valid", dict(good, file="a/../x.png")), ("origin.file is not valid", dict(good, file="/abs.png")),
                 ("unknown key(s): extra", dict(good, extra=1))]
        for msg, origin in cases:
            r = self.patch({"origin": origin})
            self.assertEqual(r.status_code, 400, origin)
            self.assertIn(msg, r.get_json()["error"], origin)
        self.assertNotIn("origin", self.meta())

    def test_neither_field_is_still_name_required(self):
        r = self.patch({})
        self.assertEqual(r.status_code, 400)
        self.assertIn("name is required", r.get_json()["error"])

    def test_unknown_id_is_an_error_and_backgrounds_accept_it(self):
        for body in ({"origin": {"forge": "characterforge", "slug": "X"}}, {"origin": None}):
            self.assertEqual(self.patch(body, aid="nope").status_code, 400)
        bid = self.c.post("/api/backgrounds/upload?name=Cave", data=png()).get_json()["id"]
        self.assertEqual(self.patch({"origin": {"forge": "promptforge", "slug": "cave.png"}}, "backgrounds", bid).status_code, 200)
        self.assertEqual(self.meta("backgrounds", bid)["origin"]["slug"], "cave.png")


if __name__ == "__main__":
    unittest.main()
