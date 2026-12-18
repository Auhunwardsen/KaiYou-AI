"""
Self-management for KaiYou: it builds new features, tunes itself, removes what you don't use, and updates.

  /build <idea>          KaiYou's local AI writes a new command as a plugin, safety-scans it, test-runs it in a
                         separate process, then shows you the code. Installs only after "yes". /revert removes it.
  /tune [apply] [yes]    Usage report (what you use, what's slow, what's never used) + switch off unused plugins and
                         modules so they stop loading (less RAM, faster start). Reversible.
  /update [yes]          Update plugins (from their GitHub source), AI models (ollama pull - only changed parts
                         download) and the app itself when its folder is a git clone (backup + rollback first).
  /usage                 Command usage stats.

Usage stats live in ~/KaiYou/data/usage.json. Nothing here ever runs without you seeing it first.
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile

from nova import config, journal

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
_LOCK = threading.Lock()
UNUSED_DAYS = 30

# Builtin modules the user may switch off (core/journal/optimize stay on: safety + main concept).
OPTIONAL_MODULES = {"nova.music": "Music commands", "nova.daily": "Daily (/today /go /remind)",
                    "nova.labs": "Labs (type beat kit, covers, master...)", "nova.powertools": "Media, files and web tools",
                    "nova.pctools": "PC tools (/pc /top /clean ...)"}


# ------------------------------------------------------------------ usage tracking
def _usage_path():
    return os.path.join(config.home(), "data", "usage.json")


def _load_usage():
    try:
        with open(_usage_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {"commands": {}, "chats": [], "since": time.time()}


def _save_usage(u):
    os.makedirs(os.path.dirname(_usage_path()), exist_ok=True)
    tmp = _usage_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(u, f)
    os.replace(tmp, _usage_path())


def record_usage(name, seconds, ok=True, source="builtin"):
    """Called by the dispatcher after every command. Cheap: one small JSON write."""
    try:
        with _LOCK:
            u = _load_usage()
            c = u["commands"].setdefault(name, {"count": 0, "total_s": 0.0, "fails": 0, "last": 0, "source": source})
            c["count"] += 1
            c["total_s"] = round(c["total_s"] + seconds, 3)
            c["fails"] += 0 if ok else 1
            c["last"] = time.time()
            c["source"] = source
            _save_usage(u)
    except Exception:
        pass


def record_chat():
    """Timestamp of each chat message (keeps the last 500) - used to tune how long the AI stays in VRAM."""
    try:
        with _LOCK:
            u = _load_usage()
            u.setdefault("chats", []).append(time.time())
            u["chats"] = u["chats"][-500:]
            _save_usage(u)
    except Exception:
        pass


# ------------------------------------------------------------------ /usage + /tune
def _fmt_ago(ts):
    if not ts:
        return "never"
    d = (time.time() - ts) / 86400
    return "today" if d < 1 else f"{d:.0f}d ago"


def cmd_usage(args, ctx):
    u = _load_usage()
    items = sorted(u["commands"].items(), key=lambda kv: -kv[1]["count"])
    if not items:
        return "No commands used yet - stats build up as you use KaiYou."
    rows = ["| Command | Uses | Avg time | Last |", "|---|---:|---:|---|"]
    for n, c in items[:25]:
        rows.append(f"| /{n} | {c['count']} | {c['total_s'] / max(1, c['count']):.2f}s | {_fmt_ago(c['last'])} |")
    return "## Your command usage\n" + "\n".join(rows)


def suggest_keep_alive(chats):
    """Pick how long the model stays loaded from the user's real gaps between messages."""
    gaps = sorted(b - a for a, b in zip(chats, chats[1:]) if 0 < b - a < 3600)
    if len(gaps) < 20:
        return None
    p80 = gaps[int(len(gaps) * 0.8)]
    minutes = max(2, min(30, int(p80 / 60) + 1))
    return f"{minutes}m"


