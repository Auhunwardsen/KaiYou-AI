"""
Craft Studio - KaiYou installs, updates and drives ArtCraft's open-source creative apps
(github.com/storytold: FilmCraft video editor, PhotoCraft & LightCraft photo editors, VectorCraft, EffectCraft,
AniCraft, DesignCraft, and the ArtCraft Launcher). MIT / Apache-2.0 licensed.

How it stays safe and reversible (same rule as the user's Blackhole engine: verify before promote):
  * Uses each app's official GitHub release: the Windows *portable* zip, so no admin rights and no installer.
  * Downloads to a staging folder and checks the file against the release's SHA256SUMS.txt.
    A missing or mismatched checksum = refused, nothing installed.
  * Installs into ~/KaiYou/apps/<app>/<version>/ and only then switches "current" to it; the previous version is kept
    so /craft rollback is instant.
  * Every install / update / removal is recorded in the change journal - /revert undoes it.
  * Removal moves the folder to ~/KaiYou/quarantine (empty it with /quarantine empty yes).
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import zipfile

from nova import config, journal

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
OWNER = "storytold"
API = "https://api.github.com/repos/{owner}/{repo}/releases/latest"
UA = "KaiYou-Craft/1.0 (+local assistant)"
MAX_ZIP = 2 * 1024 ** 3

APPS = {
    "filmcraft": ("FilmCraft", "Non-linear video editor: timeline, trims, color, effects, audio mixer, captions"),
    "photocraft": ("PhotoCraft", "Photo editor: layers, PSD, filters, 500+ scriptable commands"),
    "lightcraft": ("LightCraft", "Non-destructive photo editor (raw-style development)"),
    "vectorcraft": ("VectorCraft", "Vector art"),
    "effectcraft": ("EffectCraft", "Motion graphics and compositing"),
    "anicraft": ("AniCraft", "2D animation"),
    "designcraft": ("DesignCraft", "Page and layout design"),
    "texturecraft": ("TextureCraft", "3D texture painting (paint on models; pairs with Skin Studio and Blender)"),
    "craft-launcher": ("ArtCraft Launcher", "Official launcher for the whole Craft suite"),
}
ALIASES = {"film": "filmcraft", "video": "filmcraft", "photo": "photocraft", "photos": "photocraft", "light": "lightcraft",
           "vector": "vectorcraft", "effects": "effectcraft", "motion": "effectcraft", "anim": "anicraft",
           "animation": "anicraft", "design": "designcraft", "launcher": "craft-launcher",
           "texture": "texturecraft", "textures": "texturecraft", "3d": "texturecraft"}

COMMANDS = {
    "craft": {"usage": "/craft [list|install <app>|update [app|all]|open <app> [file]|rollback <app>|remove <app>|cli <app> <args>] [yes]",
              "desc": "Install, update and open ArtCraft's free creative apps (FilmCraft video, PhotoCraft photo...)",
              "group": "Media"},
}


def _r(t, **kw):
    d = {"text": t, "needs_confirm": False, "confirm_cmd": None}
    d.update(kw)
    return d


def _root():
    d = os.path.join(config.home(), "apps")
    os.makedirs(d, exist_ok=True)
    return d


def _state_path():
    return os.path.join(_root(), "craft.json")


def _load():
    try:
        with open(_state_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"apps": {}, "last_check": 0}


def _save(st):
    tmp = _state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(st, f, indent=2)
    os.replace(tmp, _state_path())


def _app(name):
    n = (name or "").lower().strip()
    n = ALIASES.get(n, n)
    return n if n in APPS else None


# ------------------------------------------------------------------ release lookup
_urlopen = urllib.request.urlopen  # swapped in tests


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/vnd.github+json"})
    with _urlopen(req, timeout=timeout) as r:
        return r.read()


def latest(app):
    """{'version','assets':{name:url},'zip':(name,url,size),'sums':url}"""
    data = json.loads(_get(API.format(owner=OWNER, repo=app)))
    assets = {a["name"]: (a["browser_download_url"], a.get("size", 0)) for a in data.get("assets", [])}
    arch = "arm64" if os.environ.get("PROCESSOR_ARCHITECTURE", "").upper() == "ARM64" else "x64"
    pz = [n for n in assets if re.search(rf"-windows-{arch}-portable\.zip$", n)]
    sums = next((assets[n][0] for n in assets if n.upper().startswith("SHA256SUMS")), None)
    zipa = (pz[0], assets[pz[0]][0], assets[pz[0]][1]) if pz else None
    return {"version": (data.get("tag_name") or "").lstrip("v"), "zip": zipa, "sums": sums,
            "notes": (data.get("body") or "")[:600], "url": data.get("html_url")}


def _checksum_for(sums_text, filename):
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and parts[-1].lstrip("*").endswith(filename):
            return parts[0].lower()
    return None


def _download(url, dest, expected_size=0):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    h = hashlib.sha256()
    n = 0
    with _urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while True:
            b = r.read(1024 * 256)
            if not b:
                break
            n += len(b)
            if n > MAX_ZIP:
                raise ValueError("download too large")
            h.update(b)
            f.write(b)
    if expected_size and n != expected_size:
        raise ValueError(f"size mismatch ({n} vs {expected_size})")
    return h.hexdigest()


def _safe_extract(zpath, dest):
    with zipfile.ZipFile(zpath) as z:
        root = os.path.realpath(dest)
        total = 0
        for info in z.infolist():
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/") or ":" in name:
                continue
            total += info.file_size
            if total > 6 * 1024 ** 3:
                raise ValueError("archive expands too large")
            target = os.path.realpath(os.path.join(dest, name))
            if not target.startswith(root):
                continue
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out)


def find_exe(folder, app, cli=False):
    best = None
    for root, dirs, files in os.walk(folder):
        for f in files:
            low = f.lower()
            if not low.endswith(".exe") or "unins" in low or "crash" in low:
                continue
            is_cli = "-cli" in low or low.endswith("cli.exe")
            if cli != is_cli:
                continue
            p = os.path.join(root, f)
            score = (low.startswith(app.split("-")[0]), -len(p))
            if best is None or score > best[0]:
                best = (score, p)
    return best[1] if best else None


# ------------------------------------------------------------------ actions
def install(app, yes=False, reason="install"):
    """Download -> verify SHA-256 -> extract to apps/<app>/<ver> -> switch current. Generator of progress text."""
    st = _load()
    cur = st["apps"].get(app, {})
    try:
        rel = latest(app)
    except Exception as e:
        yield f"Couldn't reach GitHub for {APPS[app][0]}: {type(e).__name__}: {e}"
        return
    if not rel["zip"]:
        yield (f"{APPS[app][0]} {rel['version']} has no Windows portable build yet. "
               f"Get it from {rel['url'] or 'its releases page'} or install the ArtCraft Launcher: `/craft install launcher`.")
        return
    name, url, size = rel["zip"]
    if cur.get("current") == rel["version"]:
        yield f"{APPS[app][0]} {rel['version']} is already installed and current."
        return
    if not yes:
        verb = "Update" if cur.get("current") else "Install"
        yield (f"## {verb} {APPS[app][0]} {rel['version']}\n- {APPS[app][1]}\n- File: `{name}` ({size / 1e6:.0f} MB, portable - no admin, "
               f"no installer)\n- Checked against the release's SHA256SUMS before use: "
               f"{'available ' if rel['sums'] else '**missing - install will be refused**'}\n"
               f"- Goes to `{os.path.join(_root(), app, rel['version'])}`" +
               (f"\n- Your current {cur['current']} is kept for `/craft rollback {app}`" if cur.get("current") else "") +
               f"\n- Undo any time with `/revert`.\n\nType `/craft {'update' if cur.get('current') else 'install'} {app} yes`.")
        return
    if not rel["sums"]:
        yield "Refused: this release has no SHA256SUMS file, so the download can't be verified."
        return
    stage = os.path.join(_root(), ".staging")
    os.makedirs(stage, exist_ok=True)
    zpath = os.path.join(stage, name)
    try:
        expected = _checksum_for(_get(rel["sums"]).decode("utf-8", "replace"), name)
        if not expected:
            yield f"Refused: `{name}` isn't listed in SHA256SUMS."
            return
        yield f"Downloading {name} ({size / 1e6:.0f} MB)...\n"
        got = _download(url, zpath, size)
        if got != expected:
            yield f"Checksum mismatch - download discarded. Expected {expected[:16]}..., got {got[:16]}..."
            return
        yield "SHA-256 verified.\n"
        dest = os.path.join(_root(), app, rel["version"])
        tmp_dest = dest + ".partial"
        shutil.rmtree(tmp_dest, ignore_errors=True)
        os.makedirs(tmp_dest)
        _safe_extract(zpath, tmp_dest)
        if not find_exe(tmp_dest, app):
            shutil.rmtree(tmp_dest, ignore_errors=True)
            yield "The package has no app executable - nothing installed."
            return
        if os.path.exists(dest):
            shutil.rmtree(dest, ignore_errors=True)
        os.replace(tmp_dest, dest)
    finally:
        try:
            os.remove(zpath)
        except OSError:
            pass
    prev = cur.get("current")
    st = _load()
    rec = st["apps"].setdefault(app, {})
    rec.update(current=rel["version"], previous=prev, installed=time.time(), versions=sorted(set(rec.get("versions", []) + [rel["version"]])))
    _save(st)
    journal.record("craft", f"{'Updated' if prev else 'Installed'} {APPS[app][0]} {rel['version']}",
                   {"type": "command", "cmd": _self_cmd("uninstall-version", app, rel["version"])})
    yield (f"{APPS[app][0]} {rel['version']} {'updated' if prev else 'installed'}. Open it with `/craft open {app}`"
           + (f" (previous {prev} kept for rollback)." if prev else "."))


def _self_cmd(*args):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return [sys.executable, "-c", "import sys; sys.path.insert(0, %r); from nova import craft; craft.cli(%r)" % (root, list(args))]


def cli(args):
    """Journal undo entry point: remove an installed version (to quarantine) and fall back to the previous one."""
    if args[0] == "uninstall-version":
        app, ver = args[1], args[2]
        _remove_version(app, ver)


def _remove_version(app, ver):
    src = os.path.join(_root(), app, ver)
    if os.path.isdir(src):
        q = os.path.join(config.home(), "quarantine", f"{app}-{ver}-{int(time.time())}")
        os.makedirs(os.path.dirname(q), exist_ok=True)
        shutil.move(src, q)
    st = _load()
    rec = st["apps"].get(app, {})
    rec["versions"] = [v for v in rec.get("versions", []) if v != ver]
    if rec.get("current") == ver:
        rec["current"] = rec.get("previous") if rec.get("previous") in rec["versions"] else (rec["versions"][-1] if rec["versions"] else None)
        rec["previous"] = None
    if not rec.get("versions"):
        st["apps"].pop(app, None)
    _save(st)


def current_dir(app):
    rec = _load()["apps"].get(app, {})
    v = rec.get("current")
    d = os.path.join(_root(), app, v) if v else None
    return d if d and os.path.isdir(d) else None


def installed(app):
    return current_dir(app) is not None


def open_app(app, path=None):
    d = current_dir(app)
    if not d:
        return f"{APPS[app][0]} isn't installed. `/craft install {app}`"
    exe = find_exe(d, app)
    if not exe:
        return f"Couldn't find {APPS[app][0]}'s program in `{d}`."
    args = [exe] + ([path] if path else [])
    try:
        subprocess.Popen(args, cwd=os.path.dirname(exe), creationflags=0x00000008 if IS_WIN else 0)  # DETACHED_PROCESS
    except Exception as e:
        return f"Couldn't start {APPS[app][0]}: {e}"
    return f"Opening {APPS[app][0]}" + (f" with `{os.path.basename(path)}`" if path else "") + "."


def run_cli(app, args, timeout=600):
    d = current_dir(app)
    exe = find_exe(d, app, cli=True) if d else None
    if not exe:
        return (f"{APPS[app][0]}'s command-line tool isn't in the Windows build you have. "
                "Open the app with `/craft open` instead.")
    import shlex
    try:
        r = subprocess.run([exe] + shlex.split(args, posix=not IS_WIN), capture_output=True, text=True,
                           timeout=timeout, creationflags=NO_WINDOW)
        out = (r.stdout or "") + (("\n" + r.stderr) if r.stderr else "")
        return f"```\n{out.strip()[-6000:] or '(no output)'}\n```"
    except Exception as e:
        return f"CLI error: {e}"


def list_text(check=False):
    st = _load()
    lines = ["## Craft Studio - ArtCraft's free creative apps", "| App | What | Installed |", "|---|---|---|"]
    for key, (nice, what) in APPS.items():
        rec = st["apps"].get(key, {})
        lines.append(f"| **{nice}** (`{key}`) | {what} | {rec.get('current') or '-'} |")
    lines.append("\n`/craft install filmcraft` · `/craft open photocraft photo.png` · `/craft update all` · "
                 "everything is verified by SHA-256 and undoable with `/revert`.")
    return "\n".join(lines)


def run(name, args=""):
    try:
        w = (args or "").split()
        yes = bool(w) and w[-1].lower() == "yes"
        if yes:
            w = w[:-1]
        if not w or w[0] in ("list", "status"):
            return _r(list_text())
        act = w[0].lower()
        app = _app(w[1]) if len(w) > 1 else None
        if act in ("install", "update"):
            if act == "update" and (not app or (len(w) > 1 and w[1] == "all")):
                apps = [a for a in _load()["apps"] if a in APPS]
                if not apps:
                    return _r("No Craft apps installed yet. `/craft install filmcraft`")

                def gen():
                    for a in apps:
                        yield f"\n**{APPS[a][0]}**\n"
                        yield from install(a, yes)
                return gen()
            if not app:
                return _r("Which app? " + ", ".join(APPS))
            return install(app, yes)
        if act == "open":
            if not app:
                return _r("Usage: `/craft open <app> [file]`")
            path = " ".join(w[2:]).strip('"') or None
            return _r(open_app(app, path))
        if act == "rollback":
            if not app:
                return _r("Usage: `/craft rollback <app> yes`")
            rec = _load()["apps"].get(app, {})
            prev = rec.get("previous")
            if not prev or not os.path.isdir(os.path.join(_root(), app, prev)):
                return _r(f"No earlier {APPS[app][0]} version kept.")
            if not yes:
                return {"text": f"Switch {APPS[app][0]} from {rec['current']} back to {prev}?", "needs_confirm": True,
                        "confirm_cmd": f"/craft rollback {app} yes"}
            st = _load()
            st["apps"][app]["current"], st["apps"][app]["previous"] = prev, rec["current"]
            _save(st)
            return _r(f"{APPS[app][0]} is back on {prev}.")
        if act == "remove":
            if not app or not installed(app):
                return _r("That app isn't installed.")
            if not yes:
                return {"text": f"Remove {APPS[app][0]}? All its versions move to quarantine (recoverable).",
                        "needs_confirm": True, "confirm_cmd": f"/craft remove {app} yes"}
            for v in list(_load()["apps"].get(app, {}).get("versions", [])):
                _remove_version(app, v)
            return _r(f"{APPS[app][0]} moved to quarantine.")
        if act == "cli":
            if not app:
                return _r("Usage: `/craft cli photocraft run in.psd --cmd filter.sharpen.smartSharpen --out out.png`")
            return _r(run_cli(app, " ".join(w[2:])))
        return _r("Usage: " + COMMANDS["craft"]["usage"])
    except Exception as e:
        return _r(f"Craft error: {type(e).__name__}: {e}")


def on_idle(ctx=None):
    """Weekly: tell the user when installed Craft apps have updates. Never installs by itself."""
    from nova import polite
    st = _load()
    apps = [a for a in st["apps"] if a in APPS]
    if not apps or time.time() - st.get("last_check", 0) < 7 * 86400 or not polite.ok_to_work()[0]:
        return None
    st["last_check"] = time.time()
    _save(st)
    news = []
    for a in apps:
        try:
            v = latest(a)["version"]
            if v and v != st["apps"][a].get("current"):
                news.append(f"{APPS[a][0]} {v}")
        except Exception:
            pass
    return f"Updates available: {', '.join(news)} - `/craft update all`." if news else None
