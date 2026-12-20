"""One-click diagnostic bundle (v5 engineering standards, T-15).

`/diagnostics` writes a single ZIP with what a person or an AI needs to help: hardware, the app
version, the generation profile, recent timings and errors, and the last lines of the log. Everything
is local; nothing is sent anywhere, and there is no telemetry.

Secrets and personal paths are redacted before anything is written:
  * values under a key that looks like a secret (key, token, password, secret, cookie, auth, credential)
    become "[redacted]"
  * the user's home folder, profile name and any Windows user path become "[path]"
  * a URL with a user:password@ part loses the credentials
  * long hex/base64-looking strings (32+ chars) become "[redacted]"

The bundle is written under <home>/exports/diagnostics/kaiyou-diagnostics-<stamp>.zip and the path is
returned. A failure to read one source never stops the bundle: the section says why it is empty.
"""
import json
import os
import re
import sys
import time
import zipfile

APP_NAME = "KaiYou"
_SECRET_KEY = re.compile(r"(?i)(key|token|secret|passw|pwd|cookie|auth|credential|session|signature)")
_HOME_PATH = re.compile(r"(?i)(?:[a-z]:\\users\\|/home/|/users/)[^\\/\s\"']+")
_HEXISH = re.compile(r"\b[A-Za-z0-9_\-]{32,}\b")
_URL_CREDS = re.compile(r"(?i)(https?://)([^/@\s]+)@")
_IPV4 = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def redact_text(text):
    """Remove secrets and personal paths from one string."""
    s = str(text or "")
    s = _URL_CREDS.sub(r"\1[redacted]@", s)
    s = _HOME_PATH.sub("[path]", s)
    s = _HEXISH.sub("[redacted]", s)
    return s


def redact(value, depth=0):
    """Recursively redact a JSON-like value. Keys that look like secrets lose their value."""
    if depth > 8:
        return "[deep]"
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if _SECRET_KEY.search(str(k)):
                out[str(k)] = "[redacted]"
            else:
                out[str(k)] = redact(v, depth + 1)
        return out
    if isinstance(value, (list, tuple)):
        return [redact(v, depth + 1) for v in value]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact_text(value)


def _version():
    try:
        from . import __version__ as v
        return str(v)
    except Exception:
        pass
    try:
        from . import updater
        return str(getattr(updater, "VERSION", "") or "")
    except Exception:
        return ""


def _hardware():
    try:
        from . import hwprofile
        hw = hwprofile.detect()
        return redact({"cpu": (hw.get("cpu") or {}).get("name"), "threads": (hw.get("cpu") or {}).get("threads"),
                       "ram_gb": hw.get("ram_gb"), "gpus": hw.get("gpus") or [],
                       "fingerprint": hwprofile.fingerprint(hw)})
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _timings():
    """Recent learning events (area, event, ok, seconds) - the app's own timings."""
    try:
        from . import learn
        rows = learn.events()[-80:]
        return redact([{k: r.get(k) for k in ("a", "e", "ok", "s", "t") if k in r} for r in rows])
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _errors():
    try:
        from . import learn
        rows = [r for r in learn.events() if r.get("ok") is False]
        return redact([{k: r.get(k) for k in ("a", "e", "s", "t", "d") if k in r} for r in rows[-40:]])
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _log_tail(lines=200):
    try:
        from . import config
        path = os.path.join(config.home(), "data", "kaiyou.log")
        if not os.path.exists(path):
            return {"error": "no log file yet"}
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            size = f.tell()
            f.seek(max(0, size - 200_000))
            data = f.read().decode("utf-8", "replace")
        tail = "\n".join(data.splitlines()[-lines:])
        return redact_text(tail)
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def _settings():
    """Settings with every secret and path removed (never the whole config verbatim)."""
    try:
        from . import config
        cfg = config.Config().as_dict()
        keep = ("name", "model", "lite_model", "lite", "embed_model", "num_ctx", "keep_alive", "port",
                "video_encoder", "cache_max_mb", "memory_max_mb", "self_repair", "agent_tools", "tone")
        return redact({k: cfg.get(k) for k in keep if k in cfg})
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}


def collect():
    """Everything the bundle holds, as one redacted dict."""
    return {
        "created": time.strftime("%Y-%m-%d %H:%M:%S"),
        "app": {"name": APP_NAME, "version": _version(), "python": sys.version.split()[0], "platform": sys.platform},
        "hardware": _hardware(),
        "settings": _settings(),
        "timings": _timings(),
        "errors": _errors(),
        "knowledge": _knowledge(),
    }


def _knowledge():
    """What the profile's shared knowledge store holds: counts and whether the file is intact. No record text."""
    try:
        from . import hexstore
        store = hexstore.shared_store()
        st = store.stats()
        ok, msg = store.verify()
        return {"rev": st.get("rev"), "records": st.get("records"), "bytes": st.get("bytes"),
                "budget_bytes": st.get("budget_bytes"), "intact": bool(ok), "verify": redact_text(msg)}
    except Exception as exc:
        return {"error": redact_text(f"{type(exc).__name__}: {exc}")}


def write_bundle(dest_dir=None):
    """Write the ZIP and return its path. Raises OSError only when the file cannot be written at all."""
    from . import config
    dest_dir = dest_dir or os.path.join(config.home(), "exports", "diagnostics")
    os.makedirs(dest_dir, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    path = os.path.join(dest_dir, f"kaiyou-diagnostics-{stamp}.zip")
    data = collect()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.json", json.dumps(data, indent=2, sort_keys=True))
        z.writestr("hardware.md", _hardware_md(data.get("hardware") or {}))
        z.writestr("log.txt", str(_log_tail()))
    return path


def _hardware_md(hw):
    if not isinstance(hw, dict) or "error" in hw:
        return f"# Hardware\n\nCould not read: {hw.get('error') if isinstance(hw, dict) else hw}\n"
    lines = ["# Hardware", "", f"- CPU: {hw.get('cpu')} ({hw.get('threads')} threads)",
             f"- RAM: {hw.get('ram_gb')} GB"]
    for g in hw.get("gpus") or []:
        lines.append(f"- GPU: {g.get('name')} ({(g.get('vendor') or '?').upper()}, "
                     f"{g.get('vram_gb') or '?'} GB, from {g.get('source')})")
    return "\n".join(lines) + "\n"


COMMANDS = {
    "diagnostics": {"usage": "/diagnostics [folder]", "group": "Self",
                    "desc": "Write one ZIP with hardware, timings and errors (secrets and paths removed)"},
}


def run(args="", ctx=None):
    """`/diagnostics [folder]` - write the bundle and report where it went."""
    folder = (args or "").strip() or None
    try:
        path = write_bundle(folder)
    except OSError as e:
        return {"text": f"Could not write the diagnostic bundle: {e}", "needs_confirm": False, "confirm_cmd": None}
    return {"text": f"Wrote the diagnostic bundle: `{path}`\nIt holds hardware, settings, recent timings and "
                    f"errors, and the log tail. Secrets and personal paths were removed. Nothing was sent anywhere.",
            "needs_confirm": False, "confirm_cmd": None}
