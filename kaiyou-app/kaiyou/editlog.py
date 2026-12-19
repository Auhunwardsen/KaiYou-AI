"""
Append-only edit journal with crash replay (used by Skin Studio and the Editor).

A journal is a JSON-lines file next to the thing it protects. Line 1 is a header; every later line is one
small command: {"n": seq, "t": time, "op": ...}. Writing a line is a buffered append plus flush (microseconds);
fsync runs on a background timer thread so the UI thread never waits for the disk.

Lifecycle: edits append lines; every successful save of the real file (the snapshot) compacts the journal back to
just its header. So a journal that still holds command lines when the project is opened means the app closed
before the last edits reached a snapshot. Commands are absolute ("set X to Y"), so replaying one twice is
harmless (a crash between "snapshot written" and "journal compacted" is safe).

Pure helpers here (read_journal, Journal) have no GUI and no project knowledge; skins.py and editor.py give the
commands their meaning and do the replay.
"""
import json
import os
import threading
import time

VERSION = 1


def _line(obj):
    return json.dumps(obj, separators=(",", ":")) + "\n"


def read_journal(path):
    """-> (header dict or None, [entry dicts], bad_line_count). Tolerates a torn last line and garbage lines."""
    header, entries, bad = None, [], 0
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            for raw in f:
                raw = raw.strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except ValueError:
                    bad += 1
                    continue
                if not isinstance(obj, dict):
                    bad += 1
                elif obj.get("h"):
                    header = obj
                elif "op" in obj:
                    entries.append(obj)
                else:
                    bad += 1
    except OSError:
        return None, [], 0
    return header, entries, bad


class Journal:
    """Append-only command log. Thread-safe. append() is cheap; fsync happens on a timer in a daemon thread."""

    def __init__(self, path, sync_s=2.0, header=None):
        self.path, self.sync_s = path, float(sync_s)
        self.header = dict(header or {})
        self._lock = threading.Lock()
        self._f = None
        self._dirty = False
        self._seq = 0
        self._stop = threading.Event()
        self._thread = None
        self.appended = 0

    # -- internals
    def _open(self):
        if self._f is None:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            fresh = not os.path.exists(self.path) or os.path.getsize(self.path) == 0
            if not fresh:  # keep numbering monotonic across an existing file
                _h, entries, _b = read_journal(self.path)
                self._seq = max([self._seq] + [int(e.get("n", 0)) for e in entries if isinstance(e.get("n"), int)])
            self._f = open(self.path, "a", encoding="utf-8")
            if fresh:
                self._f.write(_line(dict(self.header, h=1, v=VERSION, t=time.time())))
                self._f.flush()

    def _ensure_thread(self):
        if self._thread is None and self.sync_s > 0:
            self._thread = threading.Thread(target=self._sync_loop, name="journal-sync", daemon=True)
            self._thread.start()

    def _sync_loop(self):
        while not self._stop.wait(self.sync_s):
            self.sync()

    # -- public
    def append(self, op, **fields):
        """Record one command. Returns its sequence number. Never raises (a full disk must not break editing)."""
        with self._lock:
            try:
                self._open()
                self._seq += 1
                d = {"n": self._seq, "t": round(time.time(), 3), "op": op}
                d.update(fields)
                self._f.write(_line(d))
                self._f.flush()
                self._dirty = True
                self.appended += 1
            except (OSError, ValueError, TypeError):
                return 0
            seq = self._seq
        self._ensure_thread()
        return seq

    def sync(self):
        """fsync if anything was appended since the last sync (called by the timer thread; safe from anywhere)."""
        with self._lock:
            if not self._dirty or self._f is None:
                return False
            try:
                os.fsync(self._f.fileno())
            except (OSError, ValueError):
                pass
            self._dirty = False
            return True

    def compact(self, **header_extra):
        """Drop every command line (the snapshot now holds them): atomically rewrite the file as just a header."""
        with self._lock:
            if self._f is not None:
                try:
                    self._f.close()
                except OSError:
                    pass
                self._f = None
            self._dirty = False
            try:
                os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
                tmp = self.path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(_line(dict(self.header, **header_extra, h=1, v=VERSION, t=time.time(), snap=time.time())))
                    f.flush()
                os.replace(tmp, self.path)
            except OSError:
                return False
        return True

    def remove(self):
        """Delete the journal (clean end of a session)."""
        with self._lock:
            if self._f is not None:
                try:
                    self._f.close()
                except OSError:
                    pass
                self._f = None
            self._dirty = False
            try:
                os.remove(self.path)
            except OSError:
                pass

    def close(self, keep=True):
        self._stop.set()
        self.sync()
        with self._lock:
            if self._f is not None:
                try:
                    self._f.close()
                except OSError:
                    pass
                self._f = None
        if not keep:
            try:
                os.remove(self.path)
            except OSError:
                pass


