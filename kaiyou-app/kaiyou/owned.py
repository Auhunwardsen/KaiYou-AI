"""Closed means closed: the background processes KaiYou started, and stopping them when it closes.

Call `track(proc)` for anything that works for KaiYou (model worker, encoder, test run). Do not track programs opened
for the user, such as FL Studio, a file browser or the Blender window: those stay open.
"""
from contextlib import contextmanager
import errno
import json
import os
import subprocess
import sys
import threading
import time

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_lock = threading.Lock()
_procs = []
_ollama = []  # the server KaiYou started itself, if any
_job = []  # Windows: [job handle] once made, [None] if it cannot be made
_watch = []  # Linux and macOS: [watchdog process] once started, [None] if it cannot be started

# If KaiYou crashes or is killed, tracked helpers must not outlive it. Windows: a Job Object that kills its members
# when the last handle (held only by KaiYou) closes. Linux and macOS: a small watchdog process, in its own session,
# that kills the helpers when its input pipe from KaiYou closes. Any failure leaves things as they were.
_WATCHDOG = r"""
import sys, psutil
mine = []
for line in sys.stdin:
    try:
        pid, made = line.split()
        mine.append((int(pid), float(made)))
    except ValueError:
        pass
for pid, made in mine:
    try:
        p = psutil.Process(pid)
        if abs(p.create_time() - made) > 1.0:
            continue
        for q in [*p.children(recursive=True), p]:
            try:
                q.kill()
            except Exception:
                pass
    except Exception:
        pass
"""


def _make_job():
    import ctypes
    from ctypes import wintypes
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    k.CreateJobObjectW.restype = wintypes.HANDLE
    k.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k.SetInformationJobObject.restype = wintypes.BOOL
    k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k.AssignProcessToJobObject.restype = wintypes.BOOL
    k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k.OpenProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    k.CloseHandle.restype = wintypes.BOOL

    class Basic(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD),
                    ("SchedulingClass", wintypes.DWORD)]

    class IoCounters(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

    class Extended(ctypes.Structure):
        _fields_ = [("Basic", Basic), ("Io", IoCounters), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    job = k.CreateJobObjectW(None, None)
    if not job:
        return None
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE, nothing else: children may start children
    if not k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):  # ExtendedLimitInformation
        k.CloseHandle(job)
        return None
    return k, job


def _guard(proc):
    """Make `proc` end if KaiYou dies without closing normally. Never raises."""
    try:
        if sys.platform == "win32":
            with _lock:
                if not _job:
                    _job.append(_make_job())
                made = _job[0]
            if made:
                k, job = made
                handle = k.OpenProcess(0x0101, False, proc.pid)  # SET_QUOTA | TERMINATE
                if handle:
                    try:
                        k.AssignProcessToJobObject(job, handle)
                    finally:
                        k.CloseHandle(handle)
        elif not getattr(sys, "frozen", False):
            import psutil
            made = psutil.Process(proc.pid).create_time()
            with _lock:
                if not _watch:
                    try:
                        _watch.append(subprocess.Popen([sys.executable, "-c", _WATCHDOG], stdin=subprocess.PIPE,
                                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                                       start_new_session=True, text=True))
                    except Exception:
                        _watch.append(None)
                if _watch[0] is not None:
                    _watch[0].stdin.write(f"{proc.pid} {made}\n")
                    _watch[0].stdin.flush()
    except Exception:
        pass


@contextmanager
def lease(path):
    """Yield True if this process got the lock file, False if another holds it. The system frees it on any exit."""
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def track(proc):
    """Remember a process until it ends. Returns it, so it can wrap Popen."""
    with _lock:
        _procs[:] = [p for p in _procs if p.poll() is None]
        _procs.append(proc)
    _guard(proc)
    return proc


def running():
    with _lock:
        return [p for p in _procs + _ollama if p.poll() is None]


def kill_tree(proc):
    """Stop a process and everything it started."""
    if proc.poll() is not None:
        return
    try:
        import psutil
        family = psutil.Process(proc.pid).children(recursive=True)
    except Exception:
        family = []
    if sys.platform == "win32":
        try:
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=15,
                           creationflags=NO_WINDOW)
        except Exception:
            pass
    for p in [*family, proc]:
        try:
            p.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=5)
    except Exception:
        pass


def start_ollama(executable, env):
    """Start the Ollama server and remember that it is ours."""
    proc = subprocess.Popen([executable, "serve"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, cwd=os.path.dirname(executable) or None, env=env,
                            creationflags=NO_WINDOW)
    with _lock:
        _ollama[:] = [proc]
    try:
        import psutil
        _write_ours(proc.pid, psutil.Process(proc.pid).create_time())
    except Exception:
        pass
    return proc


def _ours_file():
    from kaiyou import config
    return config.path("data", "ollama_ours.json")


def _write_ours(pid, created):
    os.makedirs(os.path.dirname(_ours_file()), exist_ok=True)
    with open(_ours_file(), "w", encoding="utf-8") as f:
        json.dump({"pid": pid, "created": created}, f)


def _forget_ours():
    try:
        os.remove(_ours_file())
    except OSError:
        pass


class _Adopted:
    """A process from an earlier KaiYou run, with just enough of Popen for kill_tree."""

    def __init__(self, ps):
        self.pid = ps.pid
        self._ps = ps

    def poll(self):
        try:
            return None if self._ps.is_running() and self._ps.status() != "zombie" else 0
        except Exception:
            return 0

    def wait(self, timeout=None):
        self._ps.wait(timeout)

    def kill(self):
        self._ps.kill()


def adopt_ollama():
    """Recognise a server that an earlier KaiYou run started, so closing can stop it. True if adopted.

    Needs the same pid, the same creation time (within a second) and "ollama" in the process name. Anything else is
    someone else's program and is never touched."""
    with _lock:
        if any(p.poll() is None for p in _ollama):
            return True
    try:
        with open(_ours_file(), "r", encoding="utf-8") as f:
            saved = json.load(f)
        import psutil
        ps = psutil.Process(int(saved["pid"]))
        if abs(ps.create_time() - float(saved["created"])) <= 1.0 and "ollama" in ps.name().lower():
            with _lock:
                _ollama[:] = [_Adopted(ps)]
            return True
    except Exception:
        pass
    _forget_ours()
    return False


def stop_ollama(loaded_models, wait=3.0):
    """Stop the server only if KaiYou started it and no other program has a model loaded.

    `loaded_models()` lists what is in memory after KaiYou unloaded its own models. If that cannot be read, the
    server stays: leaving it running is safer than breaking another program."""
    with _lock:
        mine = [p for p in _ollama if p.poll() is None]
        _ollama.clear()
    if not mine:
        return False
    try:
        end = time.time() + wait  # unloading takes a moment
        while loaded_models():
            if time.time() > end:
                return False
            time.sleep(0.2)
    except Exception:
        return False
    for p in mine:
        kill_tree(p)
    _forget_ours()
    return True


def stop_all():
    """Stop every tracked process. Called last, after the normal shutdown had its chance."""
    with _lock:
        procs, _procs[:] = [p for p in _procs if p.poll() is None], []
    for p in procs:
        kill_tree(p)
    with _lock:
        watch, _watch[:] = list(_watch), []
    for w in watch:  # normal close: nothing is left for the watchdog to do
        try:
            w.stdin.close()
        except Exception:
            pass
    return len(procs)
