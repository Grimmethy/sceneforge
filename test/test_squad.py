"""Squad composer (core/squad.py and /api/squads/*): layout presets, subject extraction, the sticker border, alpha, determinism, validation and the routes.
Synthetic images only: no GPU, no network, no model."""
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

import app as forge  # noqa: E402
from core import squad, store  # noqa: E402


def figure(color=(200, 30, 30), size=(60, 100), box=(15, 10, 45, 95), bg=(240, 240, 240), alpha=False):
    """A plain-background still with one rectangle for the figure (or the same on a transparent ground)."""
    im = Image.new("RGBA" if alpha else "RGB", size, (0, 0, 0, 0) if alpha else bg)
    for x in range(box[0], box[2]):
        for y in range(box[1], box[3]):
            im.putpixel((x, y), color + ((255,) if alpha else ()))
    return im


def png(im):
    b = io.BytesIO(); im.save(b, "PNG"); return b.getvalue()


M = lambda *counts: [{"count": c, "ratio": 0.5} for c in counts]


class Layout(unittest.TestCase):
    def rows(self, preset, *counts, **kw):
        p, rows = squad.layout(M(*counts), preset, **kw)
        return p, rows

    def by_row(self, placements):
        out = {}
        for p in placements:
            out.setdefault(p["y"], []).append(p)
        return [sorted(v, key=lambda q: q["x"]) for _, v in sorted(out.items())]

    def test_row_is_one_centred_line_standing_on_zero(self):
        p, rows = self.rows("row", 1, 1, 1)
        self.assertEqual(rows, [3])
        self.assertEqual({q["y"] + q["h"] for q in p}, {0})
        xs = sorted(q["x"] for q in p); lefts = xs[0]; right = max(q["x"] + q["w"] for q in p)
        self.assertAlmostEqual(lefts, -right, places=2)                                   # centred on x = 0
        self.assertAlmostEqual(xs[1] - xs[0], 232, places=2)                                # a 200 wide figure plus 8% of the height

    def test_overlap_and_spacing_change_the_step_between_neighbours(self):
        base = sorted(q["x"] for q in self.rows("row", 1, 1)[0])
        tight = sorted(q["x"] for q in self.rows("row", 1, 1, overlap=0.5)[0])
        wide = sorted(q["x"] for q in self.rows("row", 1, 1, spacing=0.5)[0])
        self.assertAlmostEqual(base[1] - base[0], 232, places=2)
        self.assertAlmostEqual(tight[1] - tight[0], 132, places=2)
        self.assertAlmostEqual(wide[1] - wide[0], 200 + 200, places=2)

    def test_stagger_has_two_rows_with_the_back_row_higher_and_shifted(self):
        p, rows = self.rows("stagger", 2, 1, 1, 1)
        self.assertEqual(rows, [2, 3])
        back, front = self.by_row(p)
        self.assertEqual((len(back), len(front)), (2, 3))
        self.assertAlmostEqual(front[0]["y"] + 400, 0, places=2)
        self.assertAlmostEqual(back[0]["y"] - front[0]["y"], -0.25 * 400, places=2)
        centre = lambda row: (row[0]["x"] + row[-1]["x"] + row[-1]["w"]) / 2
        self.assertGreater(centre(back), centre(front))                                     # the back row is shifted by half a step

    def test_triangle_rows_grow_toward_the_front(self):
        self.assertEqual(self.rows("triangle", 1, 1, 1)[1], [1, 2])
        self.assertEqual(self.rows("triangle", 3, 3)[1], [1, 2, 3])
        self.assertEqual(self.rows("triangle", 1, 1, 1, 1)[1], [1, 3])
        self.assertEqual(self.rows("triangle", 1)[1], [1])
        rows = self.by_row(self.rows("triangle", 3, 3)[0])
        self.assertEqual([len(r) for r in rows], [1, 2, 3])
        self.assertTrue(all(rows[i][0]["y"] < rows[i + 1][0]["y"] for i in range(2)))

    def test_the_largest_count_stands_in_front_and_z_follows_the_rows(self):
        for preset in ("stagger", "triangle"):
            p, _ = self.rows(preset, 1, 4, 1)
            rows = self.by_row(p)
            self.assertIn(1, {q["member"] for q in rows[-1]}, preset)                       # member 1 (count 4) is in the front row
            zs = [[q["z"] for q in r] for r in rows]
            self.assertLess(max(zs[0]), min(zs[-1]))

    def test_the_front_row_is_filled_from_the_largest_count_first(self):
        p, _ = self.rows("stagger", 1, 1, 4)
        front = self.by_row(p)[-1]
        self.assertEqual([q["member"] for q in front], [2, 2, 2])                           # 6 figures, a front row of 3, all copies of the count-4 member
        p, _ = self.rows("triangle", 1, 3, 2)
        self.assertEqual({q["member"] for q in self.by_row(p)[-1]}, {1})                    # the count-3 member fills the front row of three

    def test_each_member_appears_count_times_and_figures_are_equal_height(self):
        p, _ = self.rows("stagger", 3, 2, 1)
        self.assertEqual(sorted((q["member"]) for q in p), [0, 0, 0, 1, 1, 2])
        self.assertEqual({q["h"] for q in p}, {squad.FIGURE_HEIGHT})

    def test_deterministic_and_validated(self):
        self.assertEqual(self.rows("triangle", 2, 2, 1), self.rows("triangle", 2, 2, 1))
        for kw in ({"overlap": 0.7}, {"overlap": -0.1}, {"spacing": 2}, {"row_gap": -1}):
            with self.assertRaises(squad.SquadError, msg=str(kw)):
                squad.layout(M(1, 1), "row", **kw)
        with self.assertRaises(squad.SquadError):
            squad.layout(M(1, 1), "circle")