# ------------------------------------------------------------------ Editor session (settings of one open file)
# The Editor has little state: the In/Out trim, playhead, the frame-exact tick, the target size box and the last
# export dialog settings. One tiny journal per source file keeps them across a crash. It is deleted when the
# Editor closes the file normally, so a journal that exists at load time means the last session ended badly.
EDITOR_KEYS = ("t_in", "t_out", "pos", "exact", "mb", "export")
_MAX_ENTRIES = 200  # squash the file to one line per key beyond this


def _sessions_dir():
    from kaiyou import config
    return os.path.join(config.home(), "editor", "sessions")


def session_path(src):
    import hashlib
    h = hashlib.blake2b(os.path.abspath(src).encode("utf-8", "replace"), digest_size=8).hexdigest()
    return os.path.join(_sessions_dir(), h + ".jsonl")


def _clean_value(k, v):
    """Validate one stored value; raises ValueError for anything that is not a plausible editor setting."""
    if k in ("t_in", "t_out", "pos"):
        f = float(v)
        if f != f or f in (float("inf"), float("-inf")) or f < 0:
            raise ValueError("bad time")
        return f
    if k == "exact":
        return bool(v)
    if k == "mb":
        return str(v)[:12]
    if k == "export":
        if not isinstance(v, dict):
            raise ValueError("export settings must be an object")
        return {str(a)[:24]: b for a, b in v.items() if isinstance(b, (str, int, float, bool, type(None)))}
    raise ValueError(f"unknown editor key {k!r}")


def replay_editor(entries):
    """-> (state dict, applied, skipped list). Same skip-and-report rule as the Skin Studio replay."""
    state, applied, skipped = {}, 0, []
    for e in entries:
        try:
            if e.get("op") != "set":
                raise ValueError(f"unknown command {e.get('op')!r}")
            state[e["k"]] = _clean_value(e["k"], e["v"])
            applied += 1
        except Exception as ex:
            skipped.append({"n": e.get("n"), "op": e.get("op"), "error": f"{type(ex).__name__}: {ex}"})
    return state, applied, skipped


def clamp_state(state, dur):
    """Make restored In/Out/playhead fit the real duration (the file might have changed length)."""
    out = dict(state)
    if dur and dur > 0:
        t_out = min(float(out.get("t_out", dur)), dur)
        t_in = max(0.0, min(float(out.get("t_in", 0.0)), max(0.0, t_out - 0.05)))
        out.update(t_in=t_in, t_out=t_out)
        if "pos" in out:
            out["pos"] = max(0.0, min(float(out["pos"]), dur))
    return out


def restore_editor(src):
    """Settings left by a crashed session for this file, or None. -> (state, info) with info like recover_project's.
    Ignored when the file changed (size / mtime differ from the header) or the journal is over 30 days old."""
    path = session_path(src)
    header, entries, bad = read_journal(path)
    if not entries or not header:
        return None
    try:
        st = os.stat(src)
        if int(header.get("size", -1)) != st.st_size or abs(float(header.get("mtime", 0)) - st.st_mtime) > 2:
            return None
    except (OSError, ValueError, TypeError):
        return None
    if time.time() - float(header.get("t", 0) or 0) > 30 * 86400:
        return None
    state, applied, skipped = replay_editor(entries)
    if not applied:
        return None
    return state, {"found": len(entries), "applied": applied, "skipped": skipped, "bad_lines": bad}


class EditorSession:
    """Journals the Editor's settings for one source file. set() is a no-op when the value did not change."""

    def __init__(self, src, sync_s=2.0):
        self.src = src
        st = os.stat(src)
        self.j = Journal(session_path(src), sync_s=sync_s, header={"src": os.path.basename(src), "size": st.st_size,
                                                                    "mtime": st.st_mtime})
        self.state = {}
        self._count = 0

    def set(self, key, value):
        try:
            value = _clean_value(key, value)
        except (ValueError, TypeError):
            return False
        if self.state.get(key) == value:
            return False
        self.state[key] = value
        self.j.append("set", k=key, v=value)
        self._count += 1
        if self._count > _MAX_ENTRIES:
            self._squash()
        return True

    def _squash(self):
        """Rewrite the file as one line per key so a long session cannot grow it without bound."""
        self.j.compact()
        for k, v in self.state.items():
            self.j.append("set", k=k, v=v)
        self._count = len(self.state)

    def finish(self):
        """Clean end of the session: the file is closed normally, nothing to recover."""
        self.j.close(keep=False)

    def close(self):
        self.j.close(keep=True)


def sweep_old_sessions(max_age_days=30):
    d = _sessions_dir()
    try:
        for n in os.listdir(d):
            p = os.path.join(d, n)
            if n.endswith(".jsonl") and time.time() - os.path.getmtime(p) > max_age_days * 86400:
                os.remove(p)
    except OSError:
        pass
