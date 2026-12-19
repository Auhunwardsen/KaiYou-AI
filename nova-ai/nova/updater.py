"""App self-update for KaiYou: works for a git clone and for a plain ZIP install.

Two ways KaiYou can be installed, both handled:
  * Git clone (the repo root may be the folder ABOVE nova-ai/, so the git root is found by walking up).
    Update = `git pull --ff-only` after checks: no local edits, an upstream branch, not diverged.
  * ZIP install (no git). Update = download the newest GitHub release of `update_source` (owner/repo),
    unpack it into a staging folder, self-test the staged copy, then copy it over the app. Files that the
    new version no longer has are moved to a backup folder, never deleted.

Every path: backup first, self-test after, automatic rollback on failure, a journal entry so /revert undoes it.
Nothing downloads or changes until the user types "yes". User data lives in config.home(), outside the app
folder, so updates never touch it.

  python -m nova.updater restore <backup.zip>   restore an app backup (used by /revert)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

from nova import __version__, config

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../nova-ai
IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
DEFAULT_SOURCE = "Auhunwardsen/KaiYou-AI"  # the project's public repo; any fork can set update_source
MAX_DOWNLOAD = 400 * 1024 * 1024
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "tests", "screens"}
_SOURCE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$")


# ------------------------------------------------------------------ helpers
def _cfg_get(key, default=None):
    try:
        return config.Config().get(key, default)
    except Exception:
        return default


def source():
    s = (_cfg_get("update_source", "") or DEFAULT_SOURCE).strip()
    s = s.replace("https://github.com/", "").strip("/")
    if s.endswith(".git"):
        s = s[:-4]
    return s if _SOURCE_RE.match(s) else DEFAULT_SOURCE


def version_tuple(v):
    nums = re.findall(r"\d+", str(v or ""))[:4]
    return tuple(int(n) for n in nums) + (0,) * (4 - len(nums)) if nums else (0, 0, 0, 0)


def _git(args, cwd, timeout=60):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          creationflags=NO_WINDOW)


def git_root(start=APP_ROOT):
    """The git work tree that contains the app, or None. Walks up, because the repo root is often the
    folder above nova-ai/ (that was the bug: only APP_ROOT/.git was checked)."""
    if not shutil.which("git"):
        return None
    d = os.path.abspath(start)
    while True:
        if os.path.exists(os.path.join(d, ".git")):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            return None
        d = parent


# ------------------------------------------------------------------ status
def status(fetch=True):
    """Describe how this install can update. Always returns a dict with 'kind' and 'message'; never raises."""
    root = git_root()
    if root:
        return _git_status(root, fetch)
    return _zip_status()


def _git_status(root, fetch):
    st = {"kind": "git", "root": root}
    try:
        if fetch:
            f = _git(["fetch", "--quiet"], root, timeout=60)
            if f.returncode != 0:
                st["message"] = "App (git): couldn't reach the remote (" + (f.stderr.strip()[-120:] or "no network") + ")."
                return st
        st["head"] = _git(["rev-parse", "HEAD"], root).stdout.strip()
        up = _git(["rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}"], root)
        if up.returncode != 0:
            st["message"] = ("App (git): this branch has no upstream, so there is nothing to pull. "
                             "Run `git branch --set-upstream-to origin/main` in the KaiYou folder to follow main.")
            return st
        st["upstream"] = up.stdout.strip()
        counts = _git(["rev-list", "--left-right", "--count", "HEAD...@{u}"], root).stdout.split()
        st["ahead"], st["behind"] = (int(counts[0]), int(counts[1])) if len(counts) == 2 else (0, 0)
        dirty = [ln for ln in _git(["status", "--porcelain", "--untracked-files=no"], root).stdout.splitlines() if ln.strip()]
        st["dirty"] = len(dirty)
        if st["behind"] == 0:
            st["message"] = f"App (git, {st['upstream']}): up to date."
        elif st["dirty"]:
            st["message"] = (f"App (git): {st['behind']} update(s) available, but {st['dirty']} file(s) have local edits. "
                             "KaiYou won't overwrite them; commit or stash them first.")
        elif st["ahead"]:
            st["message"] = (f"App (git): {st['behind']} update(s) available, but this copy also has {st['ahead']} "
                             "commit(s) of its own, so it can't fast-forward. Merge or rebase by hand.")
        else:
            st["message"] = f"App (git, {st['upstream']}): {st['behind']} update(s) available."
            st["ready"] = True
    except Exception as e:
        st["message"] = f"App (git): couldn't check ({e})."
    return st


def _http_json(url, timeout=20):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": f"KaiYou/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read(2_000_000).decode("utf-8"))


def latest_release(src=None):
    """(version, zip_url, sha256_or_None, page_url) for the newest release, or raises."""
    src = src or source()
    rel = _http_json(f"https://api.github.com/repos/{src}/releases/latest")
    tag = rel.get("tag_name") or ""
    url, sha = None, None
    for a in rel.get("assets") or []:
        name = (a.get("name") or "").lower()
        if name.endswith(".zip") and not url:
            url = a.get("browser_download_url")
    for a in rel.get("assets") or []:
        if (a.get("name") or "").lower().endswith(".sha256"):
            try:
                with urllib.request.urlopen(a["browser_download_url"], timeout=20) as r:
                    m = re.search(r"\b[0-9a-fA-F]{64}\b", r.read(4096).decode("utf-8", "replace"))
                    sha = m.group(0).lower() if m else None
            except Exception:
                sha = None
    if not sha:
        m = re.search(r"sha-?256[:\s`]*([0-9a-fA-F]{64})", rel.get("body") or "", re.I)
        sha = m.group(1).lower() if m else None
    url = url or rel.get("zipball_url")
    if not url or not url.startswith("https://"):
        raise ValueError("the newest release has no downloadable ZIP")
    return tag, url, sha, rel.get("html_url", "")


def _zip_status():
    st = {"kind": "zip", "source": source(), "current": __version__}
    try:
        tag, url, sha, page = latest_release(st["source"])
    except Exception as e:
        st["message"] = (f"App (ZIP install, {st['source']}): couldn't check for a new release ({str(e)[:120]}). "
                         "You can also update by downloading the newest ZIP yourself.")
        return st
    st.update(latest=tag, url=url, sha256=sha, page=page)
    if version_tuple(tag) > version_tuple(__version__):
        st["ready"] = True
        st["message"] = (f"App: version {tag.lstrip('v')} is available (you have {__version__})."
                         + ("" if sha else " The release has no checksum, so only the self-test protects this update."))
    else:
        st["message"] = f"App (ZIP install): up to date ({__version__})."
    return st


# ------------------------------------------------------------------ backup / restore
def backup_app(root=APP_ROOT):
    dest_dir = os.path.join(config.home(), "backups")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"app_{time.strftime('%Y%m%d_%H%M%S')}.zip")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for f in files:
                if f.endswith((".pyc", ".pyo")):
                    continue
                p = os.path.join(base, f)
                z.write(p, os.path.relpath(p, root))
    return dest


def _safe_extract(zpath, dest):
    """Extract refusing absolute paths, '..' and links (zip-slip)."""
    dest = os.path.realpath(dest)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                raise ValueError(f"unsafe path in update archive: {name}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError(f"link in update archive: {name}")
            target = os.path.realpath(os.path.join(dest, name))
            if not (target == dest or target.startswith(dest + os.sep)):
                raise ValueError(f"unsafe path in update archive: {name}")
        z.extractall(dest)


def restore(backup_zip, root=APP_ROOT):
    """Put an app backup back. Files the backup doesn't have are left alone."""
    if not os.path.isfile(backup_zip):
        raise FileNotFoundError(backup_zip)
    _safe_extract(backup_zip, root)
    return root


