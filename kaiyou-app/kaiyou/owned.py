"""Closed means closed: the background processes KaiYou started, and stopping them when it closes.

Call `track(proc)` for anything that works for KaiYou (model worker, encoder, test run). Do not track programs opened
for the user, such as FL Studio, a file browser or the Blender window: those stay open.
"""
import os
import subprocess
import sys
import threading
import time

NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
_lock = threading.Lock()
_procs = []
_ollama = []  # the server KaiYou started itself, if any


def track(proc):
    """Remember a process until it ends. Returns it, so it can wrap Popen."""
    with _lock:
        _procs[:] = [p for p in _procs if p.poll() is None]
        _procs.append(proc)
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
    return proc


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
    return True


def stop_all():
    """Stop every tracked process. Called last, after the normal shutdown had its chance."""
    with _lock:
        procs, _procs[:] = [p for p in _procs if p.poll() is None], []
    for p in procs:
        kill_tree(p)
    return len(procs)