class Extraction(unittest.TestCase):
    def test_a_plain_ground_is_removed_and_the_figure_is_kept(self):
        out, did = squad.extract_subject(figure())
        self.assertTrue(did)
        a = np.asarray(out)
        self.assertEqual(tuple(a[0, 0]), (240, 240, 240, 0)); self.assertEqual(tuple(a[50, 30]), (200, 30, 30, 255))
        self.assertEqual(int((a[..., 3] == 255).sum()), 30 * 85)

    def test_transparent_input_is_left_alone(self):
        im = figure(alpha=True)
        out, did = squad.extract_subject(im)
        self.assertFalse(did); self.assertEqual(np.asarray(out).tolist(), np.asarray(im).tolist())

    def test_only_ground_connected_to_the_border_goes(self):
        im = figure(box=(5, 5, 55, 95))
        for x in range(25, 35):
            for y in range(40, 50):
                im.putpixel((x, y), (240, 240, 240))                                          # a hole inside the figure, same colour as the ground
        a = np.asarray(squad.extract_subject(im)[0])
        self.assertEqual(a[45, 30, 3], 255)                                                  # the enclosed hole stays
        self.assertEqual(a[2, 2, 3], 0)

    def test_a_figure_matching_the_ground_in_only_some_channels_is_kept(self):
        a = np.asarray(squad.extract_subject(figure(color=(240, 240, 100)), 24)[0])          # equals the ground in red and green, far in blue
        self.assertEqual(int(a[50, 30, 3]), 255); self.assertEqual(int(a[2, 2, 3]), 0)

    def test_tolerance_decides_how_near_a_colour_counts_as_ground(self):
        im = figure()
        px = im.load()
        for x in range(0, 60):
            for y in range(0, 10):
                px[x, y] = (230, 232, 236)                                                    # a slightly different ground along the top
        self.assertEqual(np.asarray(squad.extract_subject(im, 24)[0])[2, 2, 3], 0)
        self.assertEqual(np.asarray(squad.extract_subject(im, 2)[0])[2, 2, 3], 255)

    def test_no_ground_connected_to_the_border_means_nothing_to_remove(self):
        out, did = squad.extract_subject(Image.fromarray(np.random.RandomState(1).randint(0, 255, (30, 30, 3), dtype=np.uint8)), 0)
        self.assertFalse(did); self.assertEqual(np.asarray(out)[..., 3].min(), 255)


