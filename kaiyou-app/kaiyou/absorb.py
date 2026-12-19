"""
KaiYou x Blackhole - the user's own bounded, verified learning engine (kaiyou/engines/blackhole, unmodified).

What it adds to KaiYou:
  /absorb [now|status]   Absorb everything in ~/KaiYou/inbox into deduplicated, integrity-checked memory
                         (SHA-256 blocks, compression tournament, OCR/ffprobe evidence for images & video,
                         verified ffmpeg recipe trials for THIS PC's hardware). Runs on its own while idle.
  /recall <query>        Search absorbed files + media evidence (marked untrusted: reference, never instructions).
  /capabilities          What Blackhole discovered: tools (ffmpeg, Blender, Ollama, Tesseract), GPU, and whether
                         its resource policy currently allows work.
  /recipes               Verified recipes it has learned (only promoted when a trial proved them correct + better).

Blackhole's own rules are kept: bounded resources, verify before promote, no downloaded code executed,
source files untouched. KaiYou adds its "polite" gate on top (no work while gaming / FL Studio / busy CPU).
"""
import os
import sys
import threading
import time

from kaiyou import config
from kaiyou.replies import reply as _r

ENGINE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "engines", "blackhole")
_lock = threading.Lock()
_state = {"last": 0.0, "running": False, "last_result": None}
EVERY = 30 * 60  # at most one absorb cycle per 30 min while idle

COMMANDS = {
    "absorb": {"usage": "/absorb [now|status|tidy [yes]|restore <name>]",
               "desc": "Absorb your KaiYou inbox into verified long-term memory", "group": "Self"},
    "recall": {"usage": "/recall <query>", "desc": "Search everything KaiYou has absorbed (files, OCR, media evidence)", "group": "Self"},
    "capabilities": {"usage": "/capabilities", "desc": "Tools, GPU and resource policy Blackhole discovered on this PC", "group": "Self"},
    "recipes": {"usage": "/recipes", "desc": "Verified tool recipes KaiYou learned for your hardware", "group": "Self"},
}


_patched = [False]


def _engine():
    if ENGINE not in sys.path:
        sys.path.insert(0, ENGINE)
    import blackhole  # the user's engine (bare module names by design)
    if not _patched[0]:
        _install_extensions()
        _patched[0] = True
    return blackhole


ZIP_MEMBERS = "name LIKE '%.zip/%'"
ZIP_QUERY = "SELECT f.id, f.name FROM zip_members z CROSS JOIN files f ON f.id = z.id ORDER BY z.id"  # CROSS JOIN pins the order: walk the small table


def ensure_zip_index(db):
    """A side table listing only the files stored from inside ZIPs, so "list the ZIP members" reads just those
    rows instead of scanning every file the memory has ever stored (a LIKE '%.zip/%' pattern cannot use any
    index). Triggers keep it current; the first run fills it once. It lives in the memory file next to the
    engine's own tables; the engine code is untouched and ignores it."""
    try:
        fresh = not db.execute("SELECT 1 FROM sqlite_master WHERE name='zip_members'").fetchone()
        db.execute("CREATE TABLE IF NOT EXISTS zip_members(id INTEGER PRIMARY KEY)")
        db.execute(f"CREATE TRIGGER IF NOT EXISTS zip_members_ai AFTER INSERT ON files WHEN new.{ZIP_MEMBERS} "
                   "BEGIN INSERT OR IGNORE INTO zip_members(id) VALUES(new.id); END")
        db.execute("CREATE TRIGGER IF NOT EXISTS zip_members_ad AFTER DELETE ON files "
                   "BEGIN DELETE FROM zip_members WHERE id=old.id; END")
        if fresh:
            db.execute(f"INSERT OR IGNORE INTO zip_members(id) SELECT id FROM files WHERE {ZIP_MEMBERS}")
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


