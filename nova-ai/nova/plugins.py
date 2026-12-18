"""Plugins: add your own slash commands, or install them from Git / zip with a safety scan.

Two plugin shapes live in ~/KaiYou/plugins/:

1. Single file  `myplugin.py`  defining COMMANDS.
2. Folder       `myplugin/plugin.json` + entry file (default main.py):
       {"name": "myplugin", "version": "1.0", "description": "...", "entry": "main.py",
        "commands": ["flip"], "min_nova": "1.0"}

The entry/single file defines:

    COMMANDS = {"flip": {"usage": "/flip <text>", "desc": "Reverse text", "run": fn}}
    def on_load(ctx): ...   # optional, runs once after loading (in a thread)
    def on_idle(ctx): ...   # optional, runs while you're idle, at most every 10 minutes

`run(args, ctx)` returns a string or yields strings (streamed to chat).
`ctx` has: ctx.llm, ctx.store, ctx.brain, ctx.cfg, ctx.conv_id, ctx.cancel,
ctx.ask(prompt) -> str and ctx.stream(prompt) -> iterator of str.

Installing (/plugin install <github url | owner/repo | https://….zip | local path> [yes]) downloads
into a staging folder, shows the manifest, files and a static risk scan, and only installs
after you confirm with "yes". Removed plugins go to plugins/.trash (never hard-deleted).
A crashing plugin is reported and never takes KaiYou down.
"""
import ast
import hashlib
import importlib.util
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.request
import zipfile

from . import __version__, config

log = logging.getLogger("nova")

MAX_BYTES = 50 * 1024 * 1024
MAX_FILES = 3000
IDLE_EVERY = 600       # seconds between on_idle rounds
IDLE_BUDGET = 20.0     # seconds we wait for all on_idle hooks per round
RISKY_EXT = {".exe", ".dll", ".scr", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".sys", ".pyd", ".so", ".jar", ".lnk"}

EXAMPLE = '''"""Example KaiYou plugin — copy this file to make your own commands.

Save any .py file in this folder, then type /plugin reload (or restart KaiYou).
"""


def flip(args, ctx):
    """Plain function returning a string."""
    return args[::-1] if args else "Usage: /flip <text>"


def wordcount(args, ctx):
    if not args.strip():
        return "Usage: /wordcount <text>"
    words = len(args.split())
    return f"**{words}** words, **{len(args)}** characters (~{max(1, round(words / 2.5))} s to say out loud)"


def eli5(args, ctx):
    """Generator: streams an LLM answer token by token."""
    if not args.strip():
        yield "Usage: /eli5 <topic>"
        return
    yield from ctx.stream(f"Explain like I'm five, in 4 short sentences: {args}")


COMMANDS = {
    "flip": {"usage": "/flip <text>", "desc": "Reverse some text", "run": flip},
    "wordcount": {"usage": "/wordcount <text>", "desc": "Count words (handy for lyrics)", "run": wordcount},
    "eli5": {"usage": "/eli5 <topic>", "desc": "Explain anything super simply", "run": eli5},
}
'''

TEMPLATE_MAIN = '''"""NAME — a KaiYou plugin. Edit me, then type /plugin reload."""
import time


def hello(args, ctx):
    """Return a string..."""
    return f"Hello from NAME! You said: {args or '(nothing)'}"


def brainstorm(args, ctx):
    """...or yield pieces to stream them. ctx.stream() asks your local AI."""
    if not args:
        yield "Usage: /NAME-brainstorm <topic>"
        return
    yield from ctx.stream(f"Give me 5 creative ideas about: {args}")


def on_load(ctx):
    """Optional: runs once when the plugin loads (in a background thread)."""
    ctx.store.kv_set("NAME:loaded_at", time.time())


def on_idle(ctx):
    """Optional: runs while you're idle, at most every 10 minutes. Keep it quick."""
    n = int(ctx.store.kv_get("NAME:idle_runs", "0")) + 1
    ctx.store.kv_set("NAME:idle_runs", n)


COMMANDS = {
    "NAME": {"usage": "/NAME [text]", "desc": "Say hello", "run": hello},
    "NAME-brainstorm": {"usage": "/NAME-brainstorm <topic>", "desc": "5 quick ideas", "run": brainstorm},
}
'''


class PluginContext:
    def __init__(self, llm, store, brain, cfg, conv_id=None, cancel=None):
        self.llm, self.store, self.brain, self.cfg = llm, store, brain, cfg
        self.conv_id, self.cancel = conv_id, cancel

    def ask(self, prompt, system=None):
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return self.llm.chat(msgs)

    def stream(self, prompt, system=None):
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        return self.llm.chat_stream(msgs, cancel=self.cancel)