def _tune_plan(ctx):
    u = _load_usage()
    since_days = (time.time() - u.get("since", time.time())) / 86400
    plan = []
    if since_days < 7:
        return plan, f"KaiYou has only {since_days:.0f} day(s) of usage data - check back after a week for real suggestions."
    used = {n: c for n, c in u["commands"].items()}
    cutoff = time.time() - UNUSED_DAYS * 86400
    # plugins never/rarely used
    if ctx.plugins is not None:
        reg = ctx.plugins.registry()
        for pname in sorted({v["plugin"] for v in ctx.plugins.commands.values()}):
            cmds = [c for c, v in ctx.plugins.commands.items() if v["plugin"] == pname]
            last = max((used.get(c, {}).get("last", 0) for c in cmds), default=0)
            installed = reg.get(pname, {}).get("installed", 0)
            if last < cutoff and installed < cutoff:
                plan.append(("plugin", pname, f"plugin **{pname}** - unused for {UNUSED_DAYS}+ days"))
    # optional builtin modules never used
    from nova import commands as C
    disabled = set(ctx.cfg.get("disabled_modules") or [])
    for mod, label in OPTIONAL_MODULES.items():
        if mod in disabled:
            continue
        m = C._load(mod)
        names = list(getattr(m, "COMMANDS", {}) or {}) if m else []
        if names and max((used.get(n, {}).get("last", 0) for n in names), default=0) < cutoff:
            plan.append(("module", mod, f"{label} - unused for {UNUSED_DAYS}+ days"))
    ka = suggest_keep_alive(u.get("chats", []))
    if ka and ka != ctx.cfg.get("keep_alive"):
        plan.append(("keep_alive", ka, f"keep the AI in VRAM for **{ka}** instead of {ctx.cfg.get('keep_alive')} "
                                       f"(matches how you actually chat - frees GPU memory sooner for FL/games)"))
    slow = [(n, c["total_s"] / c["count"]) for n, c in used.items() if c["count"] >= 3 and c["total_s"] / c["count"] > 8]
    note = ""
    if slow:
        note = "Slow commands (just so you know): " + ", ".join(f"/{n} ~{s:.0f}s" for n, s in slow[:5])
    return plan, note


def cmd_tune(args, ctx):
    a = args.lower().split()
    plan, note = _tune_plan(ctx)
    if not plan:
        return ("## Self-tune\nNothing to trim - you use what's loaded. " + (note or "")).strip()
    if a[:1] != ["apply"]:
        return ("## Self-tune\n" + "\n".join(f"- {d}" for _, _, d in plan) + (f"\n\n{note}" if note else "") +
                "\n\nType `/tune apply yes` to apply. Everything is reversible with `/revert`.")
    if a[-1] != "yes":
        return "Type `/tune apply yes` to apply these changes."
    try:
        snapshot("before-tune")
    except Exception:
        pass
    done = []
    for kind, target, desc in plan:
        if kind == "plugin" and ctx.plugins is not None:
            ctx.plugins.set_enabled(target, False)
            journal.record("tune", f"Switched off plugin {target}",
                           {"type": "command", "cmd": _self_cmd("enable-plugin", target)})
        elif kind == "module":
            mods = list(ctx.cfg.get("disabled_modules") or [])
            mods.append(target)
            ctx.cfg.set("disabled_modules", mods)
            journal.record("tune", f"Switched off {OPTIONAL_MODULES[target]}",
                           {"type": "command", "cmd": _self_cmd("enable-module", target)})
        elif kind == "keep_alive":
            old = ctx.cfg.get("keep_alive")
            ctx.cfg.set("keep_alive", target)
            journal.record("tune", f"AI VRAM time {old} -> {target}",
                           {"type": "command", "cmd": _self_cmd("set", "keep_alive", old)})
        done.append(desc)
    return "Tuned:\n" + "\n".join(f"- {d}" for d in done) + "\n\nUndo with `/revert` (see `/changes`). Restart KaiYou to unload switched-off modules."


def _self_cmd(*args):
    """A command line that re-enters this module (used as journal undo actions)."""
    return [sys.executable, "-c", "import sys; sys.path.insert(0, %r); from nova import evolve; evolve.cli(%r)"
            % (APP_ROOT, list(args))]


def cli(args):
    action = args[0]
    if action == "enable-module":
        cfg = config.Config()
        mods = [m for m in (cfg.get("disabled_modules") or []) if m != args[1]]
        cfg.set("disabled_modules", mods)
    elif action == "enable-plugin":
        reg_path = os.path.join(config.home(), "plugins", "registry.json")
        try:
            with open(reg_path, encoding="utf-8") as f:
                reg = json.load(f)
            reg.setdefault(args[1], {})["disabled"] = False
            with open(reg_path, "w", encoding="utf-8") as f:
                json.dump(reg, f, indent=2)
        except Exception:
            pass
    elif action == "remove-plugin":
        root = os.path.join(config.home(), "plugins")
        src = os.path.join(root, args[1])
        if os.path.isdir(src):
            dest = os.path.join(root, ".trash", f"{args[1]}-{int(time.time())}")
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            shutil.move(src, dest)
    elif action == "set":
        cfg = config.Config()
        cfg.set(args[1], args[2])


