"""Tests for scene export with store.load_asset integration.

Covers:
1. Missing layers are skipped (not errored) when exporting a scene
2. Malformed asset files are handled gracefully during export
"""

import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ["SCENEFORGE_DATA"] = tempfile.mkdtemp(prefix="sf-test-export-")

from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import cut, store  # noqa: E402


def png(color, size=(100, 100), mode="RGB"):
    buf = io.BytesIO()
    Image.new(mode, size, color).save(buf, "PNG")
    return buf.getvalue()


class SceneExportLoadTest(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def test_missing_background_layer_skipped(self):
        """A scene with a background that doesn't exist should still export (background layer skipped)."""
        sid = self.c.post("api/sprites/upload?name=Test", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Test Scene"}).get_json()
        sc.update(
            background={"id": "nonexistent-bg"},
            width=320,
            height=180,
            layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}],
        )
        self.c.put("/api/scenes/" + sc["id"], json=sc)

        # Export should succeed even though the background doesn't exist
        r = self.c.post("/api/scenes/%s/export" % sc["id"])
        self.assertEqual(r.status_code, 200, "Export should succeed with missing background")
        img = Image.open(io.BytesIO(r.data))
        self.assertEqual(img.size, (320, 180))

    def test_missing_sprite_layer_skipped(self):
        """A scene with a sprite layer that doesn't exist should still export (sprite layer skipped)."""
        bid = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (320, 180))).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Test Scene"}).get_json()
        sc.update(
            background={"id": bid},
            width=320,
            height=180,
            layers=[{"id": "a", "sprite": "nonexistent-sprite", "x": 0.5, "y": 0.9, "h": 0.5}],
        )
        self.c.put("/api/scenes/" + sc["id"], json=sc)

        # Export should succeed even though the sprite doesn't exist
        r = self.c.post("/api/scenes/%s/export" % sc["id"])
        self.assertEqual(r.status_code, 200, "Export should succeed with missing sprite")
        img = Image.open(io.BytesIO(r.data))
        self.assertEqual(img.size, (320, 180))

    def test_malformed_asset_raises_on_decode(self):
        """A malformed (corrupted) asset file should cause load_asset to raise, not return None."""
        # Create a background with valid data first
        bid = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (320, 180))).get_json()["id"]

        # Corrupt the file by overwriting it with garbage
        bg_path = store.asset_path("backgrounds", bid)
        with open(bg_path, "wb") as f:
            f.write(b"this is not a valid PNG file")

        # load_asset should raise for the corrupted file (file exists but can't be decoded)
        with self.assertRaises(Exception):
            store.load_asset("backgrounds", bid)

    def test_scene_export_with_malformed_background_raises(self):
        """A scene with a malformed background should fail export (file exists but can't be decoded)."""
        bid = self.c.post("/api/backgrounds/upload?name=Field", data=png((10, 120, 10), (320, 180))).get_json()["id"]
        sid = self.c.post("/api/sprites/upload?name=Test", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]

        # Corrupt the background file
        bg_path = store.asset_path("backgrounds", bid)
        with open(bg_path, "wb") as f:
            f.write(b"corrupted data")

        sc = self.c.post("/api/scenes", json={"name": "Test Scene"}).get_json()
        sc.update(
            background={"id": bid},
            width=320,
            height=180,
            layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}],
        )
        self.c.put("/api/scenes/" + sc["id"], json=sc)

        # Export should fail because the background file is corrupted (exists but not decodable)
        r = self.c.post("/api/scenes/%s/export" % sc["id"])
        self.assertNotEqual(r.status_code, 200, "Export should fail with malformed background")

    def test_load_asset_storeerror_during_export_is_400_json(self):
        """When store.load_asset raises StoreError during export, the route answers 400 with a JSON error field."""
        from unittest import mock

        sid = self.c.post("/api/sprites/upload?name=Test", data=png((255, 0, 0, 255), (40, 100), "RGBA")).get_json()["id"]
        sc = self.c.post("/api/scenes", json={"name": "Test Scene"}).get_json()
        sc.update(
            width=320,
            height=180,
            layers=[{"id": "a", "sprite": sid, "x": 0.5, "y": 0.9, "h": 0.5}],
        )
        self.c.put("/api/scenes/" + sc["id"], json=sc)

        with mock.patch.object(store, "load_asset", side_effect=store.StoreError("forced load failure")):
            r = self.c.post("/api/scenes/%s/export" % sc["id"])
        self.assertEqual(r.status_code, 400)
        body = r.get_json()
        self.assertIsNotNone(body)
        self.assertIn("error", body)
        self.assertIn("forced load failure", body["error"])


if __name__ == "__main__":
    unittest.main()
