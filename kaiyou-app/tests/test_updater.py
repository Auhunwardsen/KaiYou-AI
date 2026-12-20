"""Self-update: git clones (root above kaiyou-app/), ZIP installs from a release, checksums, zip-slip, rollback."""
import hashlib
import io
import json
import os
import shutil
import subprocess
import zipfile

import pytest

from kaiyou import updater

HAS_GIT = shutil.which("git") is not None


def _make_app(root, version="1.0.0", extra=None):
    kaiyou = os.path.join(root, "kaiyou")
    os.makedirs(kaiyou, exist_ok=True)
    with open(os.path.join(kaiyou, "__init__.py"), "w") as f:
        f.write(f'__version__ = "{version}"\n')
    with open(os.path.join(kaiyou, "commands.py"), "w") as f:
        f.write("X = 1\n")
    for name, body in (extra or {}).items():
        with open(os.path.join(kaiyou, name), "w") as f:
            f.write(body)
    return root


def _zip_of(folder, prefix="KaiYou-AI-abc/kaiyou-app/"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for base, _d, files in os.walk(folder):
            for f in files:
                p = os.path.join(base, f)
                z.write(p, prefix + os.path.relpath(p, folder).replace(os.sep, "/"))
    return buf.getvalue()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path / "home"))
    return tmp_path


def test_version_compare():
    assert updater.version_tuple("v1.10.0") > updater.version_tuple("1.9.9")
    assert updater.version_tuple("1.4") == updater.version_tuple("1.4.0")
    assert updater.version_tuple("garbage") == (0, 0, 0, 0)


def test_source_is_validated(monkeypatch):
    monkeypatch.setattr(updater, "_cfg_get", lambda k, d=None: "https://github.com/someone/fork.git")
    assert updater.source() == "someone/fork"
    monkeypatch.setattr(updater, "_cfg_get", lambda k, d=None: "../../etc; rm -rf")
    assert updater.source() == updater.DEFAULT_SOURCE


@pytest.mark.skipif(not HAS_GIT, reason="git not installed")
def test_git_root_found_above_app_folder(tmp_path):
    repo = tmp_path / "repo"
    app = repo / "kaiyou-app"
    _make_app(str(app))
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    assert updater.git_root(str(app)) == str(repo)
    assert updater.git_root(str(tmp_path)) is None


@pytest.mark.skipif(not HAS_GIT, reason="git not installed")
def test_git_status_and_pull(tmp_path, home):
    g = ["git", "-c", "user.name=t", "-c", "user.email=t@t"]
    origin = tmp_path / "origin"
    _make_app(str(origin / "kaiyou-app"))
    subprocess.run(["git", "init", "-q", "-b", "main", str(origin)], check=True)
    subprocess.run(g + ["-C", str(origin), "add", "-A"], check=True)
    subprocess.run(g + ["-C", str(origin), "commit", "-qm", "v1"], check=True)
    clone = tmp_path / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True)
    app = str(clone / "kaiyou-app")
    st = updater._git_status(str(clone), fetch=True)
    assert "up to date" in st["message"] and not st.get("ready")
    with open(origin / "kaiyou-app" / "kaiyou" / "commands.py", "w") as f:
        f.write("X = 2\n")
    subprocess.run(g + ["-C", str(origin), "commit", "-qam", "v2"], check=True)
    st = updater._git_status(str(clone), fetch=True)
    assert st["behind"] == 1 and st.get("ready")
    # local edits block the update instead of being overwritten
    with open(os.path.join(app, "kaiyou", "commands.py"), "w") as f:
        f.write("X = 'mine'\n")
    st2 = updater._git_status(str(clone), fetch=True)
    assert not st2.get("ready") and "local edits" in st2["message"]
    subprocess.run(["git", "-C", str(clone), "checkout", "--", "."], check=True)
    out = "".join(updater.apply(st, lambda r: (True, "OK"), root=app))
    assert "updated and self-tested" in out
    assert open(os.path.join(app, "kaiyou", "commands.py")).read() == "X = 2\n"
    # a failing self-test rolls back to the old commit
    with open(origin / "kaiyou-app" / "kaiyou" / "commands.py", "w") as f:
        f.write("X = 3\n")
    subprocess.run(g + ["-C", str(origin), "commit", "-qam", "v3"], check=True)
    st = updater._git_status(str(clone), fetch=True)
    out = "".join(updater.apply(st, lambda r: (False, "boom"), root=app))
    assert "Rolled back" in out
    assert open(os.path.join(app, "kaiyou", "commands.py")).read() == "X = 2\n"


def _fake_release(monkeypatch, payload, tag="v2.0.0", sha=None):
    monkeypatch.setattr(updater, "latest_release", lambda src=None: (tag, "https://example.invalid/u.zip", sha, ""))

    def download(url, dest):
        with open(dest, "wb") as f:
            f.write(payload)
        return len(payload)
    monkeypatch.setattr(updater, "_download", download)
    monkeypatch.setattr(updater, "git_root", lambda start=None: None)


