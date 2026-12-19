import hashlib
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("kaiyou_verify", Path(__file__).resolve().parents[1] / "verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)


class VerifyTest(unittest.TestCase):
    def test_manifest_validation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = root / "SHA256SUMS.txt"
            self.assertTrue(verify.verify_manifest(root)[1])
            manifest.write_text("")
            self.assertTrue(verify.verify_manifest(root)[1])
            (root / "test.txt").write_bytes(b"good")
            row = hashlib.sha256(b"good").hexdigest() + "  test.txt\n"
            manifest.write_text(row)
            self.assertEqual(verify.verify_manifest(root), (1, []))
            manifest.write_text(row + row)
            self.assertIn("duplicate", verify.verify_manifest(root)[1][0])
            manifest.write_text(row.replace("test.txt", "../outside.txt"))
            self.assertIn("Invalid", verify.verify_manifest(root)[1][0])
            manifest.write_text("bad\n")
            self.assertIn("Malformed", verify.verify_manifest(root)[1][0])
            manifest.write_text(row)
            (root / "test.txt").write_bytes(b"changed")
            self.assertEqual(verify.verify_manifest(root)[1], ["test.txt"])
