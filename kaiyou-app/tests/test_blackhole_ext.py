"""KaiYou's fixes for the Blackhole verification report: ZIP revert, ZIP media, tidy+restore, Blender trials,
update validation. Independent functional tests (not generated variations)."""
import hashlib, os, shutil, subprocess, sys, tempfile, unittest, zipfile
from unittest.mock import patch
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))


def home():
    h = tempfile.mkdtemp(prefix="kaiyou_bh_")
    os.environ["KAIYOU_HOME"] = h
    return h


class BlackholeExtensionTests(unittest.TestCase):
    def setUp(self):
        self.h = home()
        from kaiyou import absorb
        self.a = absorb
        absorb._engine()
        import genesis
        self._policy = genesis.policy
        genesis.policy = lambda info: {"experiment": True, "threads": 1, "network_enabled": False,
                                       "budget": 10 ** 9, "reason": "test"}
        os.makedirs(absorb.inbox(), exist_ok=True)

    def tearDown(self):
        import genesis
        genesis.policy = self._policy

    def test_zip_revert_to_earlier_version(self):
        import autonomous
        m = autonomous.KaiYouMemory(os.path.join(self.h, "m.hxm"), 10 ** 9)
        z = os.path.join(self.a.inbox(), "pack.zip")
        for text in ("A", "B", "A"):
            with zipfile.ZipFile(z, "w") as f:
                f.writestr(zipfile.ZipInfo("notes.txt", (2024, 1, 1, 0, 0, 0)), "version " + text)
            res = m.scan(self.a.inbox())
            self.assertFalse(any("error" in r for r in res), res)
        self.assertEqual(m.audit()["files"], 2)
        m.close()

    def test_zip_member_listing_uses_side_table_and_backfills_old_memory(self):
        import autonomous
        path = os.path.join(self.h, "z.hxm")
        m = autonomous.KaiYouMemory(path, 10 ** 9)
        z = os.path.join(self.a.inbox(), "pack.zip")
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("a.txt", "alpha")
            f.writestr("b.txt", "beta")
        self.assertFalse(any("error" in r for r in m.scan(self.a.inbox())))
        listed = [n.split(".zip/", 1)[1] for _, n in m.db.execute(self.a.ZIP_QUERY).fetchall()]
        self.assertEqual(sorted(listed), ["a.txt", "b.txt"])
        self.assertEqual(len(listed), len(m.db.execute(
            f"SELECT id FROM files WHERE {self.a.ZIP_MEMBERS}").fetchall()))
        # a memory made before the side table existed is filled in on the next open
        m.db.execute("DROP TABLE zip_members"); m.db.commit(); m.close()
        m = autonomous.KaiYouMemory(path, 10 ** 9)
        self.assertEqual(len(m.db.execute(self.a.ZIP_QUERY).fetchall()), 2)
        m.close()

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("tesseract"), "needs ffmpeg + tesseract")
    def test_media_inside_zip_is_analyzed(self):
        png = os.path.join(self.h, "label.png")
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=white:s=420x120", "-vf",
                        "drawtext=text='ZIPPED 808':fontsize=44:fontcolor=black:x=10:y=40", "-frames:v", "1", png], check=True)
        with zipfile.ZipFile(os.path.join(self.a.inbox(), "art.zip"), "w") as f:
            f.write(png, "cover/label.png")
        res = self.a._cycle_inproc(force=True)
        self.assertEqual(len([z for z in res["zip_media"] if isinstance(z, str)]), 1, res.get("zip_media"))
        out = self.a.run("recall", "zipped")["text"]
        self.assertIn("ZIPPED", out.upper())

    def test_tidy_verifies_then_moves_and_revert_restores(self):
        big = os.path.join(self.a.inbox(), "take1.wav")
        data = os.urandom(1024) * 1500  # 1.5 MB, compressible
        open(big, "wb").write(data)
        self.a._cycle_inproc(force=True)
        prev = self.a.run("absorb", "tidy")
        self.assertTrue(prev["needs_confirm"])
        self.assertTrue(os.path.exists(big))
        self.assertIn("Moved 1", self.a.run("absorb", "tidy yes")["text"])
        self.assertFalse(os.path.exists(big))
        out = self.a.run("absorb", "restore take1")["text"]
        restored = out.split("`")[1]
        self.assertEqual(hashlib.sha256(open(restored, "rb").read()).hexdigest(), hashlib.sha256(data).hexdigest())
        from kaiyou import journal
        journal.revert("last")
        self.assertTrue(os.path.exists(big))

    def test_blender_trials_promote_fastest_verified(self):
        fake = os.path.join(self.h, "fake_blender.py")
        with open(fake, "w") as f:
            f.write(r'''
import sys, struct, zlib, time
a = sys.argv
script = a[a.index("--python-expr") + 1]
if "dev = 'OPTIX'" in script: sys.exit(1)   # no OptiX device in this fake: trial must fail verification
if "dev = 'CUDA'" in script: time.sleep(0.6)
if "eng = 'BLENDER_EEVEE" in script: time.sleep(1.2)
out = a[a.index("-o") + 1].replace("####", "0001") + ".png"
raw = b"".join(b"\x00" + b"\xff\x00\x00" * 160 for _ in range(90))
def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
open(out, "wb").write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 160, 90, 8, 2, 0, 0, 0))
                      + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
''')
        run = subprocess.run

        def run_blender(command, **kwargs):
            return run([sys.executable, *command], **kwargs)

        g = self.a._open()
        try:
            g.info.setdefault("tools", {})["blender"] = {"path": fake, "version": "4.2.0"}
            with patch.object(subprocess, "run", side_effect=run_blender):
                res = self.a.blender_trials(g)
        finally:
            g.close()
        valid = {t["recipe"]: t["valid"] for t in res["trials"]}
        self.assertFalse(valid["cycles-optix"])
        self.assertTrue(valid["cycles-cpu"])
        best = self.a.best_blender_recipe()
        self.assertEqual(best["label"], "cycles-cpu")  # fastest verified wins


class UpdateValidationTests(unittest.TestCase):
    def test_validate_detects_broken_code(self):
        home()
        from kaiyou import evolve
        ok, why = evolve.validate_install()
        self.assertTrue(ok, why)
        bad = os.path.join(evolve.APP_ROOT, "kaiyou", "zz_broken_tmp.py")
        open(bad, "w").write("def oops(:\n")
        try:
            ok, why = evolve.validate_install()
            self.assertFalse(ok)
            self.assertIn("zz_broken_tmp", why)
        finally:
            os.remove(bad)


if __name__ == "__main__":
    unittest.main()