def test_zip_update_installs_and_moves_old_files(tmp_path, home, monkeypatch):
    live = _make_app(str(tmp_path / "live"), "1.0.0", {"old_only.py": "Y = 1\n"})
    new = _make_app(str(tmp_path / "new"), "2.0.0", {"fresh.py": "Z = 1\n"})
    payload = _zip_of(new)
    _fake_release(monkeypatch, payload, sha=hashlib.sha256(payload).hexdigest())
    monkeypatch.setattr(updater, "__version__", "1.0.0")
    st = updater.status()
    assert st["kind"] == "zip" and st.get("ready")
    seen = []
    out = "".join(updater.apply(st, lambda r: (seen.append(r) or True, "OK"), root=live))
    assert "Checksum verified" in out and "updated to v2.0.0" in out
    assert os.path.isfile(os.path.join(live, "kaiyou", "fresh.py"))
    assert not os.path.exists(os.path.join(live, "kaiyou", "old_only.py"))  # moved aside, not deleted
    moved = [os.path.join(b, f) for b, _d, fs in os.walk(os.path.join(str(home / "home"), "backups")) for f in fs]
    assert any(p.endswith("old_only.py") for p in moved)
    assert len(seen) == 2  # staged copy tested before install, live copy after


def test_zip_update_bad_checksum_changes_nothing(tmp_path, home, monkeypatch):
    live = _make_app(str(tmp_path / "live"))
    payload = _zip_of(_make_app(str(tmp_path / "new"), "2.0.0"))
    _fake_release(monkeypatch, payload, sha="0" * 64)
    monkeypatch.setattr(updater, "__version__", "1.0.0")
    out = "".join(updater.apply(updater.status(), lambda r: (True, "OK"), root=live))
    assert "doesn't match" in out
    assert 'version__ = "1.0.0"' in open(os.path.join(live, "kaiyou", "__init__.py")).read()


def test_zip_update_failing_selftest_restores(tmp_path, home, monkeypatch):
    live = _make_app(str(tmp_path / "live"))
    payload = _zip_of(_make_app(str(tmp_path / "new"), "2.0.0"))
    _fake_release(monkeypatch, payload)
    monkeypatch.setattr(updater, "__version__", "1.0.0")
    calls = []

    def validate(root):
        calls.append(root)
        return (len(calls) == 1, "fails after install")
    out = "".join(updater.apply(updater.status(), validate, root=live))
    assert "Restored the backup" in out
    assert 'version__ = "1.0.0"' in open(os.path.join(live, "kaiyou", "__init__.py")).read()


def test_zip_slip_refused(tmp_path, home, monkeypatch):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("../evil.py", "x")
    live = _make_app(str(tmp_path / "live"))
    _fake_release(monkeypatch, buf.getvalue())
    monkeypatch.setattr(updater, "__version__", "1.0.0")
    with pytest.raises(ValueError):
        "".join(updater.apply(updater.status(), lambda r: (True, "OK"), root=live))
    assert not os.path.exists(tmp_path / "evil.py")


def test_up_to_date_and_offline(home, monkeypatch):
    monkeypatch.setattr(updater, "git_root", lambda start=None: None)
    monkeypatch.setattr(updater, "latest_release", lambda src=None: ("v0.1", "https://x.invalid/a.zip", None, ""))
    assert "up to date" in updater.status()["message"]

    def offline(src=None):
        raise OSError("no network")
    monkeypatch.setattr(updater, "latest_release", offline)
    st = updater.status()
    assert not st.get("ready") and "couldn't check" in st["message"]


def test_daily_check_once_a_day(home, monkeypatch):
    calls = []
    monkeypatch.setattr(updater, "status", lambda fetch=True: calls.append(1) or {"ready": True, "message": "App: v9 is available."})
    assert "v9" in updater.daily_check()
    assert updater.daily_check() is None
    assert len(calls) == 1


def test_restore_roundtrip(tmp_path, home):
    live = _make_app(str(tmp_path / "live"))
    backup = updater.backup_app(live)
    with open(os.path.join(live, "kaiyou", "commands.py"), "w") as f:
        f.write("broken(\n")
    updater.restore(backup, live)
    assert open(os.path.join(live, "kaiyou", "commands.py")).read() == "X = 1\n"
    assert json.loads(json.dumps({"ok": True}))


def test_safe_mode_after_crashed_start(home, monkeypatch):
    from kaiyou import safemode
    assert safemode.begin() is False
    # pretend that start was a different process that died before becoming healthy
    d = safemode._read()
    d["pid"] = -12345
    safemode._write(d)
    assert safemode.begin() is True and "didn't finish" in safemode.reason()
    safemode.mark_healthy()
    assert safemode.begin() is True  # still careful for one more run
    safemode.mark_healthy()
    assert safemode.begin() is False
    assert "next start" in safemode.run("safemode", "on")["text"]
    assert safemode.begin() is True and safemode.reason() == "you asked for it"
    assert "off" in safemode.run("safemode", "off")["text"]
    assert safemode.begin() is False


def test_settings_are_read(home):
    from kaiyou import config
    c = config.Config()
    c.update({"update_source": "someone/fork", "update_check": False})
    assert updater.source() == "someone/fork"
    assert updater.daily_check() is None