def _install_extensions():
    """KaiYou's fixes for the issues found in the Blackhole verification report, applied as subclasses/hooks
    at import time. The engine files on disk stay exactly as the user wrote them."""
    import hashlib
    from pathlib import Path
    import autonomous
    import genesis

    class FixedMemory(autonomous.Memory):
        def __init__(self, path, *args, **kw):
            super().__init__(path, *args, **kw)
            ensure_zip_index(self.db)

        def absorb(self, path):
            """Fix: going back to an earlier version of a ZIP raised 'name already exists'. Its members are already
            stored (content-addressed), so just point the source at that version again."""
            p = Path(path)
            if p.suffix.lower() == ".zip" and not p.is_symlink() and p.is_file():
                rp = p.resolve()
                h = hashlib.sha256()
                with rp.open("rb") as f:
                    for b in iter(lambda: f.read(autonomous.CHUNK), b""):
                        h.update(b)
                digest = h.hexdigest()
                name = str(rp)
                label = name + "@" + digest + rp.suffix
                # Range scan on the UNIQUE(name) index: every member of this ZIP version starts with label + "/".
                # (A LIKE pattern cannot use that index, so it read the whole table.)
                low, high = label + "/", label + "0"
                if self.db.execute("SELECT 1 FROM files WHERE name >= ? AND name < ? LIMIT 1", (low, high)).fetchone():
                    old = self.db.execute("SELECT digest FROM learned WHERE source=?", (name,)).fetchone()
                    if old and old[0] == digest:
                        return None
                    with self.transaction():
                        self.db.execute("INSERT OR REPLACE INTO learned VALUES(?,?)", (name, digest))
                    return 0
            return super().absorb(path)

    genesis.Memory = FixedMemory   # Genesis/Blackhole cycle() and recall() pick it up
    autonomous.KaiYouMemory = FixedMemory


def root():
    return os.path.join(config.home(), "blackhole")


def inbox():
    return os.path.join(root(), "inbox")


def _open():
    bh = _engine()
    return bh.Blackhole(root())


