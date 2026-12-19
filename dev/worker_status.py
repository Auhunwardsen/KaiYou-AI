"""Small status files shared by local_worker.py (writes) and claude_monitor.py (reads).

Kept in dev/.worker, which is never committed or packaged: status.json, history.json, the diffs and a stop request.
"""
import contextlib
import json
import os
import threading
import time

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".worker")
KEEP = 30         # finished runs kept in the history
STALE_AFTER = 30  # seconds without a heartbeat before a run counts as lost


def _path(name, folder=None):
    return os.path.join(folder or FOLDER, name)


def read(name, default, folder=None):
    try:
        with open(_path(name, folder), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return default
    return data if isinstance(data, type(default)) else default


def write(name, data, folder=None):
    """Replace the file in one step, so the monitor never reads half of it."""
    os.makedirs(folder or FOLDER, exist_ok=True)
    path = _path(name, folder)
    temp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"  # the window and the runner may both write
    with open(temp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    for attempt in range(5):  # Windows refuses the swap for the instant the monitor has the file open
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            time.sleep(0.05 * (attempt + 1))


@contextlib.contextmanager
def locked(name, wait=10, folder=None):
    """Only one program at a time may be inside. The system frees the lock when a program dies. Raises TimeoutError."""
    os.makedirs(folder or FOLDER, exist_ok=True)
    with open(_path(name + ".lock", folder), "a+b") as f:
        end = time.time() + wait
        while True:
            try:
                f.seek(0)
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= end:
                    raise TimeoutError(f"{name} is in use") from None
                time.sleep(0.05)
        try:
            yield
        finally:
            f.seek(0)
            if os.name == "nt":
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(f, fcntl.LOCK_UN)


def stop_requested(folder=None):
    return os.path.exists(_path("stop.json", folder))


def clear_stop(folder=None):
    try:
        os.remove(_path("stop.json", folder))
    except OSError:
        pass


def request_stop(folder=None):
    write("stop.json", {"time": time.time()}, folder)


class Run:
    """One worker run. `beat()` is called every few seconds and doubles as the stop check."""

    def __init__(self, task, model, tries, folder=None, fresh=True):
        self.folder = folder
        self.data = {"id": time.strftime("%Y%m%d-%H%M%S"), "task": task, "model": model, "tries": tries, "try": 1,
                     "step": "Starting", "started": time.time(), "state": "running"}
        if fresh:
            clear_stop(folder)  # a request left from an earlier run
        self.update()

    def update(self, **fields):
        self.data.update(fields, beat=time.time())
        write("status.json", self.data, self.folder)

    def beat(self):
        self.update()
        return "stopped from the monitor" if stop_requested(self.folder) else None

    def finish(self, state, result, diff=""):
        """state: ready, failed or stopped. Adds the run to the history and drops diffs older than KEEP runs."""
        name = ""
        if diff:
            name = self.data["id"] + ".diff.txt"
            os.makedirs(self.folder or FOLDER, exist_ok=True)
            with open(_path(name, self.folder), "w", encoding="utf-8", newline="\n") as f:
                f.write(diff + "\n")
        self.update(state=state, step="Finished", result=result, diff=name, ended=time.time())
        runs = [self.data] + read("history.json", [], self.folder)
        for old in runs[KEEP:]:
            if old.get("diff"):
                try:
                    os.remove(_path(os.path.basename(old["diff"]), self.folder))
                except OSError:
                    pass
        write("history.json", runs[:KEEP], self.folder)


def current(folder=None, now=None):
    """The latest run, or {} when there was none. A run that stopped reporting gets the state "lost"."""
    data = read("status.json", {}, folder)
    if data.get("state") == "running" and (now or time.time()) - data.get("beat", 0) > STALE_AFTER:
        data["state"] = "lost"
    return data