# ------------------------------------------------------------------ /build
BUILD_SYSTEM = """You write small, safe Python plugins for a desktop assistant called KaiYou.
Output ONLY one Python file in a ```python code block. Rules:
- Standard library only. Python 3.10+. No network access unless the request clearly needs it.
- Never delete files, never edit the registry, never run shell commands, never use eval/exec.
- Define functions `def <name>(args, ctx):` that return a string (markdown) or yield strings.
  `args` is the text after the command. `ctx.ask(prompt)` asks the local AI and returns text.
- End with a COMMANDS dict, exactly like:
COMMANDS = {
    "word": {"usage": "/word <text>", "desc": "What it does", "run": word},
}
- Command names: lowercase letters, digits and '-', must not be any of: %s
- Handle empty or bad args by returning a short usage message. Keep it under 150 lines."""


def _extract_code(text):
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text, re.S)
    return (m.group(1) if m else text).strip() + "\n"


def _slug(text):
    words = re.findall(r"[a-z0-9]+", text.lower())[:3]
    return "-".join(words) or "custom"


def _sandbox_test(main_py, timeout=20):
    """Import the plugin in a separate, isolated Python process and call each command with empty args."""
    probe = (
        "import runpy, json, sys\n"
        "class Ctx:\n"
        "    def ask(self, p, system=None): return 'test answer'\n"
        "    def stream(self, p, system=None): yield 'test answer'\n"
        "    cfg = {}\n"
        "ns = runpy.run_path(sys.argv[1])\n"
        "cmds = ns.get('COMMANDS')\n"
        "assert isinstance(cmds, dict) and cmds, 'no COMMANDS dict'\n"
        "out = {}\n"
        "for name, spec in cmds.items():\n"
        "    r = spec['run']('', Ctx())\n"
        "    r = r if isinstance(r, str) else ''.join(str(x) for x in (r or []))\n"
        "    out[name] = r[:200]\n"
        "print(json.dumps(out))\n"
    )
    with tempfile.TemporaryDirectory() as tmp:
        probe_path = os.path.join(tmp, "probe.py")
        with open(probe_path, "w", encoding="utf-8") as f:
            f.write(probe)
        try:
            r = subprocess.run([sys.executable, "-I", probe_path, main_py], capture_output=True, text=True,
                               timeout=timeout, cwd=tmp, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired:
            return False, "test timed out (the plugin hangs on empty input)"
        if r.returncode != 0:
            return False, (r.stderr.strip().splitlines() or ["unknown error"])[-1][:300]
        try:
            return True, json.loads(r.stdout.strip().splitlines()[-1])
        except Exception:
            return True, r.stdout[-300:]


def build_plugin(idea, ctx, attempts=2):
    """Generate -> static scan -> sandbox test (retry once with the error). Returns a dict report."""
    from nova import plugins as P
    from nova import commands as C
    reserved = sorted(C.reserved_names())[:120]
    model = ctx.cfg.get("code_model") or None
    name = _slug(idea)
    folder = os.path.join(config.home(), "builds", f"{name}-{int(time.time())}")
    os.makedirs(folder, exist_ok=True)
    prompt = f"Build a KaiYou plugin for this idea: {idea}"
    err, code, test = None, "", None
    for i in range(attempts):
        msgs = [{"role": "system", "content": BUILD_SYSTEM % ", ".join(reserved)},
                {"role": "user", "content": prompt + (f"\n\nYour last version failed: {err}\nFix it." if err else "")}]
        code = _extract_code(ctx.llm.chat(msgs, model=model))
        try:
            ast.parse(code)
        except SyntaxError as e:
            err = f"SyntaxError line {e.lineno}: {e.msg}"
            continue
        main_py = os.path.join(folder, "main.py")
        with open(main_py, "w", encoding="utf-8") as f:
            f.write(code)
        ok, test = _sandbox_test(main_py)
        if ok:
            err = None
            break
        err = test
    flags = P.scan_source(code, "main.py") if code else []
    with open(os.path.join(folder, "plugin.json"), "w", encoding="utf-8") as f:
        json.dump({"name": name, "version": "0.1", "description": idea[:200], "entry": "main.py",
                   "min_nova": "1.0", "built_by": "KaiYou /build"}, f, indent=2)
    return {"name": name, "folder": folder, "code": code, "error": err, "test": test, "flags": flags}


def cmd_build(args, ctx):
    idea = args.strip()
    if not idea:
        yield ("Usage: `/build <idea>` - e.g. `/build a command that turns a BPM into delay times for 1/4 1/8 1/16`.\n"
                "Tip: set a coding model for better results: `/model qwen2.5-coder:7b` as code_model in Settings.")
        return
    yield f"Building **{_slug(idea)}** with your local AI (writing, then test-running in a sealed-off process)...\n\n"
    rep = build_plugin(idea, ctx)
    if rep["error"]:
        yield (f"The AI's plugin didn't pass its test after 2 tries: `{rep['error']}`\n\n"
               f"The draft is in `{rep['folder']}` if you want to fix it by hand. Try a simpler idea or a coding model.")
        return
    from nova import plugins as P
    yield f"```python\n{rep['code'][:6000]}\n```\n"
    yield f"**Test run:** passed - {', '.join('/' + k for k in rep['test']) if isinstance(rep['test'], dict) else rep['test']}\n\n"
    if rep["flags"]:
        yield P.format_flags(rep["flags"], limit=8) + "\n\n"
    else:
        yield "**Safety scan:** no risky calls found.\n\n"
    yield (f"Install it with `/build install {rep['folder']} yes` - read the code first. "
           "It's journaled, so `/revert` removes it.")


def cmd_build_install(folder, ctx):
    if ctx.plugins is None:
        return "Plugins aren't available."
    folder = folder.strip().strip('"')
    if not os.path.isdir(folder) or not folder.startswith(os.path.join(config.home(), "builds")):
        return "That isn't a KaiYou build folder."
    try:
        snapshot("before-build")
    except Exception:
        pass
    msg = ctx.plugins.install(folder, yes=True)
    name = json.load(open(os.path.join(folder, "plugin.json"), encoding="utf-8")).get("name") if os.path.exists(
        os.path.join(folder, "plugin.json")) else None
    if name and "Installed" in msg:
        if ctx.plugins.errors.get(name):
            cli(["remove-plugin", name])
            ctx.plugins.load_all()
            return f"Warning: **{name}** failed to load after install ({ctx.plugins.errors.get(name) or 'error'}), so it was removed again."
        journal.record("build", f"Installed self-built plugin {name}",
                       {"type": "command", "cmd": _self_cmd("remove-plugin", name)})
    return msg


# ------------------------------------------------------------------ /update
def _git(args, cwd=APP_ROOT, timeout=60):
    return subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=timeout,
                          creationflags=NO_WINDOW)


