"""store.read_asset: raw bytes of a stored asset or its original, StoreError when the file is missing or the kind is unknown.

Run: .venv/bin/python -m unittest discover -s test   (or as a module: python -m unittest test.test_store_read_asset)
"""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from core import store  # noqa: E402


class ReadAssetTest(unittest.TestCase):
    def setUp(self):
        self.aid = store.save_asset("sprites", b"CUT", "Goblin", orig_bytes=b"ORIG")["id"]

    def test_returns_the_stored_bytes(self):
        self.assertEqual(store.read_asset("sprites", self.aid), b"CUT")

    def test_orig_returns_the_original_bytes(self):
        self.assertEqual(store.read_asset("sprites", self.aid, orig=True), b"ORIG")

    def test_missing_original_raises_store_error(self):
        aid = store.save_asset("sprites", b"CUT", "No original")["id"]
        with self.assertRaises(store.StoreError) as cm:
            store.read_asset("sprites", aid, orig=True)
        self.assertIn("original", str(cm.exception))

    def test_missing_asset_raises_store_error(self):
        with self.assertRaises(store.StoreError):
            store.read_asset("backgrounds", "nosuchid")

    def test_unknown_kind_raises_store_error_not_a_path_error(self):
        with self.assertRaises(store.StoreError) as cm:
            store.read_asset("scenes", self.aid)
        self.assertIn("unknown asset kind", str(cm.exception))


if __name__ == "__main__":
    unittest.main()
