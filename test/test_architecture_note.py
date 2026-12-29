"""Checks Docs/ARCHITECTURE-core-server.md against server/app.py and server/core/. Reads files only; never imports app.py or starts a server."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
APP = os.path.join(REPO, "server", "app.py")
NOTE = os.path.join(REPO, "Docs", "ARCHITECTURE-core-server.md")
CORE_MODULES = ("arrange", "cut", "gen", "poses", "split", "store", "work")


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ArchitectureNoteTest(unittest.TestCase):
    def test_note_exists(self):
        self.assertTrue(os.path.isfile(NOTE), "missing %s" % NOTE)

    def test_every_route_path_in_app_is_named_in_note(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        paths = re.findall(r'@app\.route\("([^"]+)"', _read(APP))
        self.assertTrue(paths, "no @app.route paths found in server/app.py")
        missing = sorted(set(p for p in paths if p not in note))
        self.assertEqual(missing, [], "route paths missing from the note")

    def test_note_names_each_core_module(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        missing = [m for m in CORE_MODULES if "server/core/%s.py" % m not in note]
        self.assertEqual(missing, [], "core modules missing from the note")

    def test_route_table_has_one_row_per_route(self):
        note = _read(NOTE)
        app = _read(APP)
        rows = re.findall(r"^\|[^|\n]*\|[ \t]*`(/[^`]*)`[ \t]*\|[ \t]*`\w+`[ \t]*\|[ \t]*\d+[ \t]*\|[ \t]*$", note, re.M)
        routes = re.findall(r"@app\.route\(", app)
        self.assertTrue(routes, "no @app.route decorators found in server/app.py")
        self.assertEqual(len(rows), len(routes), "route table rows do not match the @app.route decorators in server/app.py")

    def test_each_core_module_has_a_file(self):
        missing = [m for m in CORE_MODULES if not os.path.isfile(os.path.join(REPO, "server", "core", m + ".py"))]
        self.assertEqual(missing, [], "core module files missing from server/core/")

    def test_route_table_lines_point_at_handlers(self):
        note = _read(NOTE)
        lines = _read(APP).splitlines()
        rows = re.findall(r"^\|[^|\n]*\|[^|\n]*\|[ \t]*`(\w+)`[ \t]*\|[ \t]*(\d+)[ \t]*\|[ \t]*$", note, re.M)
        self.assertGreaterEqual(len(rows), 30, "route table rows not found")
        bad = []
        for handler, num in rows:
            i = int(num) - 1
            if i < 0 or i >= len(lines) or not lines[i].startswith("@app."):
                bad.append("%s: line %s is not an @app decorator" % (handler, num))
                continue
            names = [m.group(1) for m in (re.match(r"def (\w+)\(", l) for l in lines[i + 1:i + 4]) if m]
            if not names or names[0] != handler:
                bad.append("%s: line %s does not decorate it" % (handler, num))
        self.assertEqual(bad, [], "route table line numbers are wrong")

    def test_note_states_port_and_upload_defaults(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        self.assertIn("7439", note, "SCENEFORGE_PORT default 7439 not in note")
        self.assertIn("40 MiB", note, "MAX_UPLOAD default 40 MiB not in note")

    def test_note_setting_rows_match_app_defaults(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        app = _read(APP)
        port = re.search(r'PORT = int\(os\.environ\.get\("SCENEFORGE_PORT", "(\d+)"\)\)', app)
        self.assertIsNotNone(port, "PORT default not found in server/app.py")
        self.assertIn("MAX_UPLOAD = 40 * 1024 * 1024", app, "MAX_UPLOAD default not found in server/app.py")
        port_rows = [l for l in note.splitlines() if "`SCENEFORGE_PORT`" in l]
        self.assertTrue(port_rows, "SCENEFORGE_PORT row missing from the note")
        self.assertIn(port.group(1), port_rows[0], "SCENEFORGE_PORT row does not state the app.py default")
        upload_rows = [l for l in note.splitlines() if "`MAX_UPLOAD`" in l]
        self.assertTrue(upload_rows, "MAX_UPLOAD row missing from the note")
        self.assertIn("40 MiB", upload_rows[0], "MAX_UPLOAD row does not state the 40 MiB default")


if __name__ == "__main__":
    unittest.main()