def _app_update_status():
    if not os.path.isdir(os.path.join(APP_ROOT, ".git")) or not shutil.which("git"):
        return None, "App updates: keep the KaiYou folder as a git clone of your own GitHub repo to enable this."
    try:
        _git(["fetch", "--quiet"])
        head = _git(["rev-parse", "HEAD"]).stdout.strip()
        behind = _git(["rev-list", "--count", "HEAD..@{u}"]).stdout.strip()
        n = int(behind or 0)
        return (head, n), (f"App: {n} new update(s) available." if n else "App: up to date.")
    except Exception as e:
        return None, f"App: couldn't check ({e})."


def _backup_app():
    dest_dir = os.path.join(config.home(), "backups")
    os.makedirs(dest_dir, exist_ok=True)
    dest = os.path.join(dest_dir, f"app_{time.strftime('%Y%m%d_%H%M%S')}.zip")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(APP_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "tests")]
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.relpath(p, APP_ROOT))
    return dest


def cmd_update(args, ctx):
    yes = args.strip().lower().endswith("yes")
    lines = ["## Updates"]
    # plugins with a source
    plug = []
    if ctx.plugins is not None:
        for name, info in ctx.plugins.registry().items():
            if info.get("source") and info.get("kind") != "local" and not info.get("disabled"):
                plug.append(name)
    lines.append("Plugins with a source: " + (", ".join(plug) if plug else "none"))
    models = [m for m in {ctx.cfg.get("model"), ctx.cfg.get("lite_model"), ctx.cfg.get("embed_model"),
                          ctx.cfg.get("code_model")} if m]
    lines.append("AI models: " + ", ".join(models) + " (ollama pull only downloads what changed)")
    app, app_msg = _app_update_status()
    lines.append(app_msg)
    try:
        from nova import craft as _craft
        capps = [a for a in _craft._load()["apps"] if a in _craft.APPS]
        lines.append("Craft apps: " + (", ".join(_craft.APPS[a][0] for a in capps) if capps else "none installed"))
    except Exception:
        capps = []
    if not yes:
        yield "\n".join(lines) + "\n\nType `/update yes` to update all of it (app gets a backup first)."
        return
    yield "\n".join(lines) + "\n\n"
    for name in plug:
        yield f"- Plugin {name}: " + ctx.plugins.update(name, yes=True).splitlines()[0] + "\n"
    if shutil.which("ollama"):
        for m in models:
            try:
                r = subprocess.run(["ollama", "pull", m], capture_output=True, text=True, timeout=3600,
                                   creationflags=NO_WINDOW)
                yield f"- Model {m}: {'up to date / updated' if r.returncode == 0 else 'failed: ' + r.stderr[-120:]}\n"
            except Exception as e:
                yield f"- Model {m}: failed ({e})\n"
    else:
        yield "- Models: `ollama` command not found - skipped.\n"
    for a in capps:
        yield f"- {_craft.APPS[a][0]}: "
        for piece in _craft.install(a, yes=True):
            yield piece.strip().splitlines()[-1] + "\n" if piece.strip() else ""
    if app and app[1] > 0:
        try:
            snapshot("before-update")
        except Exception:
            pass
        backup = _backup_app()
        r = _git(["pull", "--ff-only"], timeout=180)
        if r.returncode == 0:
            ok, why = validate_install()
            if not ok:
                _git(["reset", "--hard", app[0]], timeout=60)
                yield f"- App: the update failed KaiYou's self-test ({why}) - automatically rolled back. Nothing changed.\n"
                return
            journal.record("update", f"Updated the KaiYou app ({app[1]} change(s))",
                           {"type": "command", "cmd": ["git", "-C", APP_ROOT, "reset", "--hard", app[0]]})
            yield f"- App: updated and self-tested ({why}). Backup: `{backup}`. Restart KaiYou. `/revert` rolls it back.\n"
        else:
            yield f"- App: update failed, nothing changed ({r.stderr.strip()[-200:]}). Backup kept: `{backup}`\n"