# ---------------------------------------------------------------- helpers
def _safe_name(name):
    name = re.sub(r"[^\w-]+", "_", str(name or "")).strip("_-").lower()
    return name[:40] or "plugin"


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", str(v))[:3]) or (0,)


def _rmtree(path):
    """rmtree that also handles read-only files (git objects on Windows)."""
    def onerror(func, p, _exc):
        try:
            os.chmod(p, stat.S_IWRITE)
            func(p)
        except OSError:
            pass
    if os.path.isdir(path):
        if sys.version_info >= (3, 12):
            shutil.rmtree(path, onexc=onerror)
        else:
            shutil.rmtree(path, onerror=onerror)
    elif os.path.exists(path):
        os.remove(path)


def _files(root):
    """Relative paths of every file under root (skips .git and __pycache__)."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in (".git", "__pycache__")]
        for fn in filenames:
            out.append(os.path.relpath(os.path.join(dirpath, fn), root).replace("\\", "/"))
    return sorted(out)


def _file_hashes(root):
    hashes = {}
    for rel in _files(root):
        h = hashlib.sha256()
        with open(os.path.join(root, rel), "rb") as f:
            for block in iter(lambda: f.read(65536), b""):
                h.update(block)
        hashes[rel] = h.hexdigest()
    return hashes


def tree_hash(root):
    h = hashlib.sha256()
    for rel, digest in _file_hashes(root).items():
        h.update(rel.encode() + b"\0" + digest.encode() + b"\n")
    return h.hexdigest()


def _tree_size(root):
    return sum(os.path.getsize(os.path.join(root, r)) for r in _files(root))


def _git():
    return shutil.which("git")


def _run_git(args, timeout=300):
    flags = 0x08000000 if os.name == "nt" else 0  # CREATE_NO_WINDOW
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run([_git()] + args, capture_output=True, text=True, timeout=timeout,
                          creationflags=flags, env=env)


# ---------------------------------------------------------------- static risk scan
_RISKY_MODULES = {
    "subprocess": ("high", "runs other programs (subprocess)"),
    "ctypes": ("high", "calls native Windows APIs (ctypes)"),
    "winreg": ("high", "reads/writes the Windows registry"),
    "_winreg": ("high", "reads/writes the Windows registry"),
    "marshal": ("medium", "loads raw Python bytecode (marshal)"),
    "pickle": ("medium", "unpickles data (can run code)"),
    "socket": ("medium", "opens network connections (socket)"),
    "urllib": ("medium", "uses the network (urllib)"),
    "requests": ("medium", "uses the network (requests)"),
    "http": ("medium", "uses the network (http)"),
    "httpx": ("medium", "uses the network (httpx)"),
    "aiohttp": ("medium", "uses the network (aiohttp)"),
    "ftplib": ("medium", "uses the network (ftp)"),
    "smtplib": ("medium", "can send email (smtplib)"),
}
_RISKY_CALLS = {
    "os.system": ("high", "runs shell commands (os.system)"),
    "os.popen": ("high", "runs shell commands (os.popen)"),
    "os.startfile": ("medium", "opens files/programs (os.startfile)"),
    "os.remove": ("medium", "deletes files (os.remove)"),
    "os.unlink": ("medium", "deletes files (os.unlink)"),
    "os.rmdir": ("medium", "deletes folders (os.rmdir)"),
    "os.removedirs": ("medium", "deletes folders (os.removedirs)"),
    "shutil.rmtree": ("medium", "deletes whole folders (shutil.rmtree)"),
    "eval": ("high", "evaluates dynamic code (eval)"),
    "exec": ("high", "executes dynamic code (exec)"),
    "compile": ("medium", "compiles dynamic code (compile)"),
    "__import__": ("medium", "imports modules dynamically (__import__)"),
    "importlib.import_module": ("low", "imports modules dynamically"),
}


def _dotted(node):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def scan_source(source, filename="<plugin>"):
    """Static risk scan of one Python source. Returns [{"file","line","level","msg"}]."""
    flags = []

    def flag(line, level, msg):
        flags.append({"file": filename, "line": line, "level": level, "msg": msg})

    try:
        tree = ast.parse(source, filename=filename)
    except SyntaxError as e:
        flag(e.lineno or 0, "medium", "could not be parsed (syntax error) — not scanned")
        return flags
    has_decode = has_exec = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for n in names:
                root = n.split(".")[0]
                if root in _RISKY_MODULES:
                    lvl, msg = _RISKY_MODULES[root]
                    flag(node.lineno, lvl, msg)
                if root in ("base64", "zlib", "codecs"):
                    has_decode = True
        elif isinstance(node, ast.Call):
            name = _dotted(node.func)
            short = name.split(".")[-1]
            if name in _RISKY_CALLS:
                lvl, msg = _RISKY_CALLS[name]
                flag(node.lineno, lvl, msg)
            elif name.startswith(("os.spawn", "os.exec")):
                flag(node.lineno, "high", f"starts processes ({name})")
            if short in ("exec", "eval"):
                has_exec = True
            if "b64decode" in short or "a85decode" in short or short == "decompress":
                has_decode = True
        elif isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)):
            v = node.value
            if len(v) > 1000 and not re.search(rb"\s" if isinstance(v, bytes) else r"\s", v[:2000]):
                flag(getattr(node, "lineno", 0), "high", f"long obfuscated-looking string ({len(v)} chars)")
    if has_decode and has_exec:
        flag(0, "high", "decodes data AND executes code (classic obfuscation pattern)")
    return flags


def scan_tree(root):
    flags = []
    for rel in _files(root):
        ext = os.path.splitext(rel)[1].lower()
        full = os.path.join(root, rel)
        if ext == ".py":
            try:
                with open(full, "r", encoding="utf-8", errors="replace") as f:
                    flags += scan_source(f.read(), rel)
            except OSError:
                pass
        elif ext in RISKY_EXT:
            flags.append({"file": rel, "line": 0, "level": "high", "msg": f"contains an executable/binary ({ext})"})
    return flags


def format_flags(flags, limit=25):
    if not flags:
        return "**Safety scan:** nothing risky found (no shell, network, registry, eval or deletion calls)."
    high = sum(f["level"] == "high" for f in flags)
    med = sum(f["level"] == "medium" for f in flags)
    head = "" if high else ("" if med else "")
    out = [f"{head} **Safety scan:** {high} high, {med} medium, {len(flags) - high - med} low"]
    icon = {"high": "", "medium": "", "low": ""}
    for f in flags[:limit]:
        where = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        out.append(f"- {icon[f['level']]} `{where}` — {f['msg']}")
    if len(flags) > limit:
        out.append(f"- …and {len(flags) - limit} more")
    return "\n".join(out)


# ---------------------------------------------------------------- fetching
def _safe_extract(zpath, dest):
    """Extract a zip with zip-slip / size / symlink protection."""
    total = 0
    os.makedirs(dest, exist_ok=True)
    dest_abs = os.path.abspath(dest)
    with zipfile.ZipFile(zpath) as z:
        infos = z.infolist()
        if len(infos) > MAX_FILES:
            raise ValueError(f"too many files ({len(infos)})")
        for info in infos:
            name = info.filename.replace("\\", "/")
            if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in name.split("/"):
                raise ValueError(f"unsafe path in zip: {info.filename}")
            if (info.external_attr >> 16) & 0o170000 == 0o120000:
                continue  # skip symlinks
            target = os.path.abspath(os.path.join(dest, name))
            if not (target == dest_abs or target.startswith(dest_abs + os.sep)):
                raise ValueError(f"unsafe path in zip: {info.filename}")
            total += info.file_size
            if total > MAX_BYTES:
                raise ValueError("plugin is larger than 50 MB unpacked")
            if info.is_dir():
                os.makedirs(target, exist_ok=True)
                continue
            os.makedirs(os.path.dirname(target), exist_ok=True)
            with z.open(info) as src, open(target, "wb") as out:
                shutil.copyfileobj(src, out, 65536)


def _download(url, dest):
    """HTTPS download with a 50 MB cap; urllib follows redirects. Returns sha256."""
    if not url.lower().startswith("https://"):
        raise ValueError("only https:// downloads are allowed")
    req = urllib.request.Request(url, headers={"User-Agent": f"KaiYou-plugin-manager/{__version__}"})
    h, total = hashlib.sha256(), 0
    with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
        while True:
            block = r.read(65536)
            if not block:
                break
            total += len(block)
            if total > MAX_BYTES:
                raise ValueError("download is larger than 50 MB")
            h.update(block)
            f.write(block)
    return h.hexdigest()


def resolve_source(src):
    """-> (kind, location, display_name). kind: git | zip_url | zip_file | dir"""
    s = src.strip().strip('"').strip("'")
    if not s:
        raise ValueError("no source given")
    local = os.path.abspath(os.path.expanduser(s))
    if os.path.exists(local):
        if os.path.isfile(local):
            if not zipfile.is_zipfile(local):
                raise ValueError("local file is not a .zip")
            return "zip_file", local, os.path.splitext(os.path.basename(local))[0]
        if os.path.isdir(os.path.join(local, ".git")) and _git():
            return "git", local, os.path.basename(local.rstrip("\\/"))
        return "dir", local, os.path.basename(local.rstrip("\\/"))
    m = re.match(r"^(?:https?://(?:www\.)?github\.com/)?([\w.-]+)/([\w.-]+?)(?:\.git)?/?$", s)
    if m and not s.lower().endswith(".zip"):
        owner, repo = m.group(1), m.group(2)
        if _git():
            return "git", f"https://github.com/{owner}/{repo}.git", repo
        return "zip_url", f"https://codeload.github.com/{owner}/{repo}/zip/HEAD", repo
    if s.lower().startswith("https://"):
        name = os.path.splitext(os.path.basename(s.rstrip("/")))[0] or "plugin"
        if s.lower().endswith(".zip"):
            return "zip_url", s, name
        if _git():
            return "git", s, name
        raise ValueError("git isn't installed, so only GitHub repos or direct .zip links work")
    raise ValueError("use a GitHub URL, owner/repo, an https://….zip link or a local folder/zip path")


def fetch(src, staging):
    """Download/copy a plugin into `staging`. Returns (root_dir, info, manifest)."""
    kind, loc, display = resolve_source(src)
    info = {"source": loc, "kind": kind}
    raw = os.path.join(staging, "raw")
    if kind == "git":
        r = _run_git(["clone", "--depth", "1", "--quiet", "--", loc, raw])
        if r.returncode != 0:
            raise ValueError("git clone failed: " + (r.stderr or r.stdout).strip()[:300])
        c = _run_git(["-C", raw, "rev-parse", "HEAD"], timeout=30)
        info["commit"] = c.stdout.strip()
        _rmtree(os.path.join(raw, ".git"))
    elif kind in ("zip_url", "zip_file"):
        zpath = os.path.join(staging, "download.zip")
        if kind == "zip_url":
            info["sha256"] = _download(loc, zpath)
        else:
            if os.path.getsize(loc) > MAX_BYTES:
                raise ValueError("zip is larger than 50 MB")
            shutil.copyfile(loc, zpath)
            with open(zpath, "rb") as f:
                info["sha256"] = hashlib.sha256(f.read()).hexdigest()
        _safe_extract(zpath, raw)
    else:  # plain local folder
        shutil.copytree(loc, raw, ignore=shutil.ignore_patterns(".git", "__pycache__"), symlinks=False)
    if _tree_size(raw) > MAX_BYTES or len(_files(raw)) > MAX_FILES:
        raise ValueError("plugin is too large (50 MB / 3000 files max)")
    root = raw
    entries = [e for e in os.listdir(root) if not e.startswith(".")]
    if not os.path.exists(os.path.join(root, "plugin.json")) and len(entries) == 1 \
            and os.path.isdir(os.path.join(root, entries[0])):
        root = os.path.join(root, entries[0])  # GitHub zips wrap everything in <repo>-<branch>/
    return root, info, read_manifest(root, display)


def read_manifest(root, fallback_name="plugin"):
    mpath = os.path.join(root, "plugin.json")
    if os.path.exists(mpath):
        try:
            with open(mpath, "r", encoding="utf-8") as f:
                man = json.load(f)
        except ValueError as e:
            raise ValueError(f"plugin.json is not valid JSON: {e}") from None
        if not isinstance(man, dict):
            raise ValueError("plugin.json must be an object")
    else:
        pys = sorted(f for f in os.listdir(root) if f.endswith(".py"))
        entry = "main.py" if "main.py" in pys else None
        if entry is None:
            with_cmds = []
            for f in pys:
                with open(os.path.join(root, f), "r", encoding="utf-8", errors="replace") as fh:
                    if "COMMANDS" in fh.read():
                        with_cmds.append(f)
            entry = with_cmds[0] if len(with_cmds) == 1 else None
        if not entry:
            raise ValueError("not a KaiYou plugin (no plugin.json, main.py or single file with COMMANDS)")
        man = {"name": fallback_name, "entry": entry}
    man["name"] = _safe_name(man.get("name") or fallback_name)
    man["version"] = str(man.get("version") or "0.0")
    man.setdefault("description", "")
    man["entry"] = str(man.get("entry") or "main.py")
    entry = os.path.normpath(man["entry"])
    if os.path.isabs(entry) or entry.startswith(".."):
        raise ValueError("plugin.json 'entry' must be a file inside the plugin")
    if not os.path.isfile(os.path.join(root, entry)):
        raise ValueError(f"entry file '{man['entry']}' not found")
    return man


# ---------------------------------------------------------------- manager
class PluginManager:
    def __init__(self, reserved=()):
        self.reserved = set(reserved)   # core/built-in command names plugins may not override
        self.commands = {}              # name -> {"usage","desc","run","plugin"}
        self.loaded = []                # plugin names that loaded fine
        self.errors = {}                # plugin name -> error text
        self.idle_hooks = {}            # plugin name -> on_idle
        self.ctx_factory = None         # () -> PluginContext, set by the service
        self._previews = {}             # (action, key) -> tree hash shown to the user
        self._idle_threads = {}
        self._last_idle = 0.0
        self._lock = threading.RLock()

    # -- paths / registry -------------------------------------------
    @property
    def folder(self):
        return config.path("plugins")

    def _reg_path(self):
        return os.path.join(self.folder, "registry.json")

    def registry(self):
        try:
            with open(self._reg_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_registry(self, reg):
        os.makedirs(self.folder, exist_ok=True)
        tmp = self._reg_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(reg, f, indent=2)
        os.replace(tmp, self._reg_path())

    def ensure_example(self):
        os.makedirs(self.folder, exist_ok=True)
        marker = os.path.join(self.folder, ".example_written")
        if not os.path.exists(marker):
            with open(os.path.join(self.folder, "example_plugin.py"), "w", encoding="utf-8") as f:
                f.write(EXAMPLE)
            open(marker, "w").close()  # don't recreate it if the user deletes it

    def _installed(self):
        """[(name, path, kind)] for every plugin on disk. kind: file | folder"""
        out = []
        if not os.path.isdir(self.folder):
            return out
        for fn in sorted(os.listdir(self.folder)):
            if fn.startswith((".", "_")):
                continue
            full = os.path.join(self.folder, fn)
            if fn.endswith(".py") and os.path.isfile(full):
                out.append((_safe_name(fn[:-3]), full, "file"))
            elif os.path.isdir(full):
                out.append((fn, full, "folder"))
        return out

    # -- loading ------------------------------------------------------
    def load_all(self):
        """(Re)load every enabled plugin. Returns a report string."""
        self.ensure_example()
        reg = self.registry()
        commands, loaded, errors, hooks, on_loads = {}, [], {}, {}, []
        for name, full, kind in self._installed():
            if reg.get(name, {}).get("disabled"):
                continue
            try:
                if kind == "file":
                    entry = full
                else:
                    man = read_manifest(full, name)
                    if _vtuple(man.get("min_nova", "0")) > _vtuple(__version__):
                        raise ValueError(f"needs KaiYou {man['min_nova']} (you have {__version__})")
                    entry = os.path.join(full, os.path.normpath(man["entry"]))
                    if full not in sys.path:
                        sys.path.insert(0, full)  # let multi-file plugins import their own modules
                modname = "nova_plugin_" + name.replace("-", "_")
                spec = importlib.util.spec_from_file_location(modname, entry)
                mod = importlib.util.module_from_spec(spec)
                sys.modules.pop(modname, None)
                spec.loader.exec_module(mod)
                cmds = getattr(mod, "COMMANDS", None)
                if not isinstance(cmds, dict):
                    raise ValueError("no COMMANDS dict")
                for cname, cspec in cmds.items():
                    cname = str(cname).lstrip("/").lower()
                    if not isinstance(cspec, dict) or not callable(cspec.get("run")):
                        raise ValueError(f"command '{cname}' needs a callable 'run'")
                    if cname in self.reserved:
                        errors[name] = f"/{cname} clashes with a built-in command (skipped)"
                        continue
                    if cname in commands:
                        errors[name] = f"/{cname} is already provided by {commands[cname]['plugin']} (skipped)"
                        continue
                    commands[cname] = {"usage": cspec.get("usage") or f"/{cname}",
                                       "desc": cspec.get("desc", ""), "run": cspec["run"], "plugin": name}
                if callable(getattr(mod, "on_idle", None)):
                    hooks[name] = mod.on_idle
                if callable(getattr(mod, "on_load", None)):
                    on_loads.append((name, mod.on_load))
                loaded.append(name)
            except Exception as e:
                errors[name] = f"{type(e).__name__}: {e}"
                log.warning("plugin %s failed:\n%s", name, traceback.format_exc())
        with self._lock:
            self.commands, self.loaded, self.errors, self.idle_hooks = commands, loaded, errors, hooks
        for name, fn in on_loads:
            threading.Thread(target=self._guard, args=(name, "on_load", fn), daemon=True,
                             name=f"plugin-{name}-load").start()
        return self.report()

    def _ctx(self):
        return self.ctx_factory() if self.ctx_factory else None

    def _guard(self, name, what, fn):
        try:
            fn(self._ctx())
        except Exception as e:
            self.errors[name] = f"{what}: {type(e).__name__}: {e}"
            log.warning("plugin %s %s failed:\n%s", name, what, traceback.format_exc())

    def run_idle(self, force=False):
        """Called from the learner's idle cycle. Hooks run at most every 10 min, each in its own
        thread; we wait at most IDLE_BUDGET seconds in total and skip hooks still running."""
        if not self.idle_hooks or (not force and time.time() - self._last_idle < IDLE_EVERY):
            return
        self._last_idle = time.time()
        started = []
        for name, fn in list(self.idle_hooks.items()):
            prev = self._idle_threads.get(name)
            if prev is not None and prev.is_alive():
                continue
            t = threading.Thread(target=self._guard, args=(name, "on_idle", fn), daemon=True,
                                 name=f"plugin-{name}-idle")
            self._idle_threads[name] = t
            t.start()
            started.append(t)
        deadline = time.time() + IDLE_BUDGET
        for t in started:
            t.join(max(0.0, deadline - time.time()))

    def run(self, name, args, ctx):
        """Run a plugin command; always yields strings, never raises (except Cancelled)."""
        cmd = self.commands.get(name)
        if not cmd:
            yield f"No plugin command /{name}."
            return
        try:
            out = cmd["run"](args, ctx)
            if out is None:
                return
            if isinstance(out, str):
                yield out
            else:
                for piece in out:
                    yield str(piece)
        except Exception as e:
            if type(e).__name__ == "Cancelled":
                raise
            log.warning("plugin command /%s failed:\n%s", name, traceback.format_exc())
            yield f"\nWarning: Plugin **{cmd['plugin']}** crashed in `/{name}`: {type(e).__name__}: {e}"

    # -- /plugin command ----------------------------------------------
    def command(self, args, ctx=None):
        sub, _, rest = args.strip().partition(" ")
        sub, rest = sub.lower(), rest.strip()
        yes = bool(re.search(r"(?:^|\s)yes$", rest, re.I))
        target = re.sub(r"(?:^|\s)yes$", "", rest, flags=re.I).strip()
        try:
            if sub in ("", "list", "ls"):
                return self.report()
            if sub == "reload":
                return "Reloaded.\n\n" + self.load_all()
            if sub == "install":
                return self.install(target, yes) if target else \
                    "Usage: `/plugin install <github url | owner/repo | url.zip | path>`"
            if sub == "update":
                return self.update(target, yes) if target else "Usage: `/plugin update <name>`"
            if sub in ("remove", "uninstall", "rm"):
                return self.remove(target, yes) if target else "Usage: `/plugin remove <name>`"
            if sub in ("disable", "enable"):
                return self.set_enabled(target, sub == "enable") if target else f"Usage: `/plugin {sub} <name>`"
            if sub == "new":
                return self.new(target) if target else "Usage: `/plugin new <name>`"
            if sub == "search":
                return self.search(target, ctx)
        except Exception as e:
            log.warning("/plugin %s failed:\n%s", sub, traceback.format_exc())
            return f"Warning: `/plugin {sub}` failed: {e}"
        return ("**/plugin** commands:\n- `/plugin list`\n"
                "- `/plugin install <github url | owner/repo | url.zip | path> [yes]`\n"
                "- `/plugin update <name> [yes]`\n- `/plugin remove <name> [yes]`\n- `/plugin enable|disable <name>`\n"
                "- `/plugin new <name>` — make your own from a template\n- `/plugin search <words>`\n"
                "- `/plugin reload`")

    def report(self):
        reg = self.registry()
        lines = [f"**Plugins** — folder `{self.folder}`"]
        installed = self._installed()
        if not installed:
            lines.append("No plugins yet. Try `/plugin new myplugin` or `/plugin install owner/repo`.")
        for name, full, kind in installed:
            info = reg.get(name, {})
            if info.get("disabled"):
                state = "disabled"
            elif name in self.loaded:
                state = ""
            elif name in self.errors:
                state = "Warning: error"
            else:
                state = "… not loaded"
            cmds = sorted(c for c, v in self.commands.items() if v["plugin"] == name)
            ver = f" v{info['version']}" if info.get("version") else ""
            src = f" — from `{info['source']}`" if info.get("source") else ""
            line = f"- {state} **{name}**{ver}{src}"
            if cmds:
                line += "\n  " + ", ".join(f"`/{c}`" for c in cmds)
            if name in self.errors:
                line += f"\n  Warning: {self.errors[name]}"
            if name in self.idle_hooks:
                line += "\n  (runs a background job while you're idle)"
            lines.append(line)
        lines.append("\n_`/plugin install owner/repo` · `/plugin new <name>` · `/plugin reload`_ — "
                     "Warning: plugins run code on your PC: only install from sources you trust.")
        return "\n".join(lines)

    # -- install / update / remove ------------------------------------
    def _stage(self):
        base = os.path.join(self.folder, ".staging")
        os.makedirs(base, exist_ok=True)
        return tempfile.mkdtemp(dir=base)

    def _preview(self, title, man, info, root, flags, confirm, extra=""):
        files = _files(root)
        size = _tree_size(root)
        ident = f"commit `{info['commit'][:12]}`" if info.get("commit") else (
            f"sha256 `{info['sha256'][:16]}…`" if info.get("sha256") else "local folder")
        listing = "\n".join(f"- `{f}`" for f in files[:25])
        if len(files) > 25:
            listing += f"\n- …and {len(files) - 25} more"
        out = [f"### {title}: {man['name']} v{man['version']}",
               man.get("description") or "_(no description)_",
               f"**Source:** `{info['source']}` ({ident})",
               f"**Files:** {len(files)} ({size / 1024:.0f} KB) — entry `{man['entry']}`",
               listing]
        if man.get("commands"):
            out.append("**Commands:** " + ", ".join(f"`/{c}`" for c in man["commands"]))
        if extra:
            out.append(extra)
        out.append(format_flags(flags))
        out.append("Warning: **Plugins run code on your PC with your permissions.** Only continue if you trust the source.")
        if confirm:
            out.append(f"Type `{confirm}` to go ahead.")
        return "\n\n".join(out)

    def install(self, src, yes=False):
        staging = self._stage()
        try:
            root, info, man = fetch(src, staging)
            name = man["name"]
            dest = os.path.join(self.folder, name)
            if os.path.exists(dest) or os.path.exists(dest + ".py"):
                return f"A plugin called **{name}** is already installed. Use `/plugin update {name}` instead."
            if _vtuple(man.get("min_nova", "0")) > _vtuple(__version__):
                return f"**{name}** needs KaiYou {man['min_nova']} — you have {__version__}."
            flags = scan_tree(root)
            th = tree_hash(root)
            key = ("install", src.strip())
            confirm = f"/plugin install {src.strip()} yes"
            if not yes:
                self._previews[key] = th
                return self._preview("Install preview", man, info, root, flags, confirm)
            if key in self._previews and self._previews[key] != th:
                self._previews[key] = th
                return ("Warning: **The plugin changed since you previewed it.** Review again:\n\n"
                        + self._preview("Install preview", man, info, root, flags, confirm))
            self._previews.pop(key, None)
            shutil.move(root, dest)
            reg = self.registry()
            reg[name] = {"source": info["source"], "kind": info["kind"], "commit": info.get("commit"),
                         "sha256": info.get("sha256"), "tree_hash": th, "version": man["version"],
                         "installed": time.time(), "disabled": False}
            self._save_registry(reg)
            self.load_all()
            cmds = sorted(c for c, v in self.commands.items() if v["plugin"] == name)
            msg = f"Installed **{name}** v{man['version']}."
            if cmds:
                msg += " New commands: " + ", ".join(f"`/{c}`" for c in cmds)
            if self.errors.get(name):
                msg += f"\n\nWarning: It loaded with a problem: {self.errors[name]}"
            if flags:
                msg += "\n\n" + format_flags(flags, limit=8)
            return msg
        finally:
            _rmtree(staging)

    def _find(self, name):
        name = _safe_name(name)
        for n, full, kind in self._installed():
            if n == name:
                return n, full, kind
        return None

    def update(self, name, yes=False):
        found = self._find(name)
        if not found:
            return f"No plugin called **{name}**. See `/plugin list`."
        name, full, kind = found
        info = self.registry().get(name, {})
        if not info.get("source") or info.get("kind") == "local":
            return f"**{name}** wasn't installed from a source, so there's nothing to update from."
        staging = self._stage()
        try:
            root, new_info, man = fetch(info["source"], staging)
            th = tree_hash(root)
            if th == info.get("tree_hash"):
                return f"**{name}** is already up to date."
            old_h = _file_hashes(full) if kind == "folder" else {}
            new_h = _file_hashes(root)
            added = sorted(set(new_h) - set(old_h))
            removed = sorted(set(old_h) - set(new_h))
            changed = sorted(f for f in set(new_h) & set(old_h) if new_h[f] != old_h[f])
            old_flags = {(f["file"], f["msg"]) for f in (scan_tree(full) if kind == "folder" else [])}
            new_flags = [f for f in scan_tree(root) if (f["file"], f["msg"]) not in old_flags]
            diff = [f"**Changes:** {len(added)} added, {len(changed)} changed, {len(removed)} removed"]
            for label, lst in (("+", added), ("~", changed), ("-", removed)):
                diff += [f"- {label} `{f}`" for f in lst[:15]]
            diff.append("**New risk flags in this version:**" if new_flags else "No new risk flags in this version.")
            key = ("update", name)
            confirm = f"/plugin update {name} yes"
            if not yes:
                self._previews[key] = th
                return self._preview("Update preview", man, new_info, root, new_flags, confirm, "\n".join(diff))
            if key in self._previews and self._previews[key] != th:
                self._previews[key] = th
                return ("Warning: **The plugin changed again since your preview.** Review again:\n\n"
                        + self._preview("Update preview", man, new_info, root, new_flags, confirm, "\n".join(diff)))
            self._previews.pop(key, None)
            self._to_trash(full, name)
            shutil.move(root, os.path.join(self.folder, name))
            reg = self.registry()
            reg[name] = dict(info, commit=new_info.get("commit"), sha256=new_info.get("sha256"), tree_hash=th,
                             version=man["version"], updated=time.time())
            self._save_registry(reg)
            self.load_all()
            return f"Updated **{name}** to v{man['version']} (old version kept in `.trash`)."
        finally:
            _rmtree(staging)

    def _to_trash(self, full, name):
        trash = os.path.join(self.folder, ".trash")
        os.makedirs(trash, exist_ok=True)
        ext = ".py" if full.endswith(".py") else ""
        dest = os.path.join(trash, f"{name}-{time.strftime('%Y%m%d-%H%M%S')}{ext}")
        n = 1
        while os.path.exists(dest):
            dest = os.path.join(trash, f"{name}-{time.strftime('%Y%m%d-%H%M%S')}-{n}{ext}")
            n += 1
        shutil.move(full, dest)
        return dest

    def remove(self, name, yes=False):
        found = self._find(name)
        if not found:
            return f"No plugin called **{name}**. See `/plugin list`."
        name, full, _ = found
        if not yes:
            return (f"Remove **{name}**? It will be moved to `{os.path.join(self.folder, '.trash')}` "
                    f"(not deleted). Type `/plugin remove {name} yes` to confirm.")
        dest = self._to_trash(full, name)
        reg = self.registry()
        reg.pop(name, None)
        self._save_registry(reg)
        self.load_all()
        return f"Removed **{name}** (moved to `{dest}`)."

    def set_enabled(self, name, enabled):
        found = self._find(name)
        if not found:
            return f"No plugin called **{name}**. See `/plugin list`."
        name = found[0]
        reg = self.registry()
        reg.setdefault(name, {})["disabled"] = not enabled
        self._save_registry(reg)
        self.load_all()
        return f"{'Enabled' if enabled else 'Disabled'} **{name}**."

    def new(self, name):
        name = _safe_name(name)
        dest = os.path.join(self.folder, name)
        if os.path.exists(dest) or os.path.exists(dest + ".py"):
            return f"**{name}** already exists."
        os.makedirs(dest)
        man = {"name": name, "version": "0.1", "description": f"My {name} plugin", "entry": "main.py",
               "commands": [name, f"{name}-brainstorm"], "min_nova": "1.0"}
        with open(os.path.join(dest, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(man, f, indent=2)
        with open(os.path.join(dest, "main.py"), "w", encoding="utf-8") as f:
            f.write(TEMPLATE_MAIN.replace("NAME", name))
        reg = self.registry()
        reg[name] = {"source": None, "kind": "local", "version": "0.1", "installed": time.time(), "disabled": False}
        self._save_registry(reg)
        self.load_all()
        return (f"Created **{name}** in `{dest}`.\n\nEdit `main.py` there, then type `/plugin reload`. "
                f"Try it now: `/{name} hi`")

    def search(self, q, ctx=None):
        url = ctx.cfg.get("plugin_index_url") if ctx is not None else ""
        if not url:
            return ("No plugin index set. An index is just a JSON list like "
                    "`[{\"name\": \"…\", \"url\": \"https://github.com/owner/repo\", \"description\": \"…\"}]` — "
                    "put its https URL in Settings → `plugin_index_url`. Meanwhile install any repo with "
                    "`/plugin install owner/repo`.")
        if not url.lower().startswith("https://"):
            return "The plugin index URL must start with https://"
        req = urllib.request.Request(url, headers={"User-Agent": f"KaiYou-plugin-manager/{__version__}"})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read(2 * 1024 * 1024).decode("utf-8"))
        words = q.lower().split()
        hits = [p for p in data if isinstance(p, dict) and
                all(w in (str(p.get("name", "")) + " " + str(p.get("description", ""))).lower() for w in words)]
        if not hits:
            return f"No plugins in the index match “{q}”."
        return "**Plugin index results**\n\n" + "\n".join(
            f"- **{p.get('name')}** — {p.get('description', '')}\n  `/plugin install {p.get('url')}`"
            for p in hits[:30])
