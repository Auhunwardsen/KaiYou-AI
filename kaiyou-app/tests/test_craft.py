"""Craft Studio: verified install/update/rollback/remove against a fake GitHub release (no network)."""
import hashlib, io, json, os, sys, tempfile, unittest, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def make_zip(ver, evil=False):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        z.writestr(f"filmcraft-{ver}/filmcraft.exe", b"MZ fake exe " + ver.encode())
        z.writestr(f"filmcraft-{ver}/README.txt", "hi")
        if evil:
            z.writestr("../evil.txt", "zip slip")
    return b.getvalue()


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


class CraftTests(unittest.TestCase):
    def setUp(self):
        os.environ["KAIYOU_HOME"] = tempfile.mkdtemp()
        from kaiyou import craft
        self.craft = craft
        self.ver = "0.9.0"
        self.bad_sum = False
        self.evil = False

        def fake(req, timeout=20):
            url = req.full_url
            zname = f"filmcraft-{self.ver}-windows-x64-portable.zip"
            data = make_zip(self.ver, self.evil)
            if "api.github.com" in url:
                return Resp(json.dumps({"tag_name": "v" + self.ver, "html_url": "https://x", "assets": [
                    {"name": zname, "browser_download_url": "https://dl/" + zname, "size": len(data)},
                    {"name": "SHA256SUMS.txt", "browser_download_url": "https://dl/SHA256SUMS.txt", "size": 100}]}).encode())
            if url.endswith("SHA256SUMS.txt"):
                h = "0" * 64 if self.bad_sum else hashlib.sha256(data).hexdigest()
                return Resp(f"{h}  {zname}\n".encode())
            return Resp(data)
        craft._urlopen = fake

    def test_install_update_rollback_remove(self):
        c = self.craft
        prev = "".join(c.install("filmcraft", yes=False))
        self.assertIn("SHA256SUMS", prev)
        self.assertFalse(c.installed("filmcraft"))  # preview never installs
        out = "".join(c.install("filmcraft", yes=True))
        self.assertIn("verified", out)
        self.assertTrue(c.installed("filmcraft"))
        self.assertFalse(os.path.exists(os.path.join(c._root(), "filmcraft", "evil.txt")))  # zip-slip blocked
        self.assertTrue(c.find_exe(c.current_dir("filmcraft"), "filmcraft").endswith("filmcraft.exe"))
        self.ver = "1.0.0"
        "".join(c.install("filmcraft", yes=True))
        self.assertEqual(c._load()["apps"]["filmcraft"]["current"], "1.0.0")
        c.run("craft", "rollback filmcraft yes")
        self.assertEqual(c._load()["apps"]["filmcraft"]["current"], "0.9.0")
        from kaiyou import journal
        self.assertTrue(any("FilmCraft" in e["desc"] for e in journal.listing()))
        c.run("craft", "remove filmcraft yes")
        self.assertFalse(c.installed("filmcraft"))

    def test_hostile_zip_refused(self):
        self.evil = True
        with self.assertRaises(ValueError):
            "".join(self.craft.install("filmcraft", yes=True))
        self.assertFalse(self.craft.installed("filmcraft"))
        self.assertFalse(os.path.exists(os.path.join(self.craft._root(), "evil.txt")))
        self.assertFalse(os.path.exists(os.path.join(self.craft._root(), "filmcraft", "0.9.0.partial")))

    def test_bad_checksum_refused(self):
        self.bad_sum = True
        out = "".join(self.craft.install("filmcraft", yes=True))
        self.assertIn("mismatch", out)
        self.assertFalse(self.craft.installed("filmcraft"))

    def test_list_and_aliases(self):
        self.assertIn("FilmCraft", self.craft.run("craft", "")["text"])
        self.assertEqual(self.craft._app("video"), "filmcraft")


if __name__ == "__main__":
    unittest.main()