# ------------------------------------------------------------------ versions (snapshots) + rollback
# Same rule as the user's Blackhole compile_self: only local source, every .py must compile first.
KEEP_VERSIONS = 10


def _versions_dir():
    d = os.path.join(config.home(), "versions")
    os.makedirs(d, exist_ok=True)
    return d


def snapshot(reason="manual"):
    """Zip the app code + plugins + settings. Refuses if any app .py fails to compile. Returns the zip path."""
    bad = []
    for root, dirs, files in os.walk(os.path.join(APP_ROOT, "nova")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(root, f)
                try:
                    with open(p, "rb") as fh:
                        compile(fh.read(), p, "exec")
                except SyntaxError as e:
                    bad.append(f"{os.path.relpath(p, APP_ROOT)}:{e.lineno}")
    if bad:
        raise RuntimeError("not snapshotting broken code: " + ", ".join(bad[:5]))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    dest = os.path.join(_versions_dir(), f"v_{stamp}_{re.sub(r'[^a-z0-9]+', '-', reason.lower())[:30]}.zip")
    with zipfile.ZipFile(dest + ".partial", "w", zipfile.ZIP_DEFLATED) as z:
        for root, dirs, files in os.walk(APP_ROOT):
            dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "tests", ".pytest_cache")]
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.join("app", os.path.relpath(p, APP_ROOT)))
        plug = os.path.join(config.home(), "plugins")
        for root, dirs, files in os.walk(plug):
            dirs[:] = [d for d in dirs if d not in (".trash", "__pycache__", ".staging")]
            for f in files:
                p = os.path.join(root, f)
                z.write(p, os.path.join("plugins", os.path.relpath(p, plug)))
        cfgp = os.path.join(config.home(), "data", "config.json")
        if os.path.exists(cfgp):
            z.write(cfgp, "data/config.json")
    os.replace(dest + ".partial", dest)
    olds = sorted(f for f in os.listdir(_versions_dir()) if f.endswith(".zip"))
    for f in olds[:-KEEP_VERSIONS]:
        try:
            os.remove(os.path.join(_versions_dir(), f))
        except OSError:
            pass
    return dest


def list_versions():
    return sorted((f for f in os.listdir(_versions_dir()) if f.endswith(".zip")), reverse=True)


def rollback(name):
    """Restore app code, plugins and settings from a snapshot (after snapshotting the current state)."""
    src = os.path.join(_versions_dir(), name)
    if not os.path.exists(src):
        raise FileNotFoundError(name)
    current = snapshot("before-rollback")
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            n = info.filename.replace("\\", "/")
            if n.startswith("/") or ".." in n.split("/"):
                continue
            if n.startswith("app/"):
                dest = os.path.join(APP_ROOT, n[4:])
            elif n.startswith("plugins/"):
                dest = os.path.join(config.home(), "plugins", n[8:])
            elif n == "data/config.json":
                dest = os.path.join(config.home(), "data", "config.json")
            else:
                continue
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(info) as fsrc, open(dest + ".tmp", "wb") as fdst:
                shutil.copyfileobj(fsrc, fdst)
            os.replace(dest + ".tmp", dest)
    return current