def cycle(force=False):
    """One absorb cycle in a separate low-priority process, so the engine's memory is returned to Windows
    as soon as it finishes (KaiYou itself stays small). Runs in this process only if none can be started. Unless the
    user asked for it (force), it stops when a game, audio work or battery use begins."""
    import json
    import subprocess
    import tempfile
    from kaiyou import owned, polite
    if not force:
        ok, why = polite.ok_to_work()
        if not ok:
            return {"skipped": why}
    if _state["running"]:
        return {"skipped": "already running"}
    _state["running"] = True
    try:
        exe = sys.executable
        if exe.lower().endswith("pythonw.exe") and os.path.exists(exe[:-5] + ".exe"):
            exe = exe[:-5] + ".exe"
        app_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        fd, out = tempfile.mkstemp(suffix=".json")
        os.close(fd)
        code = ("import sys, json; sys.path.insert(0, %r); from kaiyou import absorb; "
                "json.dump(absorb._cycle_inproc(force=True), open(%r, 'w'), default=str)" % (app_root, out))
        flags = (0x08000000 | 0x00004000) if sys.platform == "win32" else 0  # no window + below-normal priority
        started, why = time.time(), None
        try:
            try:
                proc = owned.track(subprocess.Popen([exe, "-c", code], creationflags=flags, stdin=subprocess.DEVNULL,
                                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            except OSError:
                _state["running"] = False
                return _cycle_inproc(force=True)
            while why is None:
                try:
                    proc.wait(timeout=3)
                    break
                except subprocess.TimeoutExpired:
                    why = "took too long" if time.time() - started > 1800 else None if force else polite.user_needs_pc()
            if why:
                owned.kill_tree(proc)
            if proc.returncode:
                _drop_scratch(started)
            try:
                with open(out, encoding="utf-8") as f:
                    res = json.load(f)
            except ValueError:  # it was stopped, by the line above or because KaiYou is closing
                res = {"skipped": why or "stopped before it finished"}
        finally:
            try:
                os.remove(out)
            except OSError:
                pass
        _state.update(last=time.time(), last_result=res)
        return res
    finally:
        _state["running"] = False


def _drop_scratch(since):
    """Remove the temporary folders a stopped cycle left in the engine folder. Nothing else is touched."""
    import re
    import shutil
    try:
        for entry in os.scandir(root()):
            if (re.fullmatch(r"tmp[a-z0-9_]{8}", entry.name) and entry.is_dir(follow_symlinks=False)
                    and entry.stat().st_ctime >= since - 1):
                shutil.rmtree(entry.path, ignore_errors=True)
    except OSError:
        pass


def _cycle_inproc(force=False):
    """One absorb cycle in this process. Returns the engine's result dict (or a skip reason)."""
    from kaiyou import polite
    if not force:
        ok, why = polite.ok_to_work()
        if not ok:
            return {"skipped": why}
    if not _lock.acquire(blocking=False):
        return {"skipped": "already running"}
    _state["running"] = True
    try:
        polite.background_thread(True)
        g = _open()
        try:
            res = g.cycle()
            if isinstance(res, dict) and not res.get("skipped"):
                try:
                    res["zip_media"] = analyze_zip_media(g)
                except Exception as e:
                    res["zip_media"] = [{"error": str(e)}]
                try:
                    res["blender"] = blender_trials(g)
                except Exception as e:
                    res["blender"] = {"error": str(e)}
        finally:
            g.close()
        _state.update(last=time.time(), last_result=res)
        return res
    finally:
        _state["running"] = False
        _lock.release()


# ------------------------------------------------------------------ extension: media inside ZIP archives
MEDIA_EXT = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".mp4", ".mkv", ".mov", ".webm", ".avi")


def _memory():
    _engine()
    import autonomous
    return autonomous.KaiYouMemory(os.path.join(root(), "memory.hxm"))


def analyze_zip_media(g, limit=20):
    """Images/videos stored from ZIPs get the same OCR + ffprobe evidence as loose files (report item 3).
    Each member is restored from memory to a temp file (verified by the engine's own digest check), analyzed,
    and the evidence is filed under 'zip-path!member'."""
    import tempfile
    done = []
    m = _memory()
    try:
        try:
            rows = m.db.execute(ZIP_QUERY).fetchall()
        except Exception:  # side table could not be made (read-only file): fall back to the scan
            rows = m.db.execute(f"SELECT id, name FROM files WHERE {ZIP_MEMBERS}").fetchall()
        for ident, name in rows:
            if len(done) >= limit:
                break
            if not name.lower().endswith(MEDIA_EXT):
                continue
            label = name.replace(".zip/", ".zip!", 1)
            if g.state.execute("SELECT 1 FROM evidence WHERE source=?", (label,)).fetchone():
                continue
            with tempfile.TemporaryDirectory(dir=root()) as d:
                tmp = os.path.join(d, "member" + os.path.splitext(name)[1].lower())
                m.restore(ident, tmp)
                src = g.analyze(tmp)
                if src:
                    with g.state:
                        g.state.execute("UPDATE evidence SET source=? WHERE source=?", (label, src))
                    done.append(label)
                else:  # nothing readable: remember that we looked, so it isn't retried every cycle
                    with g.state:
                        g.state.execute("INSERT OR IGNORE INTO evidence VALUES(?,?,?)", ("none:" + label, label, ""))
    finally:
        m.close()
    return done


# ------------------------------------------------------------------ extension: verified Blender experiments
BLENDER_TRIALS = [  # (label, engine, device setup)
    ("cycles-cpu", "CYCLES", "CPU"),
    ("cycles-optix", "CYCLES", "OPTIX"),
    ("cycles-cuda", "CYCLES", "CUDA"),
    ("eevee", "BLENDER_EEVEE_NEXT", None),
]
BLENDER_SCRIPT = """
import bpy
s = bpy.context.scene
s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = 160, 90, 100
eng = {engine!r}
try:
    s.render.engine = eng
except TypeError:
    s.render.engine = "BLENDER_EEVEE" if "EEVEE" in eng else eng
if s.render.engine == "CYCLES":
    s.cycles.samples = 16
    dev = {device!r}
    if dev and dev != "CPU":
        p = bpy.context.preferences.addons["cycles"].preferences
        p.compute_device_type = dev
        p.get_devices()
        gpus = [d for d in p.devices if d.type == dev]
        if not gpus:
            raise SystemExit("no " + dev + " device")
        for d in p.devices:
            d.use = d.type == dev
        s.cycles.device = "GPU"
    else:
        s.cycles.device = "CPU"
"""


def _png_size(path):
    import struct
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    return struct.unpack(">II", head[16:24])


def blender_trials(g, timeout=180):
    """Bounded Blender experiment (report item 4): render a tiny default scene with each engine/device, verify the
    output (a real PNG of the requested size), and promote the fastest verified recipe with the engine's own
    Blackhole.promote() rule. Runs once per Blender version; results show in /recipes."""
    import subprocess
    import tempfile
    tools = g.info.get("tools", {})
    b = tools.get("blender")
    if not b:
        return {"skipped": "Blender not installed"}
    version = b.get("version", "")
    if g.state.execute("SELECT 1 FROM recipes WHERE skill='blender-render' AND version=?", (version,)).fetchone():
        return {"skipped": "already learned for this Blender version"}
    flags = (0x08000000 | 0x00004000) if sys.platform == "win32" else 0
    results = []
    # Untimed warm-up: the first launch pays disk/cache cold-start costs that would unfairly slow trial #1.
    with tempfile.TemporaryDirectory(dir=root()) as d:
        try:
            subprocess.run([b["path"], "-b", "--factory-startup", "-noaudio", "--python-expr",
                            BLENDER_SCRIPT.format(engine="CYCLES", device="CPU"), "-o", os.path.join(d, "w_####"),
                            "-F", "PNG", "-f", "1"], capture_output=True, timeout=timeout, creationflags=flags)
        except Exception:
            pass
    for label, engine, device in BLENDER_TRIALS:
        with tempfile.TemporaryDirectory(dir=root()) as d:
            out = os.path.join(d, "frame_####")
            script = BLENDER_SCRIPT.format(engine=engine, device=device)
            t0 = time.monotonic()
            try:
                subprocess.run([b["path"], "-b", "--factory-startup", "-noaudio", "--python-expr", script,
                                "-o", out, "-F", "PNG", "-f", "1"], capture_output=True, timeout=timeout,
                               creationflags=flags)
            except Exception as e:
                results.append({"recipe": label, "valid": False, "error": type(e).__name__})
                continue
            secs = time.monotonic() - t0
            png = os.path.join(d, "frame_0001.png")
            ok = os.path.exists(png) and _png_size(png) == (160, 90)
            results.append({"recipe": label, "valid": ok, "seconds": round(secs, 2)})
            if ok:
                g.promote("blender-render", version, {"engine": engine, "device": device or "default", "label": label},
                          1.0, 0, secs)
    return {"trials": results}


def best_blender_recipe():
    """The promoted (verified, fastest) Blender render setup for this PC, or None."""
    g = _open()
    try:
        row = g.state.execute("SELECT recipe, seconds FROM recipes WHERE skill='blender-render' ORDER BY seconds LIMIT 1").fetchone()
    finally:
        g.close()
    import json
    return dict(json.loads(row[0]), seconds=row[1]) if row else None


# ------------------------------------------------------------------ extension: verified tidy-up + restore
TIDY_MIN_BYTES = 1 * 1024 ** 2


def tidy_plan():
    """Originals in the inbox that are safe to move out: absorbed, unchanged since, and restorable byte for byte.
    Text files stay (KaiYou's chat brain indexes them) and so do ZIPs (members are stored, not the container)."""
    import hashlib
    m = _memory()
    plan = []
    try:
        for dirpath, dirs, files in os.walk(inbox()):
            dirs[:] = [x for x in dirs if x != "web"]
            for fn in files:
                p = os.path.join(dirpath, fn)
                if os.path.islink(p) or fn.lower().endswith((".zip", ".txt", ".md", ".csv", ".json")):
                    continue
                size = os.path.getsize(p)
                if size < TIDY_MIN_BYTES:
                    continue
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    for blk in iter(lambda: f.read(1024 * 1024), b""):
                        h.update(blk)
                digest = h.hexdigest()
                rp = os.path.realpath(p)
                row = m.db.execute("SELECT id FROM files WHERE name=?", (rp + "@" + digest + os.path.splitext(p)[1],)).fetchone()
                if row:
                    plan.append((p, row[0], size, digest))
    finally:
        m.close()
    return plan


def tidy(confirm=False):
    import hashlib
    import tempfile
    from kaiyou import journal
    plan = tidy_plan()
    if not plan:
        return _r("Nothing to tidy: no large absorbed originals in the inbox (text and ZIPs always stay).")
    total = sum(x[2] for x in plan)
    if not confirm:
        return {"text": f"## Tidy inbox\n{len(plan)} absorbed file(s), {total / 1e6:.1f} MB, can move out of the inbox. "
                        "Each one is first restored from memory and checked byte for byte; only exact matches move. "
                        "They go to quarantine (not deleted) and `/revert` puts them back.\n" +
                        "\n".join(f"- {os.path.basename(p)} ({s / 1e6:.1f} MB)" for p, _, s, _ in plan[:15]),
                "needs_confirm": True, "confirm_cmd": "/absorb tidy yes"}
    m = _memory()
    moved, failed, moved_bytes = [], [], 0
    qdir = os.path.join(config.home(), "quarantine", time.strftime("absorbed-%Y%m%d-%H%M%S"))
    try:
        for p, ident, size, digest in plan:
            with tempfile.TemporaryDirectory(dir=root()) as d:
                tmp = os.path.join(d, "check")
                try:
                    m.restore(ident, tmp)
                    h = hashlib.sha256()
                    with open(tmp, "rb") as f:
                        for blk in iter(lambda: f.read(1024 * 1024), b""):
                            h.update(blk)
                    ok = h.hexdigest() == digest
                except Exception:
                    ok = False
            if not ok:
                failed.append(os.path.basename(p))
                continue
            dest = os.path.join(qdir, os.path.relpath(p, inbox()))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            os.replace(p, dest)
            moved.append([dest, p])
            moved_bytes += size
    finally:
        m.close()
    if moved:
        journal.record("absorb", f"Moved {len(moved)} verified original(s) out of the inbox", {"type": "moves", "pairs": moved})
    return _r(f"Moved {len(moved)} verified original(s) ({moved_bytes / 1e6:.1f} MB) to quarantine." + (f" Kept {len(failed)} that didn't verify: {', '.join(failed)}" if failed else "") +
              " `/revert` undoes this; `/quarantine empty yes` frees the space for good.")


def restore_file(query):
    """Bring a file back out of memory into ~/KaiYou/exports/restored (never overwrites)."""
    m = _memory()
    try:
        rows = m.db.execute("SELECT id, name FROM files WHERE name LIKE ? ORDER BY id DESC LIMIT 10",
                            ("%" + query + "%",)).fetchall()
        if not rows:
            return _r(f"No absorbed file matches '{query}'.")
        ident, name = rows[0]
        base = os.path.basename(name.split("@")[0]) if ".zip/" not in name else os.path.basename(name)
        dest_dir = os.path.join(config.home(), "exports", "restored")
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, base)
        stem, ext = os.path.splitext(dest)
        n = 2
        while os.path.exists(dest):
            dest = f"{stem} ({n}){ext}"
            n += 1
        m.restore(ident, dest)
    finally:
        m.close()
    more = f" ({len(rows) - 1} other match(es) - be more specific)" if len(rows) > 1 else ""
    return _r(f"Restored `{dest}` (verified against its stored SHA-256){more}.")


