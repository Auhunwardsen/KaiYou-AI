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


def test_packaged_tools_and_streamed_content(tmp_path):
    import shutil
    import subprocess
    import sys
    from zipfile import ZipFile

    source = Path(__file__).resolve().parents[1]
    root = tmp_path / "stage"
    for name in ("package.py", "README.md", "PROJECT.md", "FEATURES.md", "ROADMAP.md", "DECISIONS.md",
                 "CHANGELOG.md", "task_ledger.json", "docs/catalog.json", "AGENTS.md", "CLAUDE.md", "TODO.md", ".gitignore",
                 "LICENSE", "START HERE.md", "QUICK START.txt", "verify.py", "kaiyou-app/kaiyou/__init__.py",
                 ".audit/build_map.py", ".audit/update_manifest.py", "KaiYou Hub.bat",
                 "kaiyou-app/kaiyou/brain.py", "kaiyou-app/kaiyou/profiles.py", "kaiyou-app/kaiyou/live_center.py"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source / name, root / name)
    (root / "dev/evaluations").mkdir(parents=True)
    (root / "dev/evaluations/bench.rs").touch()
    runtime = tmp_path / "test-runtime/python"
    runtime.mkdir(parents=True)
    (runtime / "pythonw.exe").touch()
    data = b"a" * (2**21 + 7)
    (root / "kaiyou-app/sample.bin").write_bytes(data)
    for flags, prefix in [([], "KaiYou_Suite_Full/"), (["--portable"], "KaiYou/")]:
        subprocess.run([sys.executable, str(root / "package.py"), *flags], cwd=root, check=True)
        name = "*Portable.zip" if flags else "*Handoff.zip"
        with ZipFile(next(tmp_path.glob(name))) as archive:
            assert archive.read(prefix + "kaiyou-app/sample.bin") == data
            for doc in ("PROJECT.md", "FEATURES.md", "ROADMAP.md", "DECISIONS.md", "TODO.md",
                        "CHANGELOG.md", "task_ledger.json", "docs/catalog.json"):
                assert archive.read(prefix + doc) == (source / doc).read_bytes()
            assert prefix + "AGENTS.md" in archive.namelist()
            assert (prefix + "dev/evaluations/bench.rs" in archive.namelist()) == (not flags)
            assert (prefix + ".audit/build_map.py" in archive.namelist()) == (not flags)
            assert (prefix + "runtime/pythonw.exe" in archive.namelist()) == bool(flags)
    if shutil.which("git"):
        subprocess.run(["git", "init", "-q", str(root)], check=True)
        subprocess.run(["git", "-C", str(root), "add", "-A"], check=True)
        (root / "kaiyou-app/old-local-copy.py").write_text("old", encoding="utf-8")
        subprocess.run([sys.executable, str(root / "package.py")], cwd=root, check=True)
        with ZipFile(next(tmp_path.glob("*Handoff.zip"))) as archive:
            assert "KaiYou_Suite_Full/kaiyou-app/old-local-copy.py" not in archive.namelist()


def test_reject_mixed_or_legacy_candidates(tmp_path):
    import pytest
    from zipfile import ZipFile

    for extra in ("nova-ai/nova/brain.py", "copy/kaiyou-app/kaiyou/brain.py", "copy/KaiYou Hub.bat", None):
        with ZipFile(tmp_path / "suite.zip", "w") as archive:
            launcher = "kaiyou-app kaiyou.profiles kaiyou.live_center" if extra else "nova-ai nova.profiles"
            archive.writestr("KaiYou/KaiYou Hub.bat", launcher)
            for module in ("__init__", "brain", "profiles", "live_center"):
                archive.writestr(f"KaiYou/kaiyou-app/kaiyou/{module}.py", "")
            if extra:
                archive.writestr("KaiYou/" + extra, "")
            with pytest.raises(ValueError):
                verify.check_archive_layout(archive)


def test_reject_nested_workspaces_and_invalid_members(tmp_path):
    import pytest
    from zipfile import ZipFile

    for extra in ("dev/KaiYou-AI/file.py", "kaiyou-app/kaiyou-app/file.py",
                  "dev/test-runtime/python.exe", "docs/../outside.txt",
                  "docs/.git/config", "DOCS/guide.md", "docs/other.md"):
        path = tmp_path / "suite.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr("KaiYou/KaiYou Hub.bat", "kaiyou-app kaiyou.profiles kaiyou.live_center")
            for module in ("__init__", "brain", "profiles", "live_center"):
                archive.writestr(f"KaiYou/kaiyou-app/kaiyou/{module}.py", "")
            archive.writestr("KaiYou/docs/guide.md", "")
            archive.writestr("KaiYou/" + extra, "")
        if extra == "docs/other.md":
            # ZipFile normalizes backslashes when writing on Windows.
            path.write_bytes(path.read_bytes().replace(b"docs/other.md", b"docs" + bytes([92]) + b"other.md"))
        with ZipFile(path) as archive, pytest.raises(ValueError):
            verify.check_archive_layout(archive)


def test_packaging_refuses_embedded_git_checkout(tmp_path):
    import shutil
    import subprocess
    import sys

    source = Path(__file__).resolve().parents[1]
    root = tmp_path / "stage"
    root.mkdir()
    for name in ("package.py", "verify.py"):
        shutil.copyfile(source / name, root / name)
    init = root / "kaiyou-app/kaiyou/__init__.py"
    init.parent.mkdir(parents=True)
    init.write_text('__version__ = "1.0.0"\n', encoding="utf-8")
    nested = root / "dev/old-copy/.git"
    nested.mkdir(parents=True)
    result = subprocess.run([sys.executable, str(root / "package.py")], cwd=root,
                            capture_output=True, text=True)
    assert result.returncode != 0
    assert "Nested Git checkout" in result.stderr
    assert not list(tmp_path.glob("*.zip"))