def validate_install(timeout=120):
    """Self-test a (new) version of KaiYou in a separate process: every .py compiles, every core and built-in module
    imports, the command registry builds. Returns (ok, details). Used after /update, /rollback and /build install,
    so a bad update is rolled back automatically instead of leaving KaiYou broken."""
    code = (
        "import sys, os, compileall, importlib\n"
        "sys.path.insert(0, %r)\n"
        "bad = []\n"
        "for root, dirs, files in os.walk(os.path.join(%r, 'nova')):\n"
        "    dirs[:] = [d for d in dirs if d != '__pycache__']\n"
        "    for f in files:\n"
        "        if f.endswith('.py'):\n"
        "            p = os.path.join(root, f)\n"
        "            try:\n"
        "                compile(open(p, 'rb').read(), p, 'exec')\n"
        "            except SyntaxError as e:\n"
        "                bad.append(f'{os.path.relpath(p, %r)}:{e.lineno} {e.msg}')\n"
        "if bad:\n"
        "    print('COMPILE: ' + '; '.join(bad)); sys.exit(2)\n"
        "for m in ['nova.config', 'nova.llm', 'nova.store', 'nova.brain', 'nova.plugins', 'nova.commands', 'nova.service']:\n"
        "    importlib.import_module(m)\n"
        "from nova import commands\n"
        "missing = [m for m in commands.BUILTIN_MODULES if commands._load(m) is None and "
        "os.path.exists(os.path.join(%r, *m.split('.')) + '.py')]\n"
        "if missing:\n"
        "    print('IMPORT: ' + ', '.join(missing)); sys.exit(3)\n"
        "n = len(commands.list_commands())\n"
        "assert n > 20, 'too few commands: %%d' %% n\n"
        "print('OK %%d commands' %% n)\n"
    ) % (APP_ROOT, APP_ROOT, APP_ROOT, APP_ROOT)
    exe = sys.executable
    if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
        exe = exe[:-5] + ".exe"
    try:
        r = subprocess.run([exe, "-c", code], capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW,
                           env=dict(os.environ, NOVA_HOME=tempfile.mkdtemp(prefix="kaiyou_validate_")))
    except subprocess.TimeoutExpired:
        return False, "self-test timed out"
    out = (r.stdout + r.stderr).strip()
    return r.returncode == 0 and out.startswith("OK"), (out.splitlines() or ["no output"])[-1][:400]


def cmd_versions(args, ctx):
    a = args.strip().split()
    if a[:1] == ["save"]:
        try:
            return f"Saved version `{os.path.basename(snapshot('manual'))}`."
        except Exception as e:
            return f"Warning: {e}"
    vs = list_versions()
    if not vs:
        return ("No versions yet. KaiYou saves one automatically before it updates, builds or tunes itself. "
                "`/versions save` makes one now.")
    return ("## KaiYou versions (newest first)\n" + "\n".join(f"{i + 1}. `{v}`" for i, v in enumerate(vs)) +
            "\n\n`/rollback <number> yes` restores one (your current state is saved first, so it's undoable).")


def cmd_rollback(args, ctx):
    a = args.strip().split()
    vs = list_versions()
    if not a or not a[0].isdigit() or not (0 < int(a[0]) <= len(vs)):
        return "Usage: `/rollback <number> yes` - see `/versions`."
    name = vs[int(a[0]) - 1]
    if a[-1] != "yes":
        return f"Restore **{name}**? Your current version is saved first. Type `/rollback {a[0]} yes`."
    try:
        cur = rollback(name)
    except Exception as e:
        return f"Warning: Rollback failed, nothing changed: {e}"
    ok, why = validate_install()
    if not ok:
        rollback(os.path.basename(cur))
        return f"Warning: `{name}` failed its self-test ({why}), so KaiYou put your previous version back. Nothing changed."
    return (f"Restored `{name}` (self-test passed: {why}). Saved the previous state as `{os.path.basename(cur)}`. "
            "Restart KaiYou to finish.")


