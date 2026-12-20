"""Self-repair and self-build: KaiYou improves its own code in a testing version first.

The loop (runs in the background when the PC is idle, or on request):

  1. Find work. Errors KaiYou hit (data/kaiyou.log), goals you queued with /selfbuild, or
     one small improvement to the command that fails or runs slowest most often.
  2. Make a testing version: a private copy of the app under data/selfbuild/<id>/app.
     The main application is never touched in this step.
  3. The local model writes exact search/replace edits (and may add a regression test).
     Edits must parse, may only touch kaiyou/ and tests/ .py files, can never touch the
     Blackhole engine or the safety modules, and may not add risky calls.
  4. The testing version runs the test suite in a separate, low-priority process. A candidate
     is "ready" only if it adds no failures compared with the unchanged app.
  5. Every attempt, passed or failed, is saved as a lesson that later attempts read.
  6. You review it: /selfrepair show <id> (diff and test result), /selfrepair try <id> (opens the
     testing version with its own profile), then /selfrepair apply <id> yes. Applying backs up
     the main files, checks the new version starts, rolls back by itself if it does not, and is
     journaled so /revert restores the old files.

Nothing reaches the main application without your "yes".
"""
import ast
import difflib
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from . import config, owned

log = logging.getLogger("kaiyou")

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # .../kaiyou-app
COPY_DIRS = ("kaiyou", "nova", "tests", "dev")  # nova: the compatibility name
SUITE_EXTRAS = ("Samples", "fl-companion")
PROTECTED = ("kaiyou/engines/", "kaiyou/selfrepair.py", "kaiyou/journal.py", "kaiyou/plugins.py", "kaiyou/polite.py",
             "kaiyou/updater.py", "kaiyou/safemode.py", "kaiyou/hexstore.py",
             "kaiyou/approvals.py")  # safety code the model may never rewrite
MAX_KEEP = 20
AUTO_EVERY_HOURS = 6
TEST_TIMEOUT = 1200
MAX_RETRIES = 2  # after a failed test run the model sees the failure and may correct itself
IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
BELOW_NORMAL = 0x00004000 if IS_WIN else 0
_RUN_LOCK = threading.Lock()
_INDEX_LOCK = threading.RLock()
_state = {"current": None, "step": ""}


# ------------------------------------------------------------------ index of attempts
def root():
    return config.path("selfbuild")


def _index_path():
    return os.path.join(root(), "index.json")