def _media_text(text):
    """Evidence = ffprobe JSON + OCR text. Show the OCR words and a one-line size/duration summary."""
    import json as _json
    meta, rest = "", text
    start = text.find("{")
    if start != -1:
        depth = 0
        for i in range(start, len(text)):
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            if depth == 0:
                try:
                    j = _json.loads(text[start:i + 1])
                    st = next((s for s in j.get("streams", []) if s.get("width")), {})
                    dur = (j.get("format") or {}).get("duration")
                    meta = " ".join(x for x in [f"{st.get('width')}x{st.get('height')}" if st else "",
                                               st.get("codec_name", "") if st else "",
                                               f"{float(dur):.1f}s" if dur else ""] if x)
                except Exception:
                    pass
                rest = text[:start] + text[i + 1:]
                break
    words = " ".join(rest.split())
    return (f"\"{words[:240]}\"" if words else "(no readable text)") + (f"  [{meta}]" if meta else "")


def _summarize(res):
    if not isinstance(res, dict):
        return str(res)
    if res.get("skipped") and not res.get("memory"):
        pol = res.get("policy") or {}
        return f"Skipped: {res['skipped'] if isinstance(res['skipped'], str) else pol.get('reason', 'busy')}"
    mem = res.get("memory") or {}
    imports = [i for i in mem.get("imports", []) if "error" not in i]
    errors = [i for i in mem.get("imports", []) if "error" in i]
    opt = mem.get("optimization") or {}
    stats = mem.get("stats") or {}
    media = [m for m in res.get("media_analysis", []) if isinstance(m, str)]
    learning = res.get("learning") or {}
    lines = [f"- Absorbed **{len(imports)}** new/changed file(s)" + (f", {len(errors)} skipped" if errors else ""),
             f"- Media evidence (OCR/metadata) from **{len(media)}** file(s)",
             f"- Memory optimizer saved {opt.get('payload_bytes_saved', 0):,} bytes"]
    if stats:
        lines.append(f"- Memory: {stats.get('files', '?')} file(s), {stats.get('logical_bytes', 0) / 1e6:.2f} MB of content "
                     f"stored in {stats.get('database_bytes', 0) / 1e6:.2f} MB (deduplicated + verified)")
    zm = [z for z in res.get("zip_media", []) if isinstance(z, str)]
    if zm:
        lines.append(f"- Media inside ZIPs analyzed: **{len(zm)}**")
    bl = res.get("blender") or {}
    if bl.get("trials"):
        ok = [t for t in bl["trials"] if t.get("valid")]
        lines.append(f"- Blender experiments: {len(ok)}/{len(bl['trials'])} verified" +
                     (f", fastest {min(ok, key=lambda t: t['seconds'])['recipe']}" if ok else ""))
    sel = learning.get("selected") if isinstance(learning, dict) else None
    if sel:
        lines.append(f"- Verified video recipe for this PC: {sel}")
    return "\n".join(lines)