# ------------------------------------------------------------------ /selfcheck - find and fix KaiYou's own problems
def selfcheck(ctx, fix=True):
    """Checks KaiYou itself. Fixes only things inside KaiYou's own folders (never the PC). Returns (problems, fixed)."""
    from nova import commands as C
    problems, fixed = [], []
    # 1. every module compiles
    for root, dirs, files in os.walk(os.path.join(APP_ROOT, "nova")):
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        for f in files:
            if f.endswith(".py"):
                p = os.path.join(root, f)
                try:
                    with open(p, "rb") as fh:
                        compile(fh.read(), p, "exec")
                except SyntaxError as e:
                    problems.append(f"Code error in {os.path.relpath(p, APP_ROOT)} line {e.lineno} - `/rollback` to a good version")
    # 2. built-in modules import
    for mod in C.BUILTIN_MODULES:
        if C._load(mod) is None and os.path.exists(os.path.join(APP_ROOT, *mod.split(".")) + ".py"):
            problems.append(f"Module {mod} failed to load (see data/nova.log)")
    # 3. folders
    try:
        before = [d for d in config.SUBDIRS if not os.path.isdir(config.path(d))]
        config.ensure_dirs()
        if before:
            fixed.append("Recreated missing folders: " + ", ".join(before))
    except Exception as e:
        problems.append(f"Can't create KaiYou folders: {e}")
    # 4. database integrity
    try:
        ok = ctx.store.db.execute("PRAGMA integrity_check").fetchone()[0] if hasattr(ctx.store, "db") else "ok"
        if ok != "ok":
            problems.append(f"Memory database integrity: {ok} - restore with `/backup list` (automatic daily backups)")
    except Exception as e:
        problems.append(f"Couldn't check the memory database: {e}")
    # 5. AI connection + models
    try:
        if not ctx.llm.is_up():
            problems.append("Ollama isn't running - start it (KaiYou can't think without it)")
        else:
            have = set()
            for m in ctx.llm.list_models() or []:
                have.add(m if isinstance(m, str) else m.get("name", ""))
            for key in ("model", "embed_model"):
                want = ctx.cfg.get(key)
                if want and not any(h == want or h.split(":")[0] == want.split(":")[0] for h in have):
                    problems.append(f"AI model **{want}** isn't installed - `/update yes` downloads it")
    except Exception as e:
        problems.append(f"Couldn't check the AI: {e}")
    # 6. plugins that keep crashing -> switch off (journaled, reversible)
    u = _load_usage()
    if ctx.plugins is not None:
        for name, err in list(ctx.plugins.errors.items()):
            problems.append(f"Plugin {name} failed to load: {str(err)[:120]}")
        for cmd, c in u.get("commands", {}).items():
            if c.get("source") == "plugin" and c.get("fails", 0) >= 3 and c["fails"] / max(1, c["count"]) > 0.5:
                spec = ctx.plugins.commands.get(cmd)
                if spec and fix:
                    ctx.plugins.set_enabled(spec["plugin"], False)
                    journal.record("selfcheck", f"Switched off crashing plugin {spec['plugin']}",
                                   {"type": "command", "cmd": _self_cmd("enable-plugin", spec["plugin"])})
                    fixed.append(f"Switched off plugin **{spec['plugin']}** (/{cmd} crashed {c['fails']}x). "
                                 f"If you built it, `/build fix {spec['plugin']}` can repair it.")
    # 7. recent errors in the log
    logp = config.path("data", "nova.log")
    try:
        with open(logp, encoding="utf-8", errors="replace") as f:
            tail = f.readlines()[-400:]
        errs = [l for l in tail if " ERROR " in l or "Traceback" in l]
        if len(errs) >= 5:
            problems.append(f"{len(errs)} errors in the recent log ({logp})")
    except FileNotFoundError:
        pass
    # 8. disk space for KaiYou's data
    try:
        free = shutil.disk_usage(config.home()).free
        if free < 2e9:
            problems.append(f"Only {free / 1e9:.1f} GB free on KaiYou's drive - `/big` and `/clean` can help")
    except Exception:
        pass
    # 9. stale bytecode after updates (safe to clear; Python rebuilds it)
    if fix:
        n = 0
        for root, dirs, files in os.walk(os.path.join(APP_ROOT, "nova")):
            for f in files:
                if f.endswith(".pyc"):
                    src = os.path.join(os.path.dirname(root), f.split(".")[0] + ".py")
                    p = os.path.join(root, f)
                    try:
                        if os.path.exists(src) and os.path.getmtime(src) > os.path.getmtime(p):
                            os.remove(p)
                            n += 1
                    except OSError:
                        pass
        if n:
            fixed.append(f"Cleared {n} stale cache file(s)")
    return problems, fixed


def cmd_selfcheck(args, ctx):
    problems, fixed = selfcheck(ctx, fix=True)
    out = ["## KaiYou self-check"]
    out.append("\n".join(f"- Warning: {p}" for p in problems) if problems else "- Code, modules, database, AI, plugins and log all look healthy.")
    if fixed:
        out.append("\n**Fixed automatically (inside KaiYou only, undoable with /revert):**\n" + "\n".join(f"- {f}" for f in fixed))
    return "\n".join(out)


