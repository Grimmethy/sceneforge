"""store.load_asset: decoded PIL Image for a stored asset, None when the file is absent, StoreError for unknown kinds.

Run: .venv/bin/python -m unittest discover -s test   (or as a module: python -m unittest test.test_load_asset)
"""
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from PIL import Image  # noqa: E402

from core import cut, store  # noqa: E402


def _make_png(kind, aid, name="test"):
    """Save a tiny RGBA PNG under the active DATA dir under `kind/aid.png` and return the saved id."""
    buf = io.BytesIO()
    Image.new("RGBA", (4, 4), (255, 255, 255, 255)).save(buf, "PNG")
    return store.save_asset(kind, buf.getvalue(), name, aid=aid)["id"]


class LoadAssetTest(unittest.TestCase):
    def test_load_asset_returns_image_for_each_kind(self):
        """Every kind in store.KINDS: save a PNG, load_asset returns a PIL Image."""
        for kind in store.KINDS:
            with self.subTest(kind=kind):
                aid = _make_png(kind, "load-%s" % kind)
                img = store.load_asset(kind, aid)
                self.assertIsInstance(img, Image.Image, "%s load_asset returned %r" % (kind, type(img).__name__))
                self.assertEqual(img.size, (4, 4))

    def test_load_asset_returns_none_when_file_missing(self):
        for kind in store.KINDS:
            with self.subTest(kind=kind):
                self.assertIsNone(store.load_asset(kind, "no-such-asset"))

    def test_load_asset_raises_store_error_for_unknown_kind(self):
        with self.assertRaises(store.StoreError):
            store.load_asset("scenes", "anything")

    def test_load_asset_unknown_kind_is_not_asset_missing(self):
        with self.assertRaises(store.StoreError) as cm:
            store.load_asset("scenes", "anything")
        self.assertNotIsInstance(cm.exception, store.AssetMissing)

    def test_read_asset_missing_file_raises_asset_missing(self):
        for kind in store.KINDS:
            with self.subTest(kind=kind):
                with self.assertRaises(store.AssetMissing) as cm:
                    store.read_asset(kind, "no-such-asset")
                self.assertIsInstance(cm.exception, store.StoreError)

    def test_read_asset_unknown_kind_raises_plain_store_error(self):
        with self.assertRaises(store.StoreError) as cm:
            store.read_asset("scenes", "anything")
        self.assertNotIsInstance(cm.exception, store.AssetMissing)

    def test_load_asset_independent_of_error_message(self):
        """Absence is detected by exception type, not wording."""
        with mock.patch.object(store, "read_asset", side_effect=store.AssetMissing("different wording")):
            self.assertIsNone(store.load_asset("sprites", "x"))
        with mock.patch.object(store, "read_asset", side_effect=store.StoreError("no asset file for x")):
            with self.assertRaises(store.StoreError):
                store.load_asset("sprites", "x")

    def test_load_asset_uses_relative_import(self):
        """The function-level import must be `from . import cut`, never bare `import cut`."""
        import inspect
        src = inspect.getsource(store.load_asset)
        self.assertIn("from . import cut", src, "load_asset must use `from . import cut`")
        self.assertNotIn("import cut", src.replace("from . import cut", ""),
                         "load_asset must not contain a bare `import cut`")


if __name__ == "__main__":
    unittest.main()