def find_app_root(folder):
    """The folder in an unpacked release that holds nova/__init__.py (release zips nest it differently)."""
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        if os.path.isfile(os.path.join(base, "nova", "__init__.py")) and os.path.isfile(os.path.join(base, "nova", "commands.py")):
            return base
    return None


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _download(url, dest):
    req = urllib.request.Request(url, headers={"User-Agent": f"KaiYou/{__version__}"})
    n = 0
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            n += len(chunk)
            if n > MAX_DOWNLOAD:
                raise ValueError("update download is larger than 400 MB; refusing")
            f.write(chunk)
    return n


def _overlay(stage_root, root, moved_dir):
    """Copy the staged app over the live one. nova/ files the new version doesn't have are moved aside."""
    new_files = set()
    for base, dirs, files in os.walk(stage_root):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            rel = os.path.relpath(os.path.join(base, f), stage_root)
            new_files.add(os.path.normcase(rel))
            dst = os.path.join(root, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".kyupd"
            shutil.copy2(os.path.join(base, f), tmp)
            os.replace(tmp, dst)
    gone = []
    for base, dirs, files in os.walk(os.path.join(root, "nova")):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and d != "engines"]  # never touch the Blackhole engine
        for f in files:
            if not f.endswith(".py"):
                continue
            rel = os.path.relpath(os.path.join(base, f), root)
            if os.path.normcase(rel) not in new_files:
                dst = os.path.join(moved_dir, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.move(os.path.join(base, f), dst)
                gone.append(rel)
    return gone


# ------------------------------------------------------------------ apply
def apply(st, validate, journal=None, root=APP_ROOT):
    """Apply the update described by status(). `validate(root)` -> (ok, why). Yields progress lines."""
    if not st.get("ready"):
        yield st.get("message", "Nothing to update.") + "\n"
        return
    backup = backup_app(root)
    if st["kind"] == "git":
        r = _git(["pull", "--ff-only"], st["root"], timeout=180)
        if r.returncode != 0:
            yield f"- App: update failed, nothing changed ({r.stderr.strip()[-200:]}). Backup kept: `{backup}`\n"
            return
        ok, why = validate(root)
        if not ok:
            _git(["reset", "--hard", st["head"]], st["root"], timeout=60)
            yield f"- App: the update failed KaiYou's self-test ({why}). Rolled back; nothing changed.\n"
            return
        if journal:
            journal.record("update", f"Updated the KaiYou app ({st['behind']} change(s))",
                           {"type": "command", "cmd": ["git", "-C", st["root"], "reset", "--hard", st["head"]]})
        yield f"- App: updated and self-tested ({why}). Backup: `{backup}`. Restart KaiYou. `/revert` rolls it back.\n"
        return

    work = tempfile.mkdtemp(prefix="kaiyou_update_", dir=os.path.join(config.home(), "backups"))
    try:
        zpath = os.path.join(work, "update.zip")
        yield f"- Downloading {st.get('latest')} from {st['source']}...\n"
        size = _download(st["url"], zpath)
        if st.get("sha256"):
            if _sha256(zpath) != st["sha256"]:
                yield "- App: the download doesn't match the release checksum. Not installed.\n"
                return
            yield "- Checksum verified.\n"
        stage = os.path.join(work, "stage")
        _safe_extract(zpath, stage)
        stage_root = find_app_root(stage)
        if not stage_root:
            yield "- App: the release ZIP doesn't contain a KaiYou app folder. Not installed.\n"
            return
        ok, why = validate(stage_root)
        if not ok:
            yield f"- App: the new version failed its self-test before install ({why}). Not installed.\n"
            return
        moved = os.path.join(config.home(), "backups", "removed_by_update_" + time.strftime("%Y%m%d_%H%M%S"))
        try:
            gone = _overlay(stage_root, root, moved)
        except Exception as e:
            restore(backup, root)
            yield f"- App: copying the update failed ({e}). Restored the backup.\n"
            return
        ok, why = validate(root)
        if not ok:
            restore(backup, root)
            for base, _dirs, files in os.walk(moved):
                for f in files:
                    src = os.path.join(base, f)
                    dst = os.path.join(root, os.path.relpath(src, moved))
                    os.makedirs(os.path.dirname(dst), exist_ok=True)
                    shutil.move(src, dst)
            yield f"- App: the installed update failed its self-test ({why}). Restored the backup.\n"
            return
        if journal:
            journal.record("update", f"Updated KaiYou {__version__} -> {st.get('latest')}",
                           {"type": "command", "cmd": [sys.executable, "-m", "nova.updater", "restore", backup]})
        yield (f"- App: updated to {st.get('latest')} ({size // 1024} KB) and self-tested ({why}). "
               f"Backup: `{backup}`" + (f"; {len(gone)} old file(s) moved to `{moved}`" if gone else "")
               + ". Restart KaiYou. `/revert` rolls it back.\n")
    finally:
        shutil.rmtree(work, ignore_errors=True)


def daily_check():
    """Cheap once-a-day check for the idle loop. Returns a one-line alert or None. Never installs anything."""
    if not _cfg_get("update_check", True):
        return None
    marker = os.path.join(config.home(), "data", "update_check.json")
    try:
        with open(marker, encoding="utf-8") as f:
            last = json.load(f)
    except Exception:
        last = {}
    if time.time() - last.get("t", 0) < 86400:
        return None
    st = status(fetch=True)
    try:
        os.makedirs(os.path.dirname(marker), exist_ok=True)
        with open(marker, "w", encoding="utf-8") as f:
            json.dump({"t": time.time(), "msg": st.get("message", "")}, f)
    except Exception:
        pass
    if st.get("ready") and st.get("message") != last.get("msg"):
        return "**Update:** " + st["message"] + " Type `/update` to see it, `/update yes` to install."
    return None


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "restore":
        print("Restored KaiYou from", sys.argv[2], "into", restore(sys.argv[2]))
    else:
        print(__doc__)
