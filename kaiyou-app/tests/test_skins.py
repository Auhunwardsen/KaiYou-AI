"""Skin Studio (CS2 weapon-skin maker): engine tests + a window smoke test.

Engine:  python3 -m pytest tests/test_skins.py
Window:  xvfb-run -a -s "-screen 0 1400x900x24" /usr/bin/python3.12 tests/test_skins.py   (saves screenshots to
         tests/screens/skinstudio_*.png; under pytest the window test is skipped without Tk/DISPLAY)
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
SHOTS = os.path.join(ROOT, "tests", "screens")

OBJ = """# synthetic test mesh: a quad + a triangle with UVs
o test
v 0 0 0
v 1 0 0
v 1 1 0
v 0 1 0
v 0 0 1
v 1 0 1
v 0 1 1
vt 0.0 0.0
vt 0.5 0.0
vt 0.5 0.5
vt 0.0 0.5
vt 0.6 0.6
vt 1.0 0.6
vt 0.6 1.0
vn 0 0 1
f 1/1/1 2/2/1 3/3/1 4/4/1
f 5/5/1 6/6/1 7/7/1
"""


def px(img):
    """Pixel tuples (getdata() is deprecated in Pillow 13)."""
    b, n = img.tobytes(), len(img.getbands())
    if n == 1:
        return list(b)
    return [tuple(b[i:i + n]) for i in range(0, len(b), n)]


def write_obj(folder):
    p = os.path.join(folder, "test_weapon.obj")
    with open(p, "w") as f:
        f.write(OBJ)
    return p


class SkinEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.environ["KAIYOU_HOME"] = self.tmp
        from kaiyou import skins
        self.S = skins
        from PIL import Image
        self.Image = Image
        self.obj = write_obj(self.tmp)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---------------------------------------------------------------- UVs
    def test_parse_obj_and_islands(self):
        S = self.S
        mesh = S.parse_obj(self.obj)
        self.assertEqual(len(mesh["v"]), 7)
        self.assertEqual(len(mesh["vt"]), 7)
        self.assertEqual(len(mesh["tris"]), 3)  # quad -> 2 + triangle
        self.assertEqual(len(mesh["edges"]), 7)  # quad outline (4) + triangle (3), no diagonal
        m = S.islands_mask(mesh, 200, 200)
        cov = S.coverage(m)
        self.assertAlmostEqual(cov, 0.25 + 0.08, delta=0.01)
        # OBJ v is up: the quad (v 0..0.5) is the BOTTOM-left quadrant of the image
        self.assertEqual(m.getpixel((50, 150)), 255)
        self.assertEqual(m.getpixel((50, 50)), 0)
        self.assertEqual(m.getpixel((140, 60)), 255)  # inside the triangle (u .7, v .7)
        wire = S.uv_wire(mesh, 200, 200)
        self.assertEqual(wire.mode, "RGBA")
        self.assertGreater(wire.getchannel("A").getbbox()[2], 150)

    @staticmethod
    def _grid_mesh(side=60):
        vt = [(j / side, i / side) for i in range(side + 1) for j in range(side + 1)]
        tris, edges = [], set()
        for i in range(side):
            for j in range(side):
                a = i * (side + 1) + j
                b, c, d = a + 1, a + side + 1, a + side + 2
                for t in ((a, b, c), (b, d, c)):
                    tris.append(t + t)
                    for x, y in ((t[0], t[1]), (t[1], t[2]), (t[2], t[0])):
                        edges.add((min(x, y), max(x, y)))
        return {"v": [(0, 0, 0)] * len(vt), "vt": vt, "tris": tris, "edges": sorted(edges)}

    def test_islands_mask_converts_each_uv_point_once(self):
        S = self.S
        mesh = S.parse_obj(self.obj)
        calls = []
        real = S._uvxy
        S._uvxy = lambda uv, w, h: calls.append(1) or real(uv, w, h)
        try:
            S.islands_mask(mesh, 64, 64)
        finally:
            S._uvxy = real
        self.assertLessEqual(len(calls), len(mesh["vt"]))

    def test_uv_wire_matches_a_plain_per_edge_drawing(self):
        S, Image = self.S, self.Image
        from PIL import ImageDraw
        mesh = self._grid_mesh()
        color = (255, 138, 31, 200)
        for w, h, x0, y0, sx, sy in ((200, 150, 0.0, 0.0, None, None), (200, 150, -300.0, -250.0, 900.0, 700.0),
                                     (120, 90, 10.0, -5.0, 2000.0, 1500.0)):
            got = S.uv_wire(mesh, w, h, color, x0, y0, sx, sy)
            sx_, sy_ = w if sx is None else sx, h if sy is None else sy
            want = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(want)
            for a, b in mesh["edges"]:
                ua, ub = mesh["vt"][a], mesh["vt"][b]
                d.line([(x0 + ua[0] * sx_, y0 + (1 - ua[1]) * sy_), (x0 + ub[0] * sx_, y0 + (1 - ub[1]) * sy_)],
                       fill=color)
            self.assertEqual(got.tobytes(), want.tobytes())
            self.assertIsNotNone(got.getchannel("A").getbbox())

    def test_uv_wire_skips_edges_outside_a_zoomed_view(self):
        S = self.S
        mesh = self._grid_mesh()
        drawn = []
        from PIL import ImageDraw
        real = ImageDraw.ImageDraw.line
        ImageDraw.ImageDraw.line = lambda self_, *a, **k: drawn.append(1) or real(self_, *a, **k)
        try:
            S.uv_wire(mesh, 100, 100, (1, 2, 3, 255), -4000.0, -4000.0, 8192.0, 8192.0)
        finally:
            ImageDraw.ImageDraw.line = real
        self.assertGreater(len(drawn), 0)
        self.assertLess(len(drawn), len(mesh["edges"]) // 4)

    def test_drag_scale_after_follows_frame_time(self):
        S = self.S
        self.assertEqual(S.drag_scale_after(1.0, 100), 0.8)
        self.assertEqual(S.drag_scale_after(0.45, 100), 0.4)
        self.assertEqual(S.drag_scale_after(0.5, 10), 0.55)
        self.assertEqual(S.drag_scale_after(1.0, 10), 1.0)
        self.assertEqual(S.drag_scale_after(0.7, 45), 0.7)
        self.assertEqual(S.drag_scale_after(0.7, None), 0.7)

    def _fake_studio(self, viewable=True, scale=1.0):
        import threading
        from types import SimpleNamespace
        from kaiyou import skinstudio
        S = SimpleNamespace(
            has3d=True, tab="3d", m3={"F": [0] * 100}, _last3=0.0, _render3d_id=0, _mesh_revision=1, _tex_color=None,
            _tex_maps=None, yaw=0.1, pitch=0.2, doc={}, settings={}, _ev3=threading.Event(), _req3=None,
            _drag_scale=scale, _visible3d=viewable, _retry3d=None, retries=[],
            cv3=SimpleNamespace(winfo_width=lambda: 2000, winfo_height=lambda: 1500, winfo_viewable=lambda: viewable))
        S.win = SimpleNamespace(after=lambda ms, fn: S.retries.append(ms) or "job")
        S._preview_shown = lambda: skinstudio.SkinStudio._preview_shown(S)
        S._retry_3d_later = lambda: skinstudio.SkinStudio._retry_3d_later(S)
        S.request = lambda force=False: skinstudio.SkinStudio.request_3d(S, force)
        return S

    def test_drag_frames_use_the_adaptive_scale_and_release_frames_do_not(self):
        full = self._fake_studio(scale=1.0)
        full.request(force=False)
        small = self._fake_studio(scale=0.5)
        small.request(force=False)
        self.assertEqual(full._req3[6:8], (420, 315))
        self.assertEqual(small._req3[6:8], (210, 157))
        small._last3 = 0.0
        small.request(force=True)
        self.assertEqual(small._req3[6:8], (860, 620))  # the final frame is always full size

    def test_nothing_is_rendered_while_minimized_or_hidden(self):
        hidden = self._fake_studio(viewable=False)
        hidden.request(force=True)
        hidden.request(force=False)
        self.assertIsNone(hidden._req3)
        self.assertFalse(hidden._ev3.is_set())
        self.assertEqual(hidden.retries, [1000])  # one cheap re-check, not one per request
        shown = self._fake_studio(viewable=True)
        shown.request(force=True)
        self.assertIsNotNone(shown._req3)

    def test_span_pixels_pick_exactly_the_pixels_the_whole_box_would(self):
        """The row spans must keep every pixel the old whole-box walk accepted (same order), for slivers, huge,
        off-screen, flat and tiny triangles."""
        S = self.S
        np = S.np
        if np is None:
            self.skipTest("numpy not installed")
        rng = np.random.RandomState(7)
        w, h = 90, 60
        pts = []
        for _ in range(900):
            kind = rng.randint(0, 5)
            if kind == 0:
                pts.append(rng.uniform(-20, 110, 6))                      # ordinary, partly off-screen
            elif kind == 1:
                c = rng.uniform(0, 90, 2); d = rng.uniform(-60, 60, 2)
                pts.append(np.array([c[0], c[1], c[0] + d[0], c[1] + d[1], c[0] + d[0] + 0.01, c[1] + d[1] - 0.01]))  # sliver
            elif kind == 2:
                pts.append(rng.uniform(-3000, 3000, 6))                   # huge
            elif kind == 3:
                y = rng.uniform(0, 60); pts.append(np.array([5, y, 40, y, 20, y + rng.uniform(-3, 3)]))  # nearly flat
            else:
                c = rng.uniform(0, 80, 2); pts.append(np.array([c[0], c[1], c[0] + 0.4, c[1] + 0.2, c[0] + 0.1, c[1] + 0.5]))
        P = np.array(pts, dtype=np.float32)
        x0, y0, x1, y1, x2, y2 = (P[:, i] for i in range(6))
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        xmin = np.clip(np.floor(np.minimum(np.minimum(x0, x1), x2)), 0, w - 1).astype(np.int64)
        xmax = np.clip(np.ceil(np.maximum(np.maximum(x0, x1), x2)), 0, w - 1).astype(np.int64)
        ymin = np.clip(np.floor(np.minimum(np.minimum(y0, y1), y2)), 0, h - 1).astype(np.int64)
        ymax = np.clip(np.ceil(np.maximum(np.maximum(y0, y1), y2)), 0, h - 1).astype(np.int64)
        idx = np.nonzero(np.abs(area) > 1e-9)[0]

        def inside(tri, px, py):
            fx, fy = px.astype(np.float32) + 0.5, py.astype(np.float32) + 0.5
            a = area[tri]
            w0 = ((x1[tri] - fx) * (y2[tri] - fy) - (x2[tri] - fx) * (y1[tri] - fy)) / a
            w1 = ((x2[tri] - fx) * (y0[tri] - fy) - (x0[tri] - fx) * (y2[tri] - fy)) / a
            w2 = 1.0 - w0 - w1
            return (w0 >= -1e-4) & (w1 >= -1e-4) & (w2 >= -1e-4)

        bw, bh = xmax - xmin + 1, ymax - ymin + 1
        cnt = bw[idx] * bh[idx]
        tri = np.repeat(idx, cnt)
        local = np.arange(int(cnt.sum())) - np.repeat(np.cumsum(cnt) - cnt, cnt)
        bx, by = xmin[tri] + local % bw[tri], ymin[tri] + local // bw[tri]
        keep = inside(tri, bx, by)
        want = list(zip(tri[keep].tolist(), bx[keep].tolist(), by[keep].tolist()))
        t2, px, py = S._span_pixels(idx, x0, x1, x2, y0, y1, y2, xmin, xmax, ymin, ymax)
        keep2 = inside(t2, px, py)
        got = list(zip(t2[keep2].tolist(), px[keep2].tolist(), py[keep2].tolist()))
        self.assertGreater(len(want), 1000)
        self.assertEqual(got, want)
        self.assertLess(len(t2), len(tri) * 0.8)  # and it really generates fewer pixels

    def test_dilation_bleeds_edge_colors(self):
        S, Image = self.S, self.Image
        mesh = S.parse_obj(self.obj)
        m = S.islands_mask(mesh, 128, 128)
        img = Image.new("RGB", (128, 128), (0, 0, 0))
        img.paste((255, 0, 0), mask=m)
        out = S.dilate(img, m, 4)
        self.assertEqual(out.getpixel((66, 100)), (255, 0, 0))  # 2 px right of the quad's edge (x=64)
        self.assertEqual(out.getpixel((70, 100)), (0, 0, 0))   # 6 px away: untouched
        self.assertEqual(out.getpixel((30, 100)), (255, 0, 0))  # inside stays
        self.assertEqual(img.getpixel((66, 100)), (0, 0, 0))   # original not modified
        self.assertEqual(S.dilate(img, m, 0).tobytes(), img.tobytes())

    # ---------------------------------------------------------------- patterns + blending
    def test_patterns_deterministic_by_seed(self):
        S = self.S
        for k in S.PATTERNS:
            a = S.render_pattern(k, 96, 96, seed=5)
            b = S.render_pattern(k, 96, 96, seed=5)
            c = S.render_pattern(k, 96, 96, seed=6)
            self.assertEqual(a.size, (96, 96), k)
            self.assertEqual(a.tobytes(), b.tobytes(), f"{k} not deterministic")
            if k != "carbon":  # carbon fiber weave is regular by design
                self.assertNotEqual(a.tobytes(), c.tobytes(), f"{k} ignores the seed")
            self.assertGreater(len(set(px(a.convert("RGB")))), 1, k)

    def test_pattern_without_numpy(self):
        S = self.S
        saved = S.np
        try:
            S.np = None
            a = S.render_pattern("tiger", 64, 64, seed=3)
            b = S.render_pattern("marble", 64, 64, seed=3)
            self.assertEqual(a.size, (64, 64))
            self.assertEqual(b.size, (64, 64))
            n = S.normal_from_height(self.Image.linear_gradient("L").resize((32, 32)).rotate(90), 2.0)
            self.assertEqual(n.mode, "RGB")
        finally:
            S.np = saved

    def test_blend_modes_math(self):
        S, Image = self.S, self.Image
        for mode in S.BLENDS:
            for a, b in ((40, 200), (200, 40), (128, 128), (10, 250), (255, 255), (0, 77)):
                doc = S.new_doc("b", 16)
                doc["layers"] = [S.new_layer("solid", params={"color": S.rgb_hex((b, b, b))}, blend=mode),
                                 S.new_layer("solid", params={"color": S.rgb_hex((a, a, a))})]
                pix = S.composite(doc, 16).getpixel((3, 3))
                self.assertAlmostEqual(pix[0], S.blend_px(mode, a, b), delta=1, msg=f"{mode} {a} {b}")
                self.assertEqual(pix[3], 255)
        # opacity: 50% normal white over black
        doc = S.new_doc("o", 16)
        doc["layers"] = [S.new_layer("solid", params={"color": "#ffffff"}, opacity=0.5),
                         S.new_layer("solid", params={"color": "#000000"})]
        self.assertAlmostEqual(S.composite(doc, 16).getpixel((0, 0))[0], 128, delta=1)
        # a blend layer over nothing is just the layer
        doc["layers"] = [S.new_layer("solid", params={"color": "#808080"}, blend="multiply")]
        self.assertEqual(S.composite(doc, 16).getpixel((0, 0))[:3], (128, 128, 128))

    def test_masks_transform_text_image(self):
        S, Image = self.S, self.Image
        mesh = S.parse_obj(self.obj)
        isl = S.islands_mask(mesh, 64, 64)
        doc = S.new_doc("m", 64)
        doc["layers"] = [S.new_layer("solid", params={"color": "#ff0000"}, mask={"type": "uv", "feather": 0}),
                         S.new_layer("solid", params={"color": "#000000"})]
        img = S.composite(doc, 64, islands=isl)
        self.assertEqual(img.getpixel((10, 50))[:3], (255, 0, 0))
        self.assertEqual(img.getpixel((10, 10))[:3], (0, 0, 0))
        doc["layers"][0]["mask"] = {"type": "rect", "rect": [0.5, 0.0, 1.0, 1.0], "feather": 0}
        img = S.composite(doc, 64)
        self.assertEqual(img.getpixel((60, 5))[:3], (255, 0, 0))
        self.assertEqual(img.getpixel((5, 5))[:3], (0, 0, 0))
        # text renders something; transform offset moves it
        t = S.new_layer("text", params={"text": "HI", "size": 0.3})
        a = S.render_layer(t, 128, 128).getchannel("A").getbbox()
        t["transform"]["x"] = 0.25
        b = S.render_layer(t, 128, 128).getchannel("A").getbbox()
        self.assertIsNotNone(a)
        self.assertAlmostEqual(b[0] - a[0], 32, delta=2)
        # imported image is copied into the project
        art = os.path.join(self.tmp, "art.png")
        Image.new("RGB", (10, 10), (0, 255, 0)).save(art)
        folder = S.project_dir("m")
        lay = S.import_image(doc, folder, art)
        self.assertTrue(os.path.exists(os.path.join(folder, lay["params"]["path"])))
        self.assertEqual(S.render_layer(lay, 32, 32, folder).getpixel((5, 5)), (0, 255, 0, 255))
        # gradient: c1 on the left, c2 on the right
        g = S.new_layer("gradient", params={"c1": "#000000", "c2": "#ffffff"})
        gi = S.render_layer(g, 64, 64)
        self.assertLess(gi.getpixel((2, 32))[0], 30)
        self.assertGreater(gi.getpixel((61, 32))[0], 225)
        # rotated pattern keeps full coverage
        p = S.new_layer("pattern", params={"pattern": "hex"}, transform={"x": 0.1, "y": 0, "scale": 1.5, "rot": 30})
        self.assertEqual(S.render_layer(p, 64, 64).getchannel("A").getextrema(), (255, 255))

    # ---------------------------------------------------------------- export
    def _doc_with_targets(self):
        S = self.S
        doc = S.new_doc("expo", 64)
        doc["obj_path"] = self.obj
        doc["layers"] = [S.new_layer("solid", name="metal", target="material", params={"color": "#ffffff"},
                                     mask={"type": "rect", "rect": [0, 0, 0.5, 1], "feather": 0}),
                         S.new_layer("gradient", target="height"),
                         S.new_layer("solid", target="roughness", params={"color": "#404040"}),
                         S.new_layer("pattern", params={"pattern": "camo", "seed": 3}),
                         S.new_layer("solid", params={"color": "#ff0000"})]
        return doc

    def test_tga_header_size_orientation(self):
        S, Image = self.S, self.Image
        doc = S.new_doc("orient", 32)
        doc["layers"] = [S.new_layer("solid", params={"color": "#00ff00"},
                                     mask={"type": "rect", "rect": [0, 0, 0.25, 0.25], "feather": 0}),
                         S.new_layer("solid", params={"color": "#0000ff"})]
        folder = S.save_project(doc)
        res = S.export(doc, folder, "custom")
        p = [f for f in res["files"] if f.endswith("_basecolor.tga")][0]
        hd = S.tga_header(p)
        self.assertEqual((hd["type"], hd["width"], hd["height"], hd["bpp"]), (2, 32, 32, 24))
        self.assertFalse(hd["top_left"])  # bottom-left origin (classic) ...
        with Image.open(p) as im:  # ... and still reads back the right way up
            self.assertEqual(im.size, (32, 32))
            self.assertEqual(im.convert("RGB").getpixel((1, 1)), (0, 255, 0))
            self.assertEqual(im.convert("RGB").getpixel((1, 30)), (0, 0, 255))
        with open(p, "rb") as f:  # raw: first stored row is the image's BOTTOM row (blue), BGR order
            raw = f.read()
        self.assertEqual(raw[18:21], bytes((255, 0, 0)))
        # with durability (wear) layers the base color becomes 32-bit with alpha
        doc["layers"].insert(0, S.new_layer("solid", target="wear", params={"color": "#606060"}))
        res = S.export(doc, folder, "custom")
        p = [f for f in res["files"] if f.endswith("_basecolor.tga")][0]
        self.assertEqual(S.tga_header(p)["bpp"], 32)
        self.assertEqual(S.tga_header(p)["alpha_bits"], 8)
        with Image.open(p) as im:
            self.assertEqual(im.mode, "RGBA")
            self.assertEqual(im.getpixel((20, 20))[3], 0x60)
        self.assertRaises(ValueError, S.export, doc, folder, "custom", 100)  # not a power of two

    def test_finish_style_texture_sets(self):
        S, Image = self.S, self.Image
        doc = self._doc_with_targets()
        folder = S.save_project(doc)
        sets = {}
        for st in S.STYLES:
            res = S.export(doc, folder, st)
            sets[st] = sorted(os.path.basename(f).split(f"_v{res['version']:03d}_")[1] for f in res["files"])
            for f in res["files"]:
                with Image.open(f) as im:
                    self.assertEqual(im.size, (64, 64))
            self.assertTrue(os.path.exists(res["sheet"]))
        self.assertEqual(sets["custom"], ["basecolor.tga", "normal.tga", "roughness.tga"])
        self.assertEqual(sets["gunsmith"], ["basecolor.tga", "material_mask.tga", "normal.tga", "roughness.tga"])
        self.assertEqual(sets["patina"], ["basecolor.tga", "normal.tga", "patina_mask.tga", "roughness.tga"])
        self.assertEqual(sets["hydrographic"], ["normal.tga", "pattern.tga", "roughness.tga"])
        self.assertEqual(sets["anodized_multi"], ["normal.tga", "pattern.tga", "pbn_mask.tga", "roughness.tga"])
        # gunsmith material mask: white on the left (rect mask), black on the right
        out = os.path.join(folder, "export")
        mm = [f for f in os.listdir(out) if f.endswith("material_mask.tga")][0]
        with Image.open(os.path.join(out, mm)) as im:
            self.assertEqual(im.convert("L").getpixel((5, 5)), 255)
            self.assertEqual(im.convert("L").getpixel((60, 5)), 0)
        # exports never overwrite
        r1 = S.export(doc, folder, "custom")
        r2 = S.export(doc, folder, "custom")
        self.assertEqual(r2["version"], r1["version"] + 1)
        self.assertTrue(all(os.path.exists(f) for f in r1["files"] + r2["files"]))

    def test_pattern_slots_encoding(self):
        S, Image = self.S, self.Image
        pal = ["#000000", "#ff0000", "#00ff00", "#0000ff"]
        img = Image.new("RGB", (4, 1))
        for i, c in enumerate([(10, 10, 10), (240, 20, 20), (20, 230, 20), (20, 20, 250)]):
            img.putpixel((i, 0), c)
        slots = S.quantize_slots(img, pal)
        self.assertEqual(list(px(slots)), [0, 1, 2, 3])
        rgb = S.pattern_texture(slots, "rgb")
        self.assertEqual(list(px(rgb)), [(0, 0, 0), (255, 0, 0), (0, 255, 0), (0, 0, 255)])
        g4 = S.pattern_texture(slots, "gray4")
        self.assertEqual([p[0] for p in px(g4)], [0, 85, 170, 255])
        self.assertEqual(S.slot_preview(slots, pal).getpixel((2, 0)), (0, 255, 0))

    def test_normal_map(self):
        S, Image = self.S, self.Image
        flat = S.normal_from_height(Image.new("L", (16, 16), 128))
        self.assertEqual(flat.getpixel((8, 8)), (128, 128, 255))
        ramp = Image.linear_gradient("L").rotate(90).resize((64, 64))  # height rises to the right
        n = S.normal_from_height(ramp, 4.0)
        r, g, b = n.getpixel((32, 32))
        self.assertLess(r, 120)              # normal tilts left (away from the rise)
        self.assertAlmostEqual(g, 128, delta=3)
        self.assertLess(b, 255)

    def test_wear_preview_monotonic(self):
        S, Image = self.S, self.Image
        mesh = S.parse_obj(self.obj)
        isl = S.islands_mask(mesh, 128, 128)
        doc = S.new_doc("w", 128)
        color = Image.new("RGB", (128, 128), (255, 0, 0))
        worn_frac = []
        for _, f in S.WEAR_SAMPLES:
            out = S.wear_preview(color, f, doc, isl)
            self.assertEqual(out.size, (128, 128))
            red = sum(1 for p in px(out) if p[0] > 150 and p[1] < 80)
            worn_frac.append(1 - red / (128 * 128))
        self.assertEqual(worn_frac, sorted(worn_frac))
        self.assertLess(worn_frac[0], 0.12)
        self.assertGreater(worn_frac[-1], worn_frac[0] + 0.2)
        self.assertEqual(S.wear_preview(color, 0.0, doc).tobytes(), color.tobytes())
        self.assertEqual(S.wear_name(0.03), "Factory New")
        self.assertEqual(S.wear_name(0.5), "Battle-Scarred")
        # gunsmith: white (metal) areas don't scratch
        doc["style"] = "gunsmith"
        metal = Image.new("L", (128, 128), 255)
        out = S.wear_preview(color, 0.75, doc, isl, metal)
        self.assertTrue(all(p[0] > p[1] for p in px(out)))

    def test_history_undo_redo(self):
        S = self.S
        doc = S.new_doc("h", 64)
        h = S.History()
        h.push(doc)
        doc["layers"].insert(0, S.new_layer("pattern"))
        h.push(doc, key="op")
        doc["layers"][0]["opacity"] = 0.5
        self.assertFalse(h.push(doc, key="op"))  # same slider drag -> coalesced
        doc["layers"][0]["opacity"] = 0.3
        prev = h.undo(doc)
        self.assertEqual(len(prev["layers"]), 2)
        self.assertEqual(prev["layers"][0]["opacity"], 1.0)
        first = h.undo(prev)
        self.assertEqual(len(first["layers"]), 1)
        self.assertIsNone(h.undo(first))
        again = h.redo(first)
        self.assertEqual(len(again["layers"]), 2)
        latest = h.redo(again)
        self.assertEqual(latest["layers"][0]["opacity"], 0.3)
        self.assertIsNone(h.redo(latest))

    def test_project_roundtrip(self):
        S = self.S
        doc = S.new_doc("round trip!", 1024)
        self.assertEqual(doc["name"], "round_trip")
        folder = S.save_project(doc)
        back, f2 = S.load_project("round_trip")
        self.assertEqual(back["layers"], doc["layers"])
        self.assertEqual(os.path.normpath(f2), os.path.normpath(folder))
        self.assertIn("round_trip", [n for n, _, _ in S.list_projects()])

    # ---------------------------------------------------------------- /skin
    def test_skin_commands(self):
        S = self.S
        self.assertEqual(S.COMMANDS["skin"]["group"], "Media")
        r = S.run("skin", "help")
        self.assertIn("Workshop", r["text"])
        self.assertFalse(r["needs_confirm"])
        self.assertIn("No skin projects", S.run("skin", "list")["text"])
        r = S.run("skin", "new rifle 1024")
        self.assertIn("Created", r["text"])
        self.assertTrue(os.path.exists(os.path.join(S.project_dir("rifle"), "project.json")))
        self.assertIn("already exists", S.run("skin", "new rifle")["text"])
        self.assertIn("1024, 2048 or 4096", S.run("skin", "new other 999")["text"])
        r = S.run("skin", "camo jungle 42")
        self.assertIn("seed 42", r["text"])
        doc, _ = S.load_project("jungle")
        self.assertEqual(doc["layers"][0]["params"]["seed"], 42)
        S.run("skin", "camo jungle 43")
        doc, _ = S.load_project("jungle")
        self.assertEqual(len(doc["layers"]), 3)
        self.assertIn("jungle", S.run("skin", "list")["text"])
        doc["size"] = 128
        S.save_project(doc)
        r = S.run("skin", "export jungle gunsmith")
        self.assertIn("material_mask.tga", r["text"])
        self.assertIn("_sheet.png", r["text"])
        self.assertIn("Unknown style", S.run("skin", "export jungle nope")["text"])
        self.assertIn("No project", S.run("skin", "export ghost")["text"])
        self.assertIn("Unknown command", S.run("nope", "")["text"])

    def test_settings_and_file_names(self):
        S = self.S
        st = S.load_settings()
        self.assertEqual(st, S.SETTINGS_DEFAULTS)
        saved = S.save_settings({"default_size": 1024, "padding": 99, "ui_scale": 3, "accent": "nope",
                                 "preview_quality": "Low", "autosave_s": "x", "name_pattern": "{name}/{style}.tga",
                                 "export_dir": os.path.join(self.tmp, "out")})
        self.assertEqual(saved["default_size"], 1024)
        self.assertEqual(saved["padding"], 64)          # clamped
        self.assertEqual(saved["ui_scale"], 1.6)        # clamped
        self.assertEqual(saved["accent"], S.SETTINGS_DEFAULTS["accent"])  # invalid -> default
        self.assertEqual(saved["autosave_s"], S.SETTINGS_DEFAULTS["autosave_s"])
        self.assertEqual(saved["name_pattern"], "{name}_{style}_{map}")  # no slashes, {map} required
        self.assertEqual(S.load_settings(), saved)
        doc = {"name": "ak", "style": "gunsmith", "size": 2048}
        self.assertEqual(S.file_name("{name}_{style}_{map}.tga", doc, "basecolor", 1, ".tga"), "ak_gunsmith_basecolor.tga")
        self.assertEqual(S.file_name("{name}_{style}_{map}", doc, "basecolor", 2, ".tga"), "ak_gunsmith_basecolor_v002.tga")
        self.assertEqual(S.file_name("{size}_{map}_{ver}", doc, "normal", 3, ".tga"), "2048_normal_003.tga")
        self.assertNotIn("/", S.file_name("../../{map}", doc, "x", 1, ".tga"))
        # export honours the export folder + pattern and never overwrites
        self.assertIn("Created", S.run("skin", "new pat")["text"])
        d, folder = S.load_project("pat")
        self.assertEqual(d["size"], 1024)               # default size from settings
        d["size"] = 32
        r1 = S.export(d, folder, "gunsmith")
        r2 = S.export(d, folder, "gunsmith")
        self.assertEqual(r1["folder"], os.path.join(self.tmp, "out", "pat"))
        self.assertEqual(sorted(os.path.basename(f) for f in r1["files"]),
                         ["pat_gunsmith_basecolor.tga", "pat_gunsmith_material_mask.tga"])
        self.assertTrue(all(f.endswith("_v002.tga") for f in r2["files"]))
        self.assertTrue(r2["sheet"].endswith("pat_gunsmith_sheet_v002.png"))

    def test_no_emoji_in_ui_text(self):
        import re
        for mod in ("skins.py", "skinstudio.py"):
            with open(os.path.join(ROOT, "kaiyou", mod), encoding="utf-8") as f:
                src = f.read()
            bad = re.findall(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]", src)
            self.assertEqual(bad, [], f"emoji/pictographs in kaiyou/{mod}: {bad}")

    def test_render_3d(self):
        S = self.S
        if S.np is None:
            self.skipTest("numpy not installed")
        from PIL import Image
        mesh = S.parse_obj(self.obj)
        m3 = S.prepare_mesh3d(mesh)
        self.assertEqual(m3["normals"].shape, (len(mesh["tris"]), 3))
        tex = Image.new("RGB", (64, 64), (255, 0, 0))
        img = S.render_3d(m3, tex, yaw=0.0, pitch=0.0, w=120, h=90)
        self.assertEqual(img.size, (120, 90))
        reds = sum(1 for p in px(img) if p[0] > 80 and p[1] < 40)
        self.assertGreater(reds, 500)
        self.assertEqual(img.getpixel((0, 0)), (20, 21, 25))
        cached_texture = S.np.asarray(tex, dtype=S.np.float32)
        cached = S.render_3d(m3, cached_texture, yaw=0.0, pitch=0.0, w=120, h=90)
        self.assertEqual(cached.tobytes(), img.tobytes())


# -------------------------------------------------------------------- window smoke test (Tk + xvfb)
def _pump(win, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        win.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def _shot(root, top, name):
    _pump(root, lambda: False, 0.5)
    os.makedirs(SHOTS, exist_ok=True)
    out = os.path.join(SHOTS, name)
    if shutil.which("import"):
        top.update_idletasks()
        x, y, w, h = top.winfo_rootx(), top.winfo_rooty(), top.winfo_width(), top.winfo_height()
        subprocess.run(["import", "-window", "root", "-crop", f"{w}x{h}+{x}+{y}", out], check=False, timeout=20)
    return out


def run_window_test(shots=True):
    import tkinter as tk
    tmp = tempfile.mkdtemp()
    os.environ["KAIYOU_HOME"] = tmp
    from kaiyou import skins, skinstudio
    obj = write_obj(tmp)
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *a: errors.append(repr(a[1]))
    # opening before the window is mapped must not raise (regression: "box offset can't be negative")
    st = skinstudio.SkinStudio.show(root)
    st.win.geometry("1280x800+0+0")
    assert _pump(root, lambda: st.rendered_once and st.idle(), 15), "no first render"
    assert st.tex is not None and not errors, errors
    if shots:
        _shot(root, st.win, "skinstudio_open.png")
    st.new_project("smoke", 1024)
    assert _pump(root, lambda: st.idle(), 15)
    st.add_layer("pattern", pattern="camo")
    st.add_layer("pattern", pattern="hex")
    st.set_prop("opacity", 0.6)
    st.set_prop("blend", "overlay")
    st.add_layer("text")
    assert len(st.doc["layers"]) == 4
    st.undo()
    assert len(st.doc["layers"]) == 3
    st.redo()
    assert len(st.doc["layers"]) == 4
    # dragging renders a half-resolution draft, letting go renders full preview resolution
    st.select(1)
    st._grab()
    st.set_prop("transform.rot", 20.0)
    assert _pump(root, lambda: st.last_quality and st.last_quality.startswith("draft"), 10), st.last_quality
    st._let_go()
    assert _pump(root, lambda: st.idle() and st.last_quality == "1024 px", 10), st.last_quality
    # the custom slider widget drives the property
    sliders = [w for w in st.props.winfo_children() for w in w.winfo_children() if isinstance(w, skinstudio.Slider)]
    assert sliders, "no sliders in the properties panel"
    sliders[0].set(0.25, notify=True)
    assert abs(st.layer()["opacity"] - 0.25) < 1e-6
    st.load_obj(obj)
    assert _pump(root, lambda: st.mesh is not None, 10), "obj not loaded"
    st.uv_var.set(True)
    st.redraw()
    st.select(2)  # camo layer -> clip to UV islands
    st.set_mask("uv")
    assert _pump(root, lambda: st.idle(), 15)
    if shots:
        _shot(root, st.win, "skinstudio_main.png")
    st.wear_var.set(0.6)
    st.on_wear()
    assert _pump(root, lambda: st.idle(), 15)
    if shots:
        _shot(root, st.win, "skinstudio_wear.png")
    st.wear_var.set(0.0)
    st.on_wear()
    st.style_var.set("gunsmith")
    st.on_style()
    st.export()
    assert _pump(root, lambda: st.last_export is not None, 30), "export did not finish"
    files = st.last_export["files"]
    assert any(f.endswith("_material_mask.tga") for f in files), files
    assert all(os.path.exists(f) for f in files)
    if shots:
        _shot(root, st.win, "skinstudio_export.png")
    if st.has3d:
        st.show_tab("3d")
        st.orbit(40, 10)
        assert _pump(root, lambda: st.frame3d_count > 0, 10), "3D view did not render"
        if shots:
            _shot(root, st.win, "skinstudio_3d.png")
        st.show_tab("2d")
    st.show_guide()
    _pump(root, lambda: False, 0.3)
    if shots and st._guide is not None:
        _shot(root, st._guide, "skinstudio_guide.png")
    st._guide.destroy()
    g = st.open_settings()
    _pump(root, lambda: False, 0.3)
    if shots:
        _shot(root, g, "skinstudio_settings.png")
    st2 = st.apply_settings({"preview_quality": "Low", "accent": "#3d9cff", "ui_scale": 1.15,
                             "name_pattern": "{name}_{map}"})
    assert st2 is not st and skinstudio.SkinStudio._open is st2
    assert skins.load_settings()["accent"] == "#3d9cff"
    assert st2.doc["name"] == "smoke" and st2.preview_size() == 512
    st2.win.geometry("1280x800+0+0")
    assert _pump(root, lambda: st2.rendered_once and st2.idle() and st2.mesh is not None, 15)
    if shots:
        _shot(root, st2.win, "skinstudio_scaled.png")
    st2.apply_settings(dict(skins.SETTINGS_DEFAULTS))
    st3 = skinstudio.SkinStudio._open
    st3.win.geometry("1000x660")
    assert _pump(root, lambda: st3.rendered_once and st3.idle(), 15)
    if shots:
        _shot(root, st3.win, "skinstudio_small.png")
    st3.close()
    _pump(root, lambda: False, 0.3)
    root.destroy()
    shutil.rmtree(tmp, ignore_errors=True)
    assert not errors, errors
    assert not skinstudio.SkinStudio._open
    return True


def _drop_timers(root):
    """A crashed process has no timers left. Here the interpreter lives on, and a leftover timer can fire another
    handler, because tkinter names handlers by memory address and Python reuses addresses."""
    for job in root.tk.splitlist(root.tk.call("after", "info")):
        root.tk.call("after", "cancel", job)  # only the timer: the window deletes its own handlers


def run_recovery_window_test():
    """Crash recovery through the real window: unsaved edits come back after an unexpected close, a bad journal
    entry is skipped and reported, a clean close leaves nothing to recover, declining discards the journal."""
    import tkinter as tk
    tmp = tempfile.mkdtemp()
    os.environ["KAIYOU_HOME"] = tmp
    from kaiyou import editlog, skins, skinstudio
    root = tk.Tk()
    root.withdraw()
    errors = []
    root.report_callback_exception = lambda *a: errors.append(repr(a[1]))
    st = skinstudio.SkinStudio.show(root)
    assert _pump(root, lambda: st.rendered_once and st.idle(), 15)
    st.new_project("crashy", 1024)
    assert _pump(root, lambda: st.idle(), 15)
    st.settings["autosave_s"] = 0  # no autosave: everything after this lives only in the journal
    folder = st.folder
    st._pj_save()
    time.sleep(0.05)
    st.add_layer("pattern", pattern="camo")
    st.add_layer("text")
    st.set_prop("opacity", 0.4)
    n_layers = len(st.doc["layers"])
    ids = [l["id"] for l in st.doc["layers"]]
    on_disk, _ = skins.load_project(folder)
    assert len(on_disk["layers"]) == 1 and n_layers == 3  # the snapshot still has only the base layer
    st.pj.j.sync()
    # crash: drop the window without the clean-close save, and poison one journal line
    st.pj.j._f.flush()
    with open(skins.journal_path(folder), "a", encoding="utf-8") as f:
        f.write(json.dumps({"n": 99, "t": time.time(), "op": "order", "ids": ["bogus"]}) + "\n")
    st._save_job = None
    st.pj.close()  # Process exit releases the file handle but keeps unsaved journal entries.
    st.pj = None
    st._alive = False
    _drop_timers(root)
    st.win.destroy()
    _pump(root, lambda: False, 0.2)
    skinstudio.SkinStudio._open = None
    asked = []
    orig = skinstudio.SkinStudio._ask_recover
    skinstudio.SkinStudio._ask_recover = lambda self, found: (asked.append(found), True)[1]
    try:
        st2 = skinstudio.SkinStudio.show(root, folder)
        assert _pump(root, lambda: st2.doc is not None, 10)
        assert asked and asked[0] >= 4
        assert [l["id"] for l in st2.doc["layers"]] == ids
        assert abs(st2.doc["layers"][0]["opacity"] - 0.4) < 1e-9
        assert "Skipped 1 step" in st2.status.cget("text") and "step 99" in st2.status.cget("text")
        # recovered state was written as the new snapshot and the journal compacted
        on_disk, _ = skins.load_project(folder)
        assert len(on_disk["layers"]) == 3
        assert skins.recover_project(folder) is None
        st2.close()
        _pump(root, lambda: False, 0.2)
        skinstudio.SkinStudio._open = None
        # clean close: reopening asks nothing
        asked.clear()
        st3 = skinstudio.SkinStudio.show(root, folder)
        assert _pump(root, lambda: st3.doc is not None, 10) and not asked
        # decline: edits are dropped and the journal discarded so the question is not asked again
        st3.settings["autosave_s"] = 0
        st3.add_layer("gradient")
        st3.pj.j._f.flush()
        st3._save_job = None
        st3.pj.close()  # Release the Windows file lock without saving the project.
        st3.pj = None
        st3._alive = False
        _drop_timers(root)
        st3.win.destroy()
        skinstudio.SkinStudio._open = None
        skinstudio.SkinStudio._ask_recover = lambda self, found: (asked.append(found), False)[1]
        st4 = skinstudio.SkinStudio.show(root, folder)
        assert _pump(root, lambda: st4.doc is not None, 10) and asked
        assert len(st4.doc["layers"]) == 3 and skins.recover_project(folder) is None
        st4.close()
    finally:
        skinstudio.SkinStudio._ask_recover = orig
    _pump(root, lambda: False, 0.3)
    root.destroy()
    shutil.rmtree(tmp, ignore_errors=True)
    assert not errors, errors
    return True


def test_window_crash_recovery():
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display (run under xvfb-run)")
    from tk_test import tk_available
    if not tk_available():
        import pytest
        pytest.skip("tkinter cannot start a window in this Python (missing Tk data files or no display)")
    try:
        from PIL import ImageTk  # noqa: F401
    except ImportError:
        import pytest
        pytest.skip("Pillow ImageTk not available in this Python")
    assert run_recovery_window_test()


def test_window():
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display (run under xvfb-run)")
    from tk_test import tk_available
    if not tk_available():
        import pytest
        pytest.skip("tkinter cannot start a window in this Python (missing Tk data files or no display)")
    try:
        from PIL import ImageTk  # noqa: F401
    except ImportError:
        import pytest
        pytest.skip("Pillow ImageTk not available in this Python")
    assert run_window_test(shots=False)


if __name__ == "__main__":
    ok = run_window_test(shots=True)
    print("Skin Studio window test passed" if ok else "FAILED")
    print("screens:", sorted(f for f in os.listdir(SHOTS) if f.startswith("skinstudio")))


def test_material_generator_kinds_and_layers(tmp_path):
    from kaiyou import skins
    from kaiyou import finish_library as fl
    for kind in fl.GENERATOR:
        m = fl.generate_material(kind, 64, seed=2)
        assert m["color"].size == (64, 64) and m["roughness"].mode == "L"
    pearl = fl.generate_material("pearlescent", 64)
    assert pearl["pearl"].getextrema() == (255, 255) and pearl["pearl_scale"] > 0
    chrome = fl.generate_material("chrome", 64)
    assert chrome["material"].getextrema() == (255, 255) and chrome["roughness"].getextrema()[1] < 40
    doc = skins.new_doc("gen", 1024)
    layers = fl.apply_generated(doc, str(tmp_path), "iridescent", seed=5)
    targets = {l["target"] for l in layers}
    assert {"color", "roughness", "material", "pearl"} <= targets and doc["pearl_scale"] > 0
    assert skins.has_target(doc, "pearl")
    res = skins.run("skin", "material")
    assert "Usage" in res["text"] and "chrome" in res["text"]


def test_render_3d_material_shading(tmp_path):
    from kaiyou import skins
    import pytest
    if skins.np is None:
        pytest.skip("numpy not installed")
    np = skins.np
    from PIL import Image
    m3 = skins.prepare_mesh3d(skins.parse_obj(write_obj(str(tmp_path))))
    tex = np.full((32, 32, 3), 120.0, dtype=np.float32)
    plain = skins.render_3d(m3, tex, 0.0, 0.0, 120, 90)
    matte = np.stack([np.full((16, 16), v, dtype=np.float32) for v in (255, 0, 0)], axis=2)
    glossy_metal = np.stack([np.full((16, 16), v, dtype=np.float32) for v in (0, 255, 0)], axis=2)
    a = np.asarray(skins.render_3d(m3, tex, 0.0, 0.0, 120, 90, maps=matte), dtype=np.int32)
    b = np.asarray(skins.render_3d(m3, tex, 0.0, 0.0, 120, 90, maps=glossy_metal), dtype=np.int32)
    assert a.shape == b.shape == np.asarray(plain).shape
    assert (a != b).any()  # the material changes the look
    tint = np.stack([np.full((16, 16), v, dtype=np.float32) for v in (40, 0, 255)], axis=2)
    colored = np.zeros((32, 32, 3), dtype=np.float32)
    colored[..., 0] = 200.0
    p0 = np.asarray(skins.render_3d(m3, colored, 0.5, 0.4, 120, 90, maps=tint, pearl_scale=0.0))
    p1 = np.asarray(skins.render_3d(m3, colored, 0.5, 0.4, 120, 90, maps=tint, pearl_scale=6.0))
    assert (p0 != p1).any()  # pearlescent scale shifts hue with the view angle
    maps = skins.surface_maps(skins.new_doc("m", 1024), 32)
    assert maps.shape == (32, 32, 3) and float(maps[0, 0, 0]) == 128.0


def test_prepare_mesh3d_builds_smooth_vertex_normals(tmp_path):
    from kaiyou import skins
    import pytest
    if skins.np is None:
        pytest.skip("numpy not installed")
    m3 = skins.prepare_mesh3d(skins.parse_obj(write_obj(str(tmp_path))))
    assert m3["vnormals"].shape == m3["V"].shape  # one smooth normal per vertex
    lengths = skins.np.linalg.norm(m3["vnormals"], axis=1)
    assert (lengths > 0.99).all() and (lengths < 1.01).all()


def test_obj_import_remembers_recent_files_and_settings_keep_them(tmp_path, monkeypatch):
    from kaiyou import skins, skinstudio
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    saved = {}
    monkeypatch.setattr(skins, "load_settings", lambda: dict(saved, recent_objs=list(saved.get("recent_objs", []))))
    monkeypatch.setattr(skins, "save_settings", lambda s: saved.update(s))
    st = skins.clean_settings({"recent_objs": ["C:/a.obj", "C:/b.obj"]})
    assert st["recent_objs"] == ["C:/a.obj", "C:/b.obj"]
    saved["recent_objs"] = ["C:/a.obj", "C:/b.obj"]
    # the studio helper is what the Import button uses; it should order newest first and avoid duplicates
    obj = skinstudio.SkinStudio.__dict__["_obj_recent"]
    remember = skinstudio.SkinStudio.__dict__["_remember_obj"]
    class Dummy:
        pass
    d = Dummy()
    d._obj_recent = lambda: obj(d)
    d._remember_obj = lambda p: remember(d, p)
    assert d._obj_recent() == ["C:/a.obj", "C:/b.obj"]
    d._remember_obj("C:/b.obj")
    assert d._obj_recent()[0] == "C:/b.obj" and d._obj_recent().count("C:/b.obj") == 1


def test_mesh_without_uvs_is_flagged(tmp_path):
    from kaiyou import skins
    import pytest
    if skins.np is None:
        pytest.skip("numpy not installed")
    no_uv = "o nuv\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
    p = tmp_path / "nouv.obj"
    p.write_text(no_uv, encoding="utf-8")
    mesh = skins.parse_obj(str(p))
    assert all(t[3] < 0 for t in mesh["tris"])
    m3 = skins.prepare_mesh3d(mesh)
    assert m3["has_uv"].sum() == 0


def test_export_retry_after_startup_and_render_failure(tmp_path, monkeypatch):
    from unittest.mock import Mock
    import queue
    from kaiyou import skinstudio as studio

    app = object.__new__(studio.SkinStudio)
    app._exporting = app._mesh_loading = False
    app.doc = {"style": next(iter(studio.sk.STYLES)), "size": 64, "name": "edited"}
    app.settings, app.mesh, app.folder = {}, None, str(tmp_path)
    app.q, app._status = queue.Queue(), Mock()
    app.save = Mock(side_effect=[OSError("save failure"), None, None, None])
    previous = tmp_path / "previous.tga"
    previous.write_bytes(b"prior export")
    monkeypatch.setattr(studio.diskcache, "default", lambda: None)
    monkeypatch.setattr(studio.learn, "note", Mock())
    render = Mock(side_effect=[RuntimeError("frame failure"), {"version": 2}])
    monkeypatch.setattr(studio.sk, "export", render)
    thread = Mock()
    thread.start.side_effect = RuntimeError("thread unavailable")
    monkeypatch.setattr(studio.threading, "Thread", lambda target, daemon: thread)
    for message in ("save failure", "thread unavailable"):
        app.export()
        assert not app._exporting and message in app._status.call_args.args[0]
    monkeypatch.setattr(studio.threading, "Thread", lambda target, daemon: Mock(start=target))
    app.export()
    assert not app._exporting and "frame failure" in app.q.get_nowait()[1]
    app.export()
    assert app.q.get_nowait() == ("export", {"version": 2})
    assert previous.read_bytes() == b"prior export" and app.doc["name"] == "edited"
    assert render.call_args.args[0] is not app.doc


def test_seed_images_recover_and_deduplicate(monkeypatch):
    from unittest.mock import Mock
    from kaiyou import skinstudio as studio

    state = dict.fromkeys("base accent roughness metal pearl pearl_scale flake scale kind".split(), 1)
    generate = Mock(side_effect=[MemoryError(), OSError(), {"color": Mock()}])
    monkeypatch.setattr(studio.finish_library, "generate_material", generate)
    monkeypatch.setattr(studio.ImageTk, "PhotoImage", lambda img: "image")
    assert studio._seed_images(state, [1, 1]) == {}
    assert studio._seed_images(state, [2, 3]) == {3: "image"}
    assert generate.call_count == 3


def test_preview_crash_resends_scene_without_local_replay():
    from unittest.mock import Mock
    import pytest
    from kaiyou import skinstudio as studio

    client = studio._PreviewClient(Mock())
    client.client = Mock()
    client.local = Mock()
    scene = (object(), object(), {})
    req = {"scene": scene, "yaw": 0.5}
    client.client.request.side_effect = ["prior", RuntimeError("worker lost"), None, "recovered"]
    assert client.request(req) == "prior"
    with pytest.raises(RuntimeError, match="worker lost"):
        client.request(req)
    assert client.request(req) == "recovered"
    assert client.client.request.call_args.args[1]["scene"] is scene
    assert req["yaw"] == 0.5
    client.local.render.assert_not_called()