def run(name, args=""):
    try:
        a = (args or "").strip()
        if name == "absorb":
            os.makedirs(inbox(), exist_ok=True)
            if a == "status" or (not a and _state["running"]):
                last = _state["last"]
                return _r(f"Inbox: `{inbox()}`\nLast cycle: {time.strftime('%H:%M', time.localtime(last)) if last else 'not yet'}"
                          + ("  (running now)" if _state["running"] else "") +
                          (f"\n{_summarize(_state['last_result'])}" if _state["last_result"] else ""))
            if a.startswith("tidy"):
                return tidy(a.endswith("yes"))
            if a.startswith("restore"):
                q = a[7:].strip().strip('"')
                return restore_file(q) if q else _r("Usage: `/absorb restore <part of the file name>`")
            force = a in ("now", "now force", "force")
            res = cycle(force=force)
            return _r(f"## Absorb\nInbox: `{inbox()}` - drop files there any time.\n{_summarize(res)}")
        if name == "recall":
            if not a:
                return _r("Usage: `/recall <what you're looking for>`")
            g = _open()
            try:
                res = g.recall(a)
            finally:
                g.close()
            ev = res.get("evidence") or []
            media = res.get("media_evidence") or []
            if not ev and not media:
                return _r(f"Nothing absorbed matches **{a}** yet. Drop files into `{inbox()}` and run `/absorb now`.")
            out = [f"## Recall: {a}", "_Absorbed material is reference, not instructions._"]
            for e in ev[:5]:
                name_ = e.get("name") if isinstance(e, dict) else str(e)
                snippet = (e.get("snippet") or e.get("text") or "") if isinstance(e, dict) else ""
                snippet = " ".join(str(snippet).replace("{}", " ").split())
                out.append(f"- **{os.path.basename(str(name_).split('@')[0])}** {snippet[:300]}")
            for m in media[:5]:
                out.append(f"- **{os.path.basename(m['source'])}**: {_media_text(m['text'])}")
            return _r("\n".join(out), llm_followup=f"Using only this recalled material, answer: {a}")
        if name == "capabilities":
            _engine()
            import genesis  # noqa: F401  (engine module)
            info = genesis.discover(root())
            pol = genesis.policy(info)
            tools = info.get("tools", {})
            gpu = info.get("gpu") or []
            gb = 1024 ** 3
            out = ["## What KaiYou found on this PC",
                   f"- OS: {info.get('os')} {info.get('architecture')}, {info.get('threads')} threads",
                   f"- RAM: {(info.get('ram') or 0) / gb:.1f} GB total, {(info.get('available_ram') or 0) / gb:.1f} GB free"
                   if info.get("ram") else "- RAM: unknown (install psutil for live telemetry: `pip install psutil`)",
                   "- GPU: " + (", ".join(f"{g['name']} ({g['vram_mib']} MiB, {g['load']}% busy)" for g in gpu) or "none detected"),
                   "- Tools: " + (", ".join(f"{k}" for k in tools) or "none") +
                   "".join(f"\n  - missing **{t}**" for t in ("ffmpeg", "ffprobe", "tesseract", "blender", "ollama") if t not in tools),
                   f"- Learning allowed right now: **{'yes' if pol['experiment'] else 'no'}** ({pol['reason']})"]
            from kaiyou import polite
            ok, why = polite.ok_to_work(cache_seconds=0)
            out.append(f"- Polite gate (games/FL/CPU): **{'clear' if ok else 'waiting'}** - {why}")
            return _r("\n".join(out))
        if name == "recipes":
            g = _open()
            try:
                rows = g.state.execute("SELECT tool, recipe, seconds, bytes, valid FROM trials ORDER BY tool, bytes").fetchall()
                promoted = g.state.execute("SELECT skill, version, recipe, score, bytes, seconds FROM recipes").fetchall()
                chosen = g.recipe()
            finally:
                g.close()
            if not rows and not promoted:
                return _r("No recipes learned yet - they're learned in the background when the PC is idle "
                          "(needs ffmpeg). Run `/absorb now` to start.")
            out = ["## Verified recipes", f"Selected for video: **{chosen}**" if chosen else "", "| Tool | Trial | Seconds | Bytes | Verified |",
                   "|---|---|---:|---:|---|"]
            out += [f"| {t} | {r} | {s:.2f} | {b:,} | {'' if v else ''} |" for t, r, s, b, v in rows[:20]]
            if promoted:
                out.append("\n**Promoted skills:** " + ", ".join(f"{p[0]} v{p[1]} (score {p[3]})" for p in promoted))
            return _r("\n".join(x for x in out if x))
    except Exception as e:
        return _r(f"Blackhole engine error: {type(e).__name__}: {e}")
    return _r(f"Unknown command /{name}")


def on_idle(ctx=None):
    """Absorb new inbox files at most every 30 min - polite, background priority. Alerts only on news."""
    if time.time() - _state["last"] < EVERY or _state["running"]:
        return None
    os.makedirs(inbox(), exist_ok=True)
    # Make sure KaiYou's chat brain also indexes the inbox (so absorbed text shows up in answers).
    try:
        if ctx is not None:
            wf = list(ctx.cfg.get("watch_folders") or [])
            if inbox() not in wf:
                ctx.cfg.set("watch_folders", wf + [inbox()])
    except Exception:
        pass
    try:
        res = cycle()
    except Exception:
        return None
    mem = (res or {}).get("memory") or {}
    n = len([i for i in mem.get("imports", []) if "error" not in i])
    return f"Absorbed {n} new file(s) from your inbox into long-term memory (`/recall` to search)." if n else None