class Render(unittest.TestCase):
    def setUp(self):
        self.fig = squad.cut.crop_to_content(squad.extract_subject(figure())[0])             # 30 x 85, red
        self.p, _ = squad.layout([{"count": 1, "ratio": self.fig.size[0] / self.fig.size[1]}] * 2, "row")

    def test_transparent_output_has_exact_alpha_and_the_figures_in_place(self):
        clear, white = squad.render([self.fig, self.fig], self.p, 0)
        a = np.asarray(clear)
        self.assertEqual(clear.mode, "RGBA"); self.assertEqual(int(a[0, 0, 3]), 0)
        self.assertGreater(int((a[..., 3] == 255).sum()), 0)
        self.assertEqual(white.mode, "RGB"); self.assertEqual(white.getpixel((0, 0)), (255, 255, 255))

    def test_the_sticker_border_is_n_pixels_white_and_opaque_around_the_silhouette(self):
        for n in (4, 10):
            clear, _ = squad.render([self.fig, self.fig], self.p, n)
            a = np.asarray(clear)
            cols = np.where((a[..., 3] > 0).any(axis=0))[0]; rows = np.where((a[..., 3] > 0).any(axis=1))[0]
            red = (a[..., 0] > 150) & (a[..., 1] < 80) & (a[..., 3] == 255)
            rc = np.where(red.any(axis=0))[0]; rr = np.where(red.any(axis=1))[0]
            self.assertEqual(rc.min() - cols.min(), n, n); self.assertEqual(cols.max() - rc.max(), n, n)      # left and right
            self.assertEqual(rr.min() - rows.min(), n, n); self.assertEqual(rows.max() - rr.max(), n, n)      # top and bottom
            border = (a[..., 3] > 0) & ~red
            self.assertTrue((a[border][:, :3] == 255).all()); self.assertTrue((a[border][:, 3] == 255).all())

    def test_no_border_means_no_extra_pixels_and_the_canvas_gets_bigger_with_a_border(self):
        c0, _ = squad.render([self.fig, self.fig], self.p, 0); c9, _ = squad.render([self.fig, self.fig], self.p, 9)
        self.assertEqual((c9.size[0] - c0.size[0], c9.size[1] - c0.size[1]), (18, 18))
        a = np.asarray(c0); self.assertTrue(((a[..., 3] == 0) | (a[..., 0] > 150)).all())

    def test_the_border_scales_with_the_size(self):
        native, _ = squad.render([self.fig, self.fig], self.p, 20)
        clear, _ = squad.render([self.fig, self.fig], self.p, 20, size=max(native.size) * 2)
        a = np.asarray(clear)
        cols = np.where((a[..., 3] > 0).any(axis=0))[0]
        red = (a[..., 0] > 150) & (a[..., 1] < 80) & (a[..., 3] == 255)
        gap = np.where(red.any(axis=0))[0].min() - cols.min()
        self.assertTrue(36 <= gap <= 48, gap)                                             # twice 20 px (soft resized edges add a few); unscaled it would be 20

    def test_size_sets_the_long_side(self):
        clear, white = squad.render([self.fig, self.fig], self.p, 6, size=300)
        self.assertEqual(max(clear.size), 300); self.assertEqual(clear.size, white.size)


