"""Checks Docs/ARCHITECTURE-core-server.md against server/app.py and server/core/. Reads files only; never imports app.py or starts a server."""
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
APP = os.path.join(REPO, "server", "app.py")
NOTE = os.path.join(REPO, "Docs", "ARCHITECTURE-core-server.md")
CORE_MODULES = ("arrange", "cut", "gen", "poses", "split", "store", "work")
DECORATOR_RE = re.compile(r'@app\.route\("([^"]+)"')
ROW_RE = re.compile(r"^\|[^|\n]*\|[ \t]*`(/[^`]*)`[ \t]*\|[ \t]*`\w+`[ \t]*\|[ \t]*\d+[ \t]*\|[ \t]*$", re.M)


def _read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def _app_routes(app_text):
    return DECORATOR_RE.findall(app_text)


def _unnamed_routes(note, app_text):
    """Route paths from app_text that the note does not name as a whole backticked path.
    A bare substring test would accept /api/sprites because /api/sprites/upload contains it."""
    return sorted(set(p for p in _app_routes(app_text) if "`%s`" % p not in note))


def _unnamed_modules(note):
    """Core modules that the note does not name as a whole backticked server/core/<m>.py path."""
    return [m for m in CORE_MODULES if "`server/core/%s.py`" % m not in note]


def _route_row_problems(note, app_text):
    """Compare the route table's backticked path column with the @app.route paths as sorted lists.
    Reports duplicate rows, routes with no row and rows with no route."""
    rows = ROW_RE.findall(note)
    routes = _app_routes(app_text)
    problems = []
    if not routes:
        problems.append("no @app.route decorators found in server/app.py")
    dupes = sorted(set(r for r in rows if rows.count(r) > 1))
    if dupes:
        problems.append("duplicate route table rows: %s" % ", ".join(dupes))
    if sorted(rows) != sorted(routes):
        no_row = sorted(set(routes) - set(rows))
        no_route = sorted(set(rows) - set(routes))
        problems.append("routes with no row: %s; rows with no route: %s" % (no_row, no_route))
    return problems


class ArchitectureNoteTest(unittest.TestCase):
    def test_note_exists(self):
        self.assertTrue(os.path.isfile(NOTE), "missing %s" % NOTE)

    def test_every_route_path_in_app_is_named_in_note(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        app = _read(APP)
        self.assertTrue(_app_routes(app), "no @app.route paths found in server/app.py")
        self.assertEqual(_unnamed_routes(note, app), [], "route paths missing from the note")

    def test_note_names_each_core_module(self):
        note = _read(NOTE) if os.path.isfile(NOTE) else ""
        self.assertEqual(_unnamed_modules(note), [], "core modules missing from the note")

    def test_route_table_has_one_row_per_route(self):
        note = _read(NOTE)
        app = _read(APP)
        self.assertTrue(_app_routes(app), "no @app.route decorators found in server/app.py")
        self.assertEqual(_route_row_problems(note, app), [], "route table does not match the @app.route decorators in server/app.py")

    def test_mutant_prefix_route_is_not_named(self):
        # The note names only /api/sprites/upload; /api/sprites must still be reported missing.
        app = '@app.route("/api/sprites")\n'
        note = "| POST | `/api/sprites/upload` | `asset_upload` | 289 |\n"
        self.assertEqual(_unnamed_routes(note, app), ["/api/sprites"])

    def test_mutant_duplicate_row_in_place_of_route_is_reported(self):
        app = '@app.route("/a")\n@app.route("/b")\n'
        note = "| GET | `/a` | `a` | 1 |\n| GET | `/a` | `a` | 1 |\n"
        problems = " ".join(_route_row_problems(note, app))
        self.assertIn("duplicate route table rows: /a", problems)
        self.assertIn("/b", problems)

    def test_mutant_route_with_no_row_is_reported(self):
        app = '@app.route("/a")\n@app.route("/b")\n'
        note = "| GET | `/a` | `a` | 1 |\n"
        self.assertNotEqual(_route_row_problems(note, app), [])

    def test_mutant_row_removed_from_real_note_is_reported(self):
        note = _read(NOTE)
        app = _read(APP)
        removed = "\n".join(l for l in note.splitlines() if not l.startswith("| GET | `/api/backlog` |"))
        self.assertNotEqual(removed, note.rstrip("\n"), "test setup: the backlog row was not found in the note")
        self.assertIn("/api/backlog", " ".join(_route_row_problems(removed, app)))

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
