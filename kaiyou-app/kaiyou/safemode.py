"""Crash safety for KaiYou's startup and background threads.

* Safe mode: a marker file is written when the service starts and removed once KaiYou has run for a while
  (or shut down cleanly). If the marker is still there at the next start, the last start crashed, so this start
  skips user plugins and self-built plugins (the usual cause) and says so. Two clean runs clear it.
* Error hooks: uncaught errors in background threads are logged to kaiyou.log instead of vanishing, and counted
  so /selfcheck can report them.

`/safemode` shows the state; `/safemode off` clears it; `/safemode on` forces it for the next start.
"""
import json
import logging
import os
import sys
import threading
import time

from kaiyou import config

log = logging.getLogger("kaiyou")
HEALTHY_AFTER = 90  # seconds of running before a start counts as good
_errors = []
_state = {"safe": False, "reason": ""}


def _marker():
    return os.path.join(config.home(), "data", "starting.json")


def _read():
    try:
        with open(_marker(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return None


def _write(d):
    try:
        os.makedirs(os.path.dirname(_marker()), exist_ok=True)
        tmp = _marker() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f)
        os.replace(tmp, _marker())
    except Exception:
        log.debug("safemode marker not written", exc_info=True)


def begin():
    """Call once at service start. Returns True when this start should run in safe mode."""
    prev = _read()
    forced = bool(prev and prev.get("force"))
    crashed = bool(prev and prev.get("pid") and prev.get("pid") != os.getpid() and not prev.get("clean"))
    clean_runs = int(prev.get("clean_runs", 0)) if prev and prev.get("safe") else 0
    safe = forced or crashed or (bool(prev and prev.get("safe")) and clean_runs < 2)
    reason = ("you asked for it" if forced else "the last start didn't finish" if crashed
              else "recovering from a crash" if safe else "")
    _state.update(safe=safe, reason=reason)
    _write({"pid": os.getpid(), "t": time.time(), "clean": False, "safe": safe, "clean_runs": clean_runs})
    if safe:
        log.warning("Starting in safe mode: %s", reason)
    return safe


def mark_healthy():
    """Call when KaiYou has run long enough (or is shutting down normally)."""
    d = _read() or {}
    if d.get("pid") not in (None, os.getpid()):
        return
    runs = int(d.get("clean_runs", 0)) + (1 if d.get("safe") else 0)
    still_safe = bool(d.get("safe")) and runs < 2
    _write({"pid": os.getpid(), "t": time.time(), "clean": True, "safe": still_safe, "clean_runs": runs})


def healthy_timer():
    t = threading.Timer(HEALTHY_AFTER, mark_healthy)
    t.daemon = True
    t.start()
    return t


def is_safe():
    return _state["safe"]


def reason():
    return _state["reason"]


def install_hooks():
    """Log uncaught errors from background threads (they otherwise disappear under pythonw)."""
    def thread_hook(args):
        if issubclass(args.exc_type, SystemExit):
            return
        name = getattr(args.thread, "name", "thread")
        _errors.append((time.time(), name, f"{args.exc_type.__name__}: {args.exc_value}"[:200]))
        del _errors[:-50]
        log.error("Uncaught error in %s", name, exc_info=(args.exc_type, args.exc_value, args.exc_traceback))
    threading.excepthook = thread_hook


def recent_errors(hours=24):
    cut = time.time() - hours * 3600
    return [e for e in _errors if e[0] >= cut]


COMMANDS = {"safemode": {"usage": "/safemode [on|off]",
                         "desc": "Show or change safe mode (starts without plugins after a crash)", "group": "Safety"}}


def run(name, args=""):
    a = args.strip().lower()
    if a == "off":
        _write({"pid": None, "t": time.time(), "clean": True, "safe": False, "clean_runs": 0})
        _state.update(safe=False, reason="")
        return {"text": "Safe mode is off. Plugins load again at the next start."}
    if a == "on":
        d = _read() or {}
        d["force"] = True
        _write(d)
        return {"text": "The next start will be in safe mode (no plugins). `/safemode off` undoes it."}
    errs = recent_errors()
    lines = [("**Safe mode is on** (" + reason() + "). Your plugins were not loaded this time. "
              "After two clean runs it turns off by itself, or type `/safemode off`.") if is_safe()
             else "Safe mode is off. If KaiYou ever crashes while starting, the next start skips plugins automatically."]
    if errs:
        lines.append(f"\nBackground errors in the last 24 h: {len(errs)} (details in kaiyou.log)")
        lines += [f"- {time.strftime('%H:%M', time.localtime(t))} {n}: {m}" for t, n, m in errs[-5:]]
    return {"text": "\n".join(lines)}


if __name__ == "__main__":  # pragma: no cover
    print(run("safemode", " ".join(sys.argv[1:]))["text"])