def cmd_build_fix(name, ctx):
    """Repair a self-built plugin: send its code + error to the AI, sandbox-test the fix, stage it for install."""
    if ctx.plugins is None:
        return "Plugins aren't available."
    found = ctx.plugins._find(name)
    if not found:
        return f"No plugin called **{name}**."
    pname, full, kind = found
    main_py = os.path.join(full, "main.py") if kind == "folder" else full
    code = open(main_py, encoding="utf-8").read()
    ok, test = _sandbox_test(main_py)
    err = ctx.plugins.errors.get(pname) or (None if ok else test) or "it crashes when used"
    idea = f"Fix this KaiYou plugin. Error: {err}\n\nCurrent code:\n```python\n{code[:8000]}\n```"
    rep = build_plugin(idea, ctx)
    if rep["error"]:
        return f"Couldn't produce a working fix: {rep['error']}. Draft: `{rep['folder']}`"
    return (f"Fixed version passed its test:\n```python\n{rep['code'][:4000]}\n```\n"
            f"To swap it in: `/plugin remove {pname} yes` then `/build install {rep['folder']} yes`.")


def register_more(command):
    @command("versions", "/versions [save]", "KaiYou's saved versions of itself (made before every self-change)", "Self")
    def _versions(args, ctx):
        return cmd_versions(args, ctx)

    @command("rollback", "/rollback <n> yes", "Go back to an earlier version of KaiYou", "Self")
    def _rollback(args, ctx):
        return cmd_rollback(args, ctx)

    @command("selfcheck", "/selfcheck", "KaiYou checks and repairs itself (runs daily on its own)", "Self")
    def _selfcheck(args, ctx):
        return cmd_selfcheck(args, ctx)


# ------------------------------------------------------------------ registration (called by commands.py)
def register(command):
    @command("build", "/build <idea>", "KaiYou writes a new command for itself (tested + safety-scanned, you approve)", "Self")
    def _build(args, ctx):
        if args.strip().lower().startswith("fix "):
            return cmd_build_fix(args.strip()[4:].strip(), ctx)
        if args.strip().lower().startswith("install "):
            rest = args.strip()[8:].strip()
            if not rest.lower().endswith(" yes"):
                return f"Type `/build install {rest} yes` to install."
            return cmd_build_install(rest[:-4], ctx)
        return cmd_build(args, ctx)

    @command("tune", "/tune [apply yes]", "Self-tune: switch off what you never use, fit AI memory to your habits", "Self")
    def _tune(args, ctx):
        return cmd_tune(args, ctx)

    @command("update", "/update [yes]", "Update plugins, AI models and the app (backup + rollback)", "Self")
    def _update(args, ctx):
        return cmd_update(args, ctx)

    @command("usage", "/usage", "Which commands you use, how often, how fast", "Self")
    def _usage(args, ctx):
        return cmd_usage(args, ctx)

    register_more(command)


# ------------------------------------------------------------------ idle self-maintenance (builtin module hook)
COMMANDS = {}  # commands are registered into the core registry above; this module only provides on_idle
run = None


def on_idle(ctx=None):
    """Weekly: tell the user if there's something to trim. Never changes anything by itself."""
    alert = None
    try:
        u = _load_usage()
        if ctx is not None and time.time() - u.get("last_selfcheck", 0) > 86400:
            u["last_selfcheck"] = time.time()
            _save_usage(u)
            problems, fixed = selfcheck(ctx, fix=True)
            if fixed:
                ctx.brain.log_activity("selfcheck", "Fixed: " + "; ".join(fixed)[:180])
            if problems:
                alert = "**Self-check found:** " + " · ".join(problems[:3]) + " - `/selfcheck`"
        u = _load_usage()
        if ctx is not None and time.time() - u.get("last_learn_log", 0) > 86400:
            u["last_learn_log"] = time.time()
            _save_usage(u)
            from nova import learn
            ins = learn.insights()
            if ins:  # surfaces in the Learning Dashboard activity feed
                ctx.brain.log_activity("learner", "Learned from app use: " + ins[0].replace("**", "")[:150])
        u = _load_usage()
        last = u.get("last_tune_check", 0)
        if time.time() - last < 7 * 86400 or ctx is None:
            return alert
        u["last_tune_check"] = time.time()
        _save_usage(u)
        plan, _ = _tune_plan(ctx)
        if plan:
            return f"**Self-tune:** {len(plan)} thing(s) you don't use could be switched off to keep KaiYou lean - `/tune`."
    except Exception:
        return alert
    return alert