class Compose(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.dir = self.tmp.name
        self.paths = []
        for i, col in enumerate([(200, 30, 30), (30, 30, 200), (30, 200, 30)]):
            p = os.path.join(store.DATA, "squad-test-%d.png" % i); figure(col).save(p); self.paths.append(p)

    def tearDown(self):
        self.tmp.cleanup()
        for p in self.paths:
            if os.path.exists(p): os.remove(p)

    def spec(self, **kw):
        return {"members": [{"path": self.paths[0], "count": 2}, {"path": self.paths[1], "count": 1}, {"path": self.paths[2], "count": 1}], "layout": "stagger", "border_px": 6, **kw}

    def test_same_input_gives_identical_bytes_and_the_saved_params_rerun_it(self):
        a = squad.compose(self.spec()); b = squad.compose(self.spec())
        self.assertEqual((a[0], a[1]), (b[0], b[1]))
        c = squad.compose(a[2]["params"])
        self.assertEqual((a[0], a[1]), (c[0], c[1]))
        self.assertEqual(a[2]["rows"], [2, 2]); self.assertEqual(a[2]["extracted"], [True, True, True])
        self.assertEqual(len(a[2]["placements"]), 4)

    def test_each_option_changes_the_result(self):
        base = squad.compose(self.spec())[0]
        for kw in ({"layout": "triangle"}, {"border_px": 0}, {"spacing": 0.3}, {"overlap": 0.4}, {"size": 200}):
            self.assertNotEqual(squad.compose(self.spec(**kw))[0], base, kw)

    def test_validation(self):
        bad = [({"members": []}, "2 to 6"), ({"members": [{"path": self.paths[0], "count": 1}]}, "2 to 6"), ("x", "JSON object"),
               (self.spec(layout="circle"), "layout"), (self.spec(border_px=-1), "border_px"), (self.spec(border_px=1.5), "border_px"), (self.spec(border_px=True), "border_px"),
               (self.spec(size=10), "size"), (self.spec(tolerance=500), "tolerance"), (self.spec(spacing="x"), "spacing"), (self.spec(overlap=0.9), "overlap")]
        for spec, msg in bad:
            with self.assertRaises(squad.SquadError, msg=msg) as ctx:
                squad.compose(spec)
            self.assertIn(msg, str(ctx.exception))
        for count in (0, 9, True, "2", None):
            s = self.spec(); s["members"][0]["count"] = count
            with self.assertRaises(squad.SquadError, msg=str(count)):
                squad.compose(s)
        s = self.spec(); s["members"] = [{"path": self.paths[0], "count": 8}] * 4
        with self.assertRaises(squad.SquadError) as ctx:
            squad.compose(s)
        self.assertIn("at most 24", str(ctx.exception))

    def test_member_references_are_checked(self):
        for member, msg in (({"count": 1}, "needs an image"), ({"sprite": "nope", "count": 1}, "no sprite"), ({"path": "/etc/hostname", "count": 1}, "inside the data folder"),
                            ({"path": os.path.join(store.DATA, "..", "..", "etc", "hostname"), "count": 1}, "inside the data folder"), ({"path": os.path.join(store.DATA, "absent.png"), "count": 1}, "readable image")):
            s = self.spec(); s["members"][0] = member
            with self.assertRaises(squad.SquadError, msg=msg) as ctx:
                squad.compose(s)
            self.assertIn(msg, str(ctx.exception))
        bad = os.path.join(store.DATA, "squad-test-bad.png")
        with open(bad, "wb") as fh:
            fh.write(b"not an image")
        try:
            s = self.spec(); s["members"][0] = {"path": bad, "count": 1}
            with self.assertRaises(squad.SquadError):
                squad.compose(s)
        finally:
            os.remove(bad)

    def test_an_extra_allowed_root_and_an_empty_cutout(self):
        s = self.spec(); s["members"][0] = {"path": os.path.join(self.dir, "x.png"), "count": 1}
        figure().save(s["members"][0]["path"])
        with self.assertRaises(squad.SquadError):
            squad.compose(s)
        self.assertTrue(squad.compose(s, roots=(self.dir,))[0])
        Image.new("RGB", (40, 40), (240, 240, 240)).save(os.path.join(self.dir, "blank.png"))
        s["members"][1] = {"path": os.path.join(self.dir, "blank.png"), "count": 1}
        with self.assertRaises(squad.SquadError) as ctx:
            squad.compose(s, roots=(self.dir,))
        self.assertIn("nothing left", str(ctx.exception))


class Routes(unittest.TestCase):
    def setUp(self):
        self.c = forge.app.test_client()

    def test_compose_get_image_white_layout_and_list(self):
        sprites = [store.save_asset("sprites", png(figure(col, alpha=True)), "member-%d" % i) for i, col in enumerate([(200, 30, 30), (30, 30, 200), (30, 200, 30)])]
        ids = [s["id"] for s in sprites]                                              # save_asset returns the new asset metadata
        r = self.c.post("/api/squads/compose", json={"members": [{"sprite": ids[0], "count": 2}, {"sprite": ids[1], "count": 1}, {"sprite": ids[2], "count": 1}], "layout": "triangle", "border_px": 5, "name": "Test Squad"})
        j = r.get_json(); self.assertEqual(r.status_code, 200, j)
        self.assertTrue(j["id"].startswith("test-squad-")); self.assertEqual(j["layout"]["rows"], [1, 3])
        img = Image.open(io.BytesIO(self.c.get(j["image"]).data)); self.assertEqual(img.mode, "RGBA")
        white = Image.open(io.BytesIO(self.c.get(j["white"]).data)); self.assertEqual(white.mode, "RGB")
        self.assertEqual(img.size, white.size)
        layout = self.c.get(j["layout_url"]).get_json()
        self.assertEqual(layout["id"], j["id"]); self.assertEqual(layout["params"]["layout"], "triangle")
        again = self.c.post("/api/squads/compose", json=layout["params"]).get_json()
        self.assertEqual(self.c.get(again["image"]).data, self.c.get(j["image"]).data)             # the saved params re-run the compose
        self.assertIn(j["id"], self.c.get("/api/squads").get_json())

    def test_a_squad_id_cannot_climb_out_of_the_squads_folder(self):
        store._dir("squads")                                                              # the folder must exist for a climbing path to resolve
        outside = os.path.join(store.DATA, "outside.png")
        Image.new("RGB", (4, 4)).save(outside)
        try:
            with self.assertRaises(store.StoreError):
                squad.read("../outside")
        finally:
            os.remove(outside)

    def test_errors_are_400_and_unknown_squads_are_400_not_500(self):
        for body in ({}, {"members": []}, {"members": [{"sprite": "x", "count": 1}] * 2}, None):
            r = self.c.post("/api/squads/compose", json=body) if body is not None else self.c.post("/api/squads/compose", data="nope", content_type="text/plain")
            self.assertEqual(r.status_code, 400, body); self.assertIn("error", r.get_json())
        self.assertEqual(self.c.get("/api/squads/nope-123456/image").status_code, 400)
        self.assertEqual(self.c.get("/api/squads/..%2Fx/layout").status_code in (400, 404), True)
        self.assertEqual(self.c.get("/api/squads/BAD ID/image").status_code in (400, 404), True)


class Page(unittest.TestCase):
    def test_the_squads_view_is_wired_into_the_page(self):
        web = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "web")
        with open(os.path.join(web, "index.html")) as fh:
            html = fh.read()
        with open(os.path.join(web, "squads.js")) as fh:
            js = fh.read()
        for needle in ('data-view="squads"', 'id="v-squads"', 'id="sqGo"', "squads.js"):
            self.assertIn(needle, html, needle)
        for needle in ("/api/squads/compose", "members", "border_px"):
            self.assertIn(needle, js, needle)


if __name__ == "__main__":
    unittest.main()