def load_index():
    with _INDEX_LOCK:
        try:
            with open(_index_path(), encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                data.setdefault("attempts", [])
                data.setdefault("seen", [])
                data.setdefault("goals", [])
                return data
        except (OSError, ValueError):
            pass
        return {"attempts": [], "seen": [], "goals": [], "baseline": {}}


def save_index(data):
    with _INDEX_LOCK:
        os.makedirs(root(), exist_ok=True)
        tmp = _index_path() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(tmp, _index_path())


def _update(attempt_id, **fields):
    with _INDEX_LOCK:
        data = load_index()
        for a in data["attempts"]:
            if a["id"] == attempt_id:
                a.update(fields)
        save_index(data)


def get(attempt_id):
    for a in load_index()["attempts"]:
        if a["id"] == str(attempt_id):
            return a
    return None


def status():
    return dict(_state)


# ------------------------------------------------------------------ finding work
_TRACE_FILE = re.compile(r'File "([^"]+)", line (\d+), in (\S+)')


def collect_errors(log_path=None, limit=200000):
    """New error signatures from the KaiYou log: [{"signature","text","frames"}]."""
    log_path = log_path or config.path("data", "kaiyou.log")
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - limit))
            text = f.read()
    except OSError:
        return []
    blocks, cur = [], None
    for line in text.splitlines():
        if re.match(r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", line):
            if cur:
                blocks.append(cur)
            cur = [line] if (" ERROR " in line or " CRITICAL " in line) else None
        elif cur is not None:
            cur.append(line)
    if cur:
        blocks.append(cur)
    seen = set(load_index()["seen"])
    out, here = [], set()
    for b in blocks:
        body = "\n".join(b)
        frames = [(p, int(n), fn) for p, n, fn in _TRACE_FILE.findall(body)]
        ours = [(rel, n, fn) for rel, n, fn in ((_rel(p), n, fn) for p, n, fn in frames) if rel]
        if not ours:
            continue  # only errors raised inside KaiYou's own code are repairable here
        last = b[-1].strip()
        exc = last.split(":", 1)[0][:80]
        sig = f"{exc} at {ours[-1][0]}:{ours[-1][2]}"
        if sig in seen or sig in here:
            continue
        here.add(sig)
        out.append({"signature": sig, "text": body[-4000:], "frames": ours[-3:]})
    return out


def _rel(path):
    p = path.replace("\\", "/")
    i = p.rfind("/kaiyou/")
    if i < 0:
        return None
    rel = p[i + 1:]
    if not rel.endswith(".py") or rel.startswith(PROTECTED) or any(rel.startswith(x) for x in PROTECTED):
        return None
    return rel


def improvement_target():
    """The command that most needs work (failures first, then slowest), or None."""
    try:
        from . import evolve
        usage = evolve._load_usage().get("commands", {})
    except Exception:
        return None
    best, score = None, 0.0
    for name, c in usage.items():
        count = max(1, c.get("count", 0))
        fails = c.get("fails", 0)
        avg = c.get("total_s", 0) / count
        s = fails * 10 + (avg if avg > 3 else 0)
        if s > score and count >= 3:
            best, score = (name, fails, round(avg, 2), count), s
    return best


def _command_file(name):
    try:
        from . import commands
        import inspect
        spec = commands.REGISTRY.get(name)
        fn = spec["fn"] if spec else None
        if fn is None:
            mod = commands._builtin_commands().get(name, (None,))[0]
            src = inspect.getsourcefile(mod) if mod else None
        else:
            src = inspect.getsourcefile(fn)
        return _rel(src) if src else None
    except Exception:
        return None


# ------------------------------------------------------------------ testing version
def _ignore(path, names):
    """Skip caches, output the tests write again on every run, and big example media no test reads:
    each testing version stays a few MB."""
    tests_dir = os.path.basename(path) == "tests"
    return [n for n in names if n in ("__pycache__", ".pytest_cache") or n.endswith((".pyc", ".pyo", ".wav", ".glb", ".mp3"))
            or (tests_dir and n in ("screens", "fixtures"))]


def stage_dir(attempt_id):
    """The testing version mirrors the real layout (suite/kaiyou-app), so tests that read sibling folders work."""
    return os.path.join(root(), attempt_id, "suite", os.path.basename(APP_ROOT) or "kaiyou-app")


def _link_or_copy(src, dst):
    """Hard-link `src` to `dst` when the OS allows it; copy otherwise. The model edits few files, so most of a
    testing copy can share bytes with the last attempt instead of being copied again."""
    try:
        os.link(src, dst)
        return True
    except OSError:
        shutil.copy2(src, dst)
        return False


def _tree_copy(src, dst):
    """Mirror `src` into `dst` with the same ignore rules as copytree, hard-linking where possible."""
    os.makedirs(dst, exist_ok=True)
    for r, dirs, files in os.walk(src):
        skip = set(_ignore(r, dirs + files))
        dirs[:] = [d for d in dirs if d not in skip]
        rel = os.path.relpath(r, src)
        target = dst if rel == "." else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for f in files:
            if f in skip:
                continue
            _link_or_copy(os.path.join(r, f), os.path.join(target, f))


def make_stage(attempt_id):
    stage = stage_dir(attempt_id)
    suite = os.path.dirname(stage)
    if os.path.exists(suite):
        shutil.rmtree(suite, ignore_errors=True)
    for d in COPY_DIRS:
        src = os.path.join(APP_ROOT, d)
        if os.path.isdir(src):
            _tree_copy(src, os.path.join(stage, d))
    for d in SUITE_EXTRAS:  # read-only references some tests use (sample plugins, FL Companion)
        src = os.path.join(os.path.dirname(APP_ROOT), d)
        if os.path.isdir(src):
            _tree_copy(src, os.path.join(suite, d))
    return stage


def _sha(path):
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


RACY_NS = 3 * 10**9  # a file changed less than this long before we hashed it is never trusted from the cache
_hash_cache = {}     # path -> ((size, mtime_ns, ctime_ns, inode), digest)
_hash_lock = threading.Lock()


def _file_digest(path):
    """sha256 of one file, re-read only when its size, modified time, changed/created time or file id differ from
    the last time it was hashed. A hash taken while the file may still change within the timestamp resolution
    (modified less than RACY_NS before the hash, or in the future) is not kept, so two edits with the same size
    inside one timestamp tick can never hide behind an old hash."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (st.st_size, st.st_mtime_ns, st.st_ctime_ns, st.st_ino)
    with _hash_lock:
        hit = _hash_cache.get(path)
    if hit and hit[0] == key:
        return hit[1]
    digest = _sha(path)
    if digest is not None and time.time_ns() - st.st_mtime_ns > RACY_NS:
        with _hash_lock:
            _hash_cache[path] = (key, digest)
            if len(_hash_cache) > 5000:
                _hash_cache.clear()
    elif hit:
        with _hash_lock:
            _hash_cache.pop(path, None)
    return digest


def tree_hash(base=APP_ROOT):
    h = hashlib.sha256()
    for d in ("kaiyou", "tests"):
        for r, dirs, files in os.walk(os.path.join(base, d)):
            dirs[:] = sorted(x for x in dirs if x not in ("__pycache__", ".pytest_cache"))
            for f in sorted(files):
                if f.endswith(".py"):
                    p = os.path.join(r, f)
                    h.update(os.path.relpath(p, base).replace("\\", "/").encode())
                    h.update((_file_digest(p) or "").encode())
    return h.hexdigest()[:16]


def tests_for_changed(changed, app_dir):
    """Sorted "tests/test_x.py" names whose source imports one of the changed kaiyou/<module>.py files.
    A changed tests/test_x.py file counts for itself. Empty list when nothing matches (the full suite still runs)."""
    mods, own = set(), set()
    for path in changed or []:
        parts = str(path).replace("\\", "/").split("/")
        if len(parts) == 2 and parts[0] == "kaiyou" and parts[1].endswith(".py") and parts[1] != "__init__.py":
            mods.add(parts[1][:-3])
        elif len(parts) == 2 and parts[0] == "tests" and parts[1].startswith("test_") and parts[1].endswith(".py"):
            own.add(parts[1])
    tests_dir = os.path.join(app_dir, "tests")
    try:
        names = os.listdir(tests_dir)
    except OSError:
        return []
    found = set()
    for name in names:
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        if name in own:
            found.add(name)
            continue
        if not mods:
            continue
        try:
            with open(os.path.join(tests_dir, name), encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            continue
        imported = " ".join(re.findall(r"^[ \t]*from\s+kaiyou\s+import\s+(\([^)]*\)|[^\n]*)", text, re.M))
        for mod in mods:
            if re.search(r"\bkaiyou\." + re.escape(mod) + r"\b", text) or re.search(r"\b" + re.escape(mod) + r"\b", imported):
                found.add(name)
                break
    return sorted("tests/" + n for n in found)


def _excerpt(stage, rel, line=None, radius=70, whole_limit=24000):
    path = os.path.join(stage, rel)
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except OSError:
        return ""
    if line is None and len("\n".join(lines)) <= whole_limit:
        lo, hi = 0, len(lines)
    elif line is None:  # large file, no error line: show how it starts and where new code usually goes
        head, tail = "\n".join(lines[:40]), "\n".join(lines[-110:])
        return (f"### {rel} (lines 1-40 and {len(lines) - 109}-{len(lines)} of {len(lines)})\n```python\n{head}\n"
                f"# ... (middle of the file not shown) ...\n{tail}\n```")
    else:
        line = line or 1
        lo, hi = max(0, line - radius), min(len(lines), line + radius)
    body = "\n".join(lines[lo:hi])
    return f"### {rel} (lines {lo + 1}-{hi})\n```python\n{body}\n```"


PATCH_PROMPT = """You are improving the source code of KaiYou, a local Python desktop assistant (tkinter, stdlib first).
Task: {task}

Rules:
- Make the smallest correct change. Keep public function names and behaviour that other code relies on.
- Only edit files under kaiyou/ or tests/ ending in .py. Never edit {protected}.
- Do not add network access, process launching, file deletion, eval/exec, or new third-party imports.
- No emojis. Keep the existing code style.
- Each edit replaces an exact snippet: "old" must be copied exactly from the code shown (including indentation)
  and must appear exactly once in that file. To create a new test file use "old": "" and a new tests/ path.
- New behaviour needs a test in tests/ that checks it. A chat command is called as fn(args, ctx) where args is
  the whole text after the command name as one string (for "/bpm 120" args is "120").
- If you are not confident the change is correct, return no edits.
{lessons}
Code:
{code}

Reply JSON only:
{{"summary": "one sentence", "edits": [{{"file": "kaiyou/x.py", "old": "...", "new": "..."}}]}}"""


def _lessons(store, limit=5):
    if store is None:
        return ""
    try:
        rows = store.query("SELECT text FROM items WHERE kind='note' AND meta LIKE '%selfrepair%' "
                           "ORDER BY id DESC LIMIT ?", (limit,))
    except Exception:
        return ""
    if not isinstance(rows, (list, tuple)) or not rows:
        return ""
    return "\nLessons from earlier self-repair attempts:\n" + "\n".join(f"- {r[0][:240]}" for r in rows) + "\n"


def _streamed(stream, messages, stop_check, every=3.0):
    """Collect a streamed JSON answer. A watcher polls stop_check(); when a game, fullscreen app or audio app
    starts it cancels the stream (checked on every token, thinking included), Ollama aborts and frees the GPU."""
    cancel, why = threading.Event(), []

    def watch():
        while not cancel.wait(every):
            reason = stop_check()
            if reason:
                why.append(reason)
                cancel.set()

    watcher = threading.Thread(target=watch, name="selfrepair-watch", daemon=True)
    watcher.start()
    try:
        return "".join(p for p in stream(messages, options={"temperature": 0.1}, format="json", cancel=cancel)
                       if isinstance(p, str))
    except Exception:
        if why:
            raise _Stopped(why[0]) from None
        raise
    finally:
        if not cancel.is_set():
            cancel.set()
        watcher.join(timeout=every + 1)


def ask_patch(llm, task, code, store=None, stop_check=None):
    prompt = PATCH_PROMPT.format(task=task, protected=", ".join(PROTECTED), lessons=_lessons(store), code=code)
    messages = [{"role": "user", "content": prompt}]
    stream = getattr(llm, "chat_stream", None)
    if stop_check is not None and callable(stream):
        raw = _streamed(stream, messages, stop_check)
    else:
        raw = llm.chat(messages, format="json", options={"temperature": 0.1}, timeout=900)
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        return "", []
    edits = data.get("edits") if isinstance(data, dict) else None
    edits = [e for e in (edits or []) if isinstance(e, dict) and e.get("file")]
    return str(data.get("summary") or "")[:300], edits


def _risk_count(source, name):
    from .plugins import scan_source
    return sum(1 for f in scan_source(source, name) if f.get("level") in ("high", "medium"))


def apply_edits(stage, edits):
    """Apply edits inside the testing version. Returns (changed_files, problems)."""
    changed, problems = {}, []
    for e in edits[:12]:
        rel = str(e.get("file", "")).replace("\\", "/").lstrip("/")
        if (".." in rel or not rel.endswith(".py") or not rel.startswith(("kaiyou/", "tests/"))
                or rel.startswith(PROTECTED) or any(rel.startswith(p) for p in PROTECTED)):
            problems.append(f"refused path {rel}")
            continue
        path = os.path.join(stage, rel)
        old, new = str(e.get("old", "")), str(e.get("new", ""))
        if rel in changed:
            text = changed[rel]
        elif os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                text = f.read()
        else:
            text = None
        if text is None:
            if old or not rel.startswith("tests/"):
                problems.append(f"{rel} does not exist")
                continue
            result = new
        else:
            if not old or text.count(old) != 1:
                problems.append(f"{rel}: snippet found {text.count(old) if old else 0} times (needs exactly 1)")
                continue
            result = text.replace(old, new, 1)
        try:
            ast.parse(result, filename=rel)
        except SyntaxError as err:
            problems.append(f"{rel}: syntax error line {err.lineno}")
            continue
        before = _risk_count(text or "", rel)
        if _risk_count(result, rel) > before:
            problems.append(f"{rel}: adds a risky call (blocked by the safety scan)")
            continue
        changed[rel] = result
    for rel, result in changed.items():
        path = os.path.join(stage, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        # A hard-linked file shares its bytes with the real app; removing the link first makes the write a new
        # file, so the main application is never touched before the owner approves.
        try:
            if os.path.exists(path):
                os.unlink(path)
        except OSError:
            pass
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(result)
    return sorted(changed), problems


def _has_pytest(python):
    try:
        r = subprocess.run([python, "-c", "import pytest"], capture_output=True, timeout=60, creationflags=NO_WINDOW)
        return r.returncode == 0
    except Exception:
        return False


class _Stopped(Exception):
    """The user started a game, fullscreen video or audio app: stop now and try again later."""


def _user_busy():
    try:
        from . import polite
        return polite.user_busy()
    except Exception:
        return None


def _check_busy():
    why = _user_busy()
    if why:
        raise _Stopped(why)


def _kill_tree(proc):
    """Kill the test process and everything it started (a leftover child would keep the pipe open)."""
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=15,
                           creationflags=NO_WINDOW)
        except Exception:
            pass
    try:
        import psutil
        children = psutil.Process(proc.pid).children(recursive=True)
    except Exception:
        children = []
    for child in children:
        try:
            child.kill()
        except Exception:
            pass
    try:
        proc.kill()
    except Exception:
        pass


def run_tests(app_dir, timeout=TEST_TIMEOUT, stop_check=None, targets=None):
    """{"ran","ok","failed":[ids],"summary"} for the app copy at `app_dir` (separate low-priority process).
    `stop_check()` is polled every few seconds; when it returns a reason the run is killed (failed == ["stopped"]).
    `targets` (list of test files) runs only those files; the result then says "targeted": True and never counts
    as a full run."""
    python = sys.executable
    if os.path.basename(python).lower() == "pythonw.exe":
        alt = os.path.join(os.path.dirname(python), "python.exe")
        python = alt if os.path.exists(alt) else python
    home = tempfile.mkdtemp(prefix="kaiyou_selftest_")
    env = dict(os.environ, KAIYOU_HOME=home, PYTHONDONTWRITEBYTECODE="1", KAIYOU_HEADLESS_TESTS="1",
               PYTHONUTF8="1")  # never open windows
    if not _has_pytest(python) or not os.path.isdir(os.path.join(app_dir, "tests")):
        cmd = [python, "-c", "import sys; sys.path.insert(0, '.'); import kaiyou.commands, kaiyou.service; print('import ok')"]
        mode = "import check (pytest not available)"
    else:
        cmd = [python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-rfE"] + (list(targets) if targets else ["tests"])
        mode = "targeted tests" if targets else "test suite"
    try:
        proc = subprocess.Popen(cmd, cwd=app_dir, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                text=True, encoding="utf-8", errors="replace", creationflags=NO_WINDOW | BELOW_NORMAL,
                                preexec_fn=None if IS_WIN else (lambda: os.nice(10)))  # low priority on every OS
        owned.track(proc)
        deadline = time.time() + timeout
        while True:
            try:
                out, _ = proc.communicate(timeout=3)
                break
            except subprocess.TimeoutExpired:
                why = stop_check() if stop_check else None
                if why or time.time() > deadline:
                    _kill_tree(proc)
                    try:
                        proc.communicate(timeout=10)
                    except subprocess.TimeoutExpired:
                        pass
                    if why:
                        return {"ran": mode, "ok": False, "failed": ["stopped"], "summary": "stopped: " + why}
                    return {"ran": mode, "ok": False, "failed": ["timeout"], "summary": f"{mode} timed out"}
        out = out or ""
        code = proc.returncode
    finally:
        shutil.rmtree(home, ignore_errors=True)
    failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", out, re.M)))
    tail = [ln for ln in out.strip().splitlines() if ln.strip()][-1:] or [""]
    detail = ""
    if failed or code != 0:  # the part of pytest's report that explains the failures (fed back to the model on retry)
        marks = [i for i in (out.find("= ERRORS ="), out.find("= FAILURES =")) if i >= 0]
        detail = (out[min(marks):] if marks else out)[-3500:]
    return {"ran": mode, "ok": code == 0, "failed": failed, "summary": tail[0][:200], "detail": detail,
            "code": code, "targeted": bool(targets)}


def run_tests_for_change(stage, changed, base, stop_check=None):
    """Test a change: first only the test files that import the changed modules (a quick fail saves CPU), then
    ALWAYS the full suite. The quick run only ever stops a run early; a passing quick run proves nothing and the
    verdict comes from the full suite. A quick failure that is also failing in the unchanged app is not a reason
    to stop (the full suite decides). An early stop returns {"partial": True, "ok": False}, which judge() refuses."""
    targets = tests_for_changed(changed, stage)
    if targets:
        quick = run_tests(stage, stop_check=stop_check, targets=targets)
        if "stopped" in quick.get("failed", []):
            return quick
        new = set(quick.get("failed") or []) - set(base.get("failed") or [])
        if not quick["ok"] and quick.get("code") != 5 and (new or not quick.get("failed")):
            quick["partial"] = True
            quick["summary"] = "tests of the changed modules fail: " + (quick.get("summary") or "")
            return quick
    return run_tests(stage, stop_check=stop_check)


def baseline(force=False):
    """Test result of the unchanged main app, cached per source hash."""
    data = load_index()
    key = tree_hash()
    cached = data.get("baseline") or {}
    if not force and cached.get("hash") == key:
        return cached["result"]
    stage = make_stage("_baseline")
    try:
        result = run_tests(stage, stop_check=_user_busy)
    finally:
        shutil.rmtree(os.path.join(root(), "_baseline"), ignore_errors=True)
    if "stopped" in result.get("failed", []):
        raise _Stopped(result["summary"][len("stopped: "):])  # never cache a half run
    data = load_index()
    data["baseline"] = {"hash": key, "result": result, "time": time.time()}
    save_index(data)
    return result


def judge(base, cand):
    """Ready only if nothing new breaks, and, when the unchanged app already fails tests, at least one is fixed."""
    if cand.get("partial") or cand.get("targeted"):
        return False, cand.get("summary") or "only part of the tests ran"  # only a full run can accept a change
    if "timeout" in cand.get("failed", []):
        return False, cand.get("summary") or "tests timed out"
    before, after = set(base.get("failed") or []), set(cand.get("failed") or [])
    if cand["ok"] and not after:
        return True, "all tests passed" + (f" (fixed {len(before)} failing)" if before else "")
    if not after and base.get("ok"):
        return False, "tests did not run cleanly: " + (cand.get("summary") or "")
    new = sorted(after - before)
    if new:
        return False, "new failures: " + ", ".join(new[:5])
    if not before or not after < before:
        return False, "no failing test was fixed, so the change could not be confirmed: " + (cand.get("summary") or "")
    return True, f"fixed {len(before - after)} failing test(s), no new failures"


# ------------------------------------------------------------------ one attempt
def _new_id(kind):
    return f"{time.strftime('%Y%m%d-%H%M%S')}-{kind}"


def attempt(ctx, kind, task, files, signature=None, goal=None):
    """Run one self-repair/self-build attempt end to end. Returns the attempt record."""
    attempt_id = _new_id(kind)
    rec = {"id": attempt_id, "kind": kind, "task": task[:600], "signature": signature, "goal": goal,
           "state": "drafting", "created": time.time(), "files": [], "base_hashes": {}, "summary": "",
           "tests": None, "verdict": "", "problems": []}
    with _INDEX_LOCK:
        data = load_index()
        data["attempts"].append(rec)
        if signature and signature not in data["seen"]:
            data["seen"].append(signature)
            data["seen"] = data["seen"][-300:]
        save_index(data)
    _state.update(current=attempt_id, step="making the testing version")
    _log(ctx, f"Self-{'repair' if kind == 'repair' else 'build'} started ({attempt_id}): {task[:120]}")
    try:
        _check_busy()
        stage = make_stage(attempt_id)
        code = "\n\n".join(x for x in (_excerpt(stage, rel, line) for rel, line in files) if x)[:30000]
        _state["step"] = "writing a change"
        summary, edits = ask_patch(ctx.llm, task, code or "(no code located)", getattr(ctx, "store", None),
                                   stop_check=_user_busy)
        changed, problems = apply_edits(stage, edits)
        base_hashes = {rel: _sha(os.path.join(APP_ROOT, rel)) for rel in changed}
        _update(attempt_id, summary=summary, files=changed, problems=problems, base_hashes=base_hashes)
        if not changed:
            return _finish(ctx, attempt_id, "failed", "no usable edits" + (": " + "; ".join(problems[:3]) if problems else ""),
                           summary)
        _state["step"] = "testing the unchanged app (baseline)"
        base = baseline()
        rounds = 0
        while True:
            _state["step"] = "testing the new version" + (f" (retry {rounds})" if rounds else "")
            _check_busy()
            result = run_tests_for_change(stage, changed, base, stop_check=_user_busy)
            if "stopped" in result.get("failed", []):
                raise _Stopped(result["summary"][len("stopped: "):])
            ok, verdict = judge(base, result)
            fixed = set(base.get("failed") or []) - set(result.get("failed") or [])
            if ok and kind == "build" and not fixed and not any(rel.startswith("tests/") for rel in changed):
                # passing old tests proves nothing about new code: a build must bring its own test
                # (unless it made an already failing test pass, which is evidence enough)
                ok, verdict = False, "no test was added for the new behaviour"
                problems = problems + ["no test added: add or update a file in tests/ that checks the new behaviour "
                                       "(call the new code the way a user would, e.g. with the full argument string)"]
            _update(attempt_id, tests={k: v for k, v in result.items() if k != "detail"}, retries=rounds)
            if ok or rounds >= MAX_RETRIES or not (result.get("detail") or problems):
                break
            rounds += 1
            _state["step"] = f"fixing its own test failures (retry {rounds})"
            touched = sorted(set(changed) | {rel for rel, _ in files})
            code = "\n\n".join(x for x in (_excerpt(stage, rel) for rel in touched) if x)[:30000]
            rejected = ("\nThese edits were rejected and are NOT applied: " + "; ".join(problems[:5])) if problems else ""
            retry_task = (f"{task}\n\nYour previous change is partly applied in the code below, but it is not done yet:\n"
                          f"{result.get('detail') or result.get('summary')}{rejected}\n"
                          "Copy each old snippet exactly from the code shown. Fix the code (or a wrong test) so all tests pass.")
            problems = []
            _check_busy()
            more_summary, edits = ask_patch(ctx.llm, retry_task, code, getattr(ctx, "store", None),
                                            stop_check=_user_busy)
            more, more_problems = apply_edits(stage, edits)
            if not more:
                verdict += "; retry produced no usable edits"
                break
            for rel in more:
                if rel not in base_hashes:
                    base_hashes[rel] = _sha(os.path.join(APP_ROOT, rel))
            changed = sorted(set(changed) | set(more))
            summary = (more_summary or summary)
            problems = more_problems
            _update(attempt_id, summary=summary, files=changed, problems=problems, base_hashes=base_hashes)
        return _finish(ctx, attempt_id, "ready" if ok else "failed", verdict, summary)
    except _Stopped as s:
        return _stopped(ctx, attempt_id, str(s))
    except Exception as e:
        log.exception("self-repair attempt failed")
        return _finish(ctx, attempt_id, "failed", f"{type(e).__name__}: {e}"[:200], "")
    finally:
        _state.update(current=None, step="")
        prune()


def _finish(ctx, attempt_id, state, verdict, summary):
    _update(attempt_id, state=state, verdict=verdict, finished=time.time())
    rec = get(attempt_id) or {}
    what = rec.get("signature") or rec.get("goal") or rec.get("task", "")[:100]
    lesson = (f"Self-{'repair' if rec.get('kind') == 'repair' else 'build'} {'produced a tested candidate' if state == 'ready' else 'failed'} "
              f"for {what}: {summary or '-'} ({verdict})")
    try:
        ctx.brain.add_item("note", lesson[:400], meta={"auto": True, "source": "selfrepair", "id": attempt_id},
                           dedupe=True)
    except Exception:
        pass
    if state == "ready":
        msg = (f"Self-{'repair' if rec.get('kind') == 'repair' else 'build'} candidate ready: {summary[:120]} - "
               f"`/selfrepair show {attempt_id}`")
        try:
            ctx.store.add_alert(msg, source="selfrepair")
        except Exception:
            pass
    _log(ctx, f"Self-repair {attempt_id}: {state} ({verdict[:120]})")
    return get(attempt_id)


def _stopped(ctx, attempt_id, why):
    """Put the work back so it is tried again later, free the GPU, and keep no lesson (nothing was learned)."""
    _update(attempt_id, state="stopped", verdict=f"stopped because {why}; will try again later", finished=time.time())
    shutil.rmtree(os.path.join(root(), attempt_id), ignore_errors=True)  # nothing to review: free the disk
    rec = get(attempt_id) or {}
    with _INDEX_LOCK:
        data = load_index()
        if rec.get("goal") and rec["goal"] not in data["goals"]:
            data["goals"].insert(0, rec["goal"])
        if rec.get("signature") in data["seen"]:
            data["seen"].remove(rec["signature"])
        data["last_auto"] = time.time() - (AUTO_EVERY_HOURS - 1) * 3600  # next idle try in about an hour
        save_index(data)
    try:
        ctx.brain._polite_unload(why)
    except Exception:
        pass
    _log(ctx, f"Self-repair {attempt_id}: stopped ({why})")
    return get(attempt_id)


def _log(ctx, text):
    try:
        ctx.brain.log_activity("selfrepair", text)
    except Exception:
        log.info(text)


def next_work(ctx):
    """(kind, task, files, signature, goal) for the most useful next attempt, or None."""
    data = load_index()
    if data["goals"]:
        goal = data["goals"][0]
        files = [(rel, None) for rel in _guess_files(goal)]
        return "build", f"Implement this request from the user: {goal}", files, None, goal
    errs = collect_errors()
    if errs:
        e = errs[0]
        files = [(rel, line) for rel, line, _fn in e["frames"]]
        return "repair", f"Fix this error KaiYou hit at runtime:\n{e['text'][-2500:]}", files, e["signature"], None
    target = improvement_target()
    if target and getattr(ctx, "cfg", None) is not None and ctx.cfg.get("self_build_ideas", True):
        name, fails, avg, count = target
        rel = _command_file(name)
        sig = f"improve /{name} ({fails} fails, {avg}s avg)"
        if rel and sig not in data["seen"]:
            task = (f"The /{name} command failed {fails} of {count} times and averages {avg}s. Make it more robust "
                    f"or faster without changing what it does, and add a small regression test if practical.")
            return "build", task, [(rel, None)], sig, None
    return None


def _guess_files(goal):
    words = {w for w in re.findall(r"[a-z]{4,}", goal.lower())}
    hits = []
    for f in os.listdir(os.path.join(APP_ROOT, "kaiyou")):
        if f.endswith(".py") and _rel(os.path.join(APP_ROOT, "kaiyou", f)) is not None:
            stem = f[:-3]
            if stem in words or any(stem.startswith(w) or w.startswith(stem) for w in words if len(stem) > 3):
                hits.append("kaiyou/" + f)
    return (hits or ["kaiyou/commands.py"])[:2]


def run_cycle(ctx, force=False):
    """Do at most one attempt. Returns a short status line."""
    if not _RUN_LOCK.acquire(blocking=False):
        return "A self-repair attempt is already running."
    try:
        work = next_work(ctx)
        if work is None:
            return "Nothing to repair or build right now."
        kind, task, files, sig, goal = work
        if goal:
            data = load_index()
            data["goals"] = [g for g in data["goals"] if g != goal]
            save_index(data)
        rec = attempt(ctx, kind, task, files, signature=sig, goal=goal)
        return f"Attempt {rec['id']}: {rec['state']} ({rec.get('verdict', '')})"
    finally:
        _RUN_LOCK.release()


def start_background(ctx):
    if _RUN_LOCK.locked():
        return False
    t = threading.Thread(target=_bg, args=(ctx,), name="selfrepair", daemon=True)
    t.start()
    return True


def _bg(ctx):
    try:
        from . import polite
        polite.background_thread(True)
    except Exception:
        pass
    try:
        run_cycle(ctx)
    except Exception:
        log.exception("self-repair cycle failed")


def on_idle(ctx=None):
    """Idle hook: one attempt at most every AUTO_EVERY_HOURS, only when idle and the model is up."""
    if ctx is None or not ctx.cfg.get("self_repair", True) or _user_busy():
        return None
    data = load_index()
    if time.time() - float(data.get("last_auto", 0)) < AUTO_EVERY_HOURS * 3600:
        return None
    try:
        if not ctx.llm.is_up(max_age=30):
            return None
    except Exception:
        return None
    data["last_auto"] = time.time()
    save_index(data)
    start_background(ctx)
    return None


# ------------------------------------------------------------------ review, try, apply
def diff(attempt_id, context=3):
    rec = get(attempt_id)
    if not rec:
        return ""
    stage = stage_dir(attempt_id)
    parts = []
    for rel in rec["files"]:
        def lines(p):
            try:
                with open(p, encoding="utf-8") as f:
                    return f.read().splitlines(keepends=True)
            except OSError:
                return []
        parts.append("".join(difflib.unified_diff(lines(os.path.join(APP_ROOT, rel)), lines(os.path.join(stage, rel)),
                                                  f"main/{rel}", f"testing/{rel}", n=context)))
    return "\n".join(parts)


def try_version(attempt_id):
    """Open the testing version as a separate app with its own profile (copy of your settings only)."""
    rec = get(attempt_id)
    if not rec or rec["state"] not in ("ready", "failed"):
        return None
    stage = stage_dir(attempt_id)
    home = os.path.join(root(), attempt_id, "home")
    os.makedirs(os.path.join(home, "data"), exist_ok=True)
    for name in ("config.json", "inner_prompt.md"):
        src = config.path("data", name)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(home, "data", name))
    cfg_path = os.path.join(home, "data", "config.json")
    try:  # its own port, or it would find the main app running and just focus that window
        with open(cfg_path, encoding="utf-8") as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        cfg = {}
    cfg["port"] = int(cfg.get("port") or 8765) + 10
    cfg["self_repair"] = False  # the testing version never starts its own self-repair
    with open(cfg_path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    python = sys.executable
    if IS_WIN and os.path.basename(python).lower() == "python.exe":
        alt = os.path.join(os.path.dirname(python), "pythonw.exe")
        python = alt if os.path.exists(alt) else python
    env = dict(os.environ, KAIYOU_HOME=home)
    subprocess.Popen([python, "-m", "kaiyou.app"], cwd=stage, env=env, creationflags=NO_WINDOW if IS_WIN else 0)
    return home


def apply(attempt_id, validate=None):
    """Copy a tested candidate into the main app. Returns (ok, message)."""
    from . import journal
    rec = get(attempt_id)
    if not rec:
        return False, "No such attempt."
    if rec["state"] != "ready":
        return False, f"Attempt {attempt_id} is {rec['state']}; only tested candidates can be applied."
    for rel, h in rec["base_hashes"].items():
        if _sha(os.path.join(APP_ROOT, rel)) != h:
            return False, f"{rel} changed in the main app since this was built. Discard it and run /selfrepair now."
    stage = stage_dir(attempt_id)
    backup = os.path.join(root(), attempt_id, "backup")
    pairs, created = [], []
    for rel in rec["files"]:
        target = os.path.join(APP_ROOT, rel)
        if os.path.exists(target):
            dst = os.path.join(backup, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(target, dst)
            pairs.append([dst, target])
        else:
            created.append(target)
    for rel in rec["files"]:
        target = os.path.join(APP_ROOT, rel)
        os.makedirs(os.path.dirname(target), exist_ok=True)
        shutil.copy2(os.path.join(stage, rel), target)
    if validate is None:
        from . import evolve
        validate = evolve.validate_install
    try:
        ok, details = validate()
    except Exception as e:
        ok, details = False, str(e)
    if not ok:
        _restore(pairs, created)
        _update(attempt_id, state="failed", verdict="main app did not start after applying; rolled back")
        return False, f"The updated app failed its start check ({str(details)[:200]}), so I rolled it back."
    quarantine = os.path.join(root(), attempt_id, "removed")
    eid = journal.record("selfrepair", f"Self-repair {attempt_id}: {rec.get('summary', '')[:120]}",
                         {"type": "restore_files", "pairs": pairs, "created": created, "quarantine": quarantine})
    _update(attempt_id, state="applied", applied=time.time(), journal_id=eid)
    data = load_index()
    data["baseline"] = {}
    save_index(data)
    return True, (f"Applied {len(rec['files'])} file(s) to KaiYou. Restart KaiYou to load them. "
                  "`/revert` puts the old files back.")


def _restore(pairs, created):
    for backup, target in pairs:
        shutil.copy2(backup, target)
    for target in created:
        try:
            os.remove(target)
        except OSError:
            pass


def discard(attempt_id):
    rec = get(attempt_id)
    if not rec or rec["state"] == "applied":
        return False
    shutil.rmtree(os.path.join(root(), attempt_id, "suite"), ignore_errors=True)
    shutil.rmtree(os.path.join(root(), attempt_id, "home"), ignore_errors=True)
    _update(attempt_id, state="discarded")
    return True


def queue_goal(goal):
    data = load_index()
    goal = goal.strip()[:500]
    if goal and goal not in data["goals"]:
        data["goals"].append(goal)
        save_index(data)
    return len(data["goals"])


def prune():
    """Keep the newest MAX_KEEP testing versions; applied attempts keep their backups for /revert."""
    data = load_index()
    old = [a for a in data["attempts"] if a["state"] in ("failed", "discarded", "stopped")][:-MAX_KEEP]
    for a in old:
        shutil.rmtree(os.path.join(root(), a["id"]), ignore_errors=True)
    keep_ids = {a["id"] for a in old}
    if keep_ids:
        data["attempts"] = [a for a in data["attempts"] if a["id"] not in keep_ids]
        save_index(data)
    for a in data["attempts"]:
        if a["state"] == "applied":
            shutil.rmtree(os.path.join(root(), a["id"], "suite"), ignore_errors=True)


# ------------------------------------------------------------------ chat commands
def register(command):
    @command("selfrepair", "/selfrepair [now | show <id> | try <id> | apply <id> yes | discard <id> | on | off]",
             "KaiYou fixes and improves its own code in a testing version; you approve before it reaches the app",
             "Self")
    def _selfrepair(args, ctx):
        return cmd_selfrepair(args, ctx)

    @command("selfbuild", "/selfbuild <what KaiYou should add or change in itself>",
             "Queue a self-build goal; KaiYou builds and tests it in a testing version", "Self")
    def _selfbuild(args, ctx):
        if not args.strip():
            data = load_index()
            return ("Queued goals:\n" + "\n".join(f"- {g}" for g in data["goals"])) if data["goals"] else \
                "Usage: `/selfbuild <goal>`. Example: `/selfbuild add a /bpm command that converts BPM to note lengths`"
        n = queue_goal(args)
        started = start_background(ctx)
        return (f"Queued ({n} in line). " + ("Building it now in a testing version; " if started else
                "Another attempt is running; this one is next. ") + "`/selfrepair` shows progress.")


def cmd_selfrepair(args, ctx):
    words = args.split()
    sub = words[0].lower() if words else "status"
    aid = words[1] if len(words) > 1 else ""
    if sub in ("on", "off"):
        ctx.cfg.update({"self_repair": sub == "on"})
        return f"Automatic self-repair when idle is **{sub}**. `/selfrepair now` always works."
    if sub == "now":
        started = start_background(ctx)
        return ("Started: looking for errors, queued goals or one improvement, then testing it in a testing "
                "version. You will get an alert when a candidate is ready.") if started else \
            "An attempt is already running. `/selfrepair` shows its step."
    if sub == "show":
        rec = get(aid)
        if not rec:
            return "No such attempt. `/selfrepair` lists them."
        t = rec.get("tests") or {}
        body = diff(aid) or "(no file changes)"
        return (f"**{rec['id']}** ({rec['kind']}, {rec['state']})\n\nTask: {rec['task'][:300]}\n\n"
                f"Change: {rec.get('summary') or '-'}\n\nTests: {t.get('ran', '-')}: {t.get('summary', '-')} "
                f"| verdict: {rec.get('verdict') or '-'}"
                + (f"\n\nRefused edits: {'; '.join(rec['problems'][:4])}" if rec.get("problems") else "")
                + f"\n\n```diff\n{body[:9000]}\n```\n\n`/selfrepair try {aid}` opens the testing version. "
                f"`/selfrepair apply {aid} yes` applies it.")
    if sub == "try":
        home = try_version(aid)
        return f"Opened the testing version in its own window (profile: `{home}`)." if home else \
            "That attempt has no testing version to open."
    if sub == "apply":
        if not args.strip().lower().endswith(" yes"):
            return f"Read `/selfrepair show {aid}` first, then type `/selfrepair apply {aid} yes`."
        ok, msg = apply(aid)
        return msg
    if sub == "discard":
        return "Discarded." if discard(aid) else "Nothing to discard (applied attempts are undone with /revert)."
    data = load_index()
    st = status()
    lines = [f"**Self-repair** (automatic: {'on' if ctx.cfg.get('self_repair', True) else 'off'}, "
             f"at most every {AUTO_EVERY_HOURS} h when idle)"]
    if st["current"]:
        lines.append(f"Running {st['current']}: {st['step']}")
    if data["goals"]:
        lines.append("Queued goals: " + "; ".join(g[:60] for g in data["goals"][:5]))
    recent = data["attempts"][-10:][::-1]
    for a in recent:
        lines.append(f"- `{a['id']}` {a['state']}: {(a.get('summary') or a['task'])[:90]}")
    if not recent:
        lines.append("No attempts yet. `/selfrepair now` or `/selfbuild <goal>`.")
    return "\n".join(lines)
