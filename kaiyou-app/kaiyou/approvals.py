"""Owner approval for commands that are not proven safe (permission tier 3, v5 engineering standards).

A capability's tier comes from facts only (kaiyou/capabilities.py): tier 0 read, 1 change, 2 system,
3 confirm. Tier 3 is the only tier that stops at a gate. A command is approved for one turn at a time:
the owner types the command with `yes` (the confirm_cmd the command itself asks for), or approves the
name for this profile with `approvals.approve(name, minutes)`. Nothing is remembered across restarts
unless the owner writes it, and nothing here ever runs a command by itself.

One prompt per tier:
    0  nothing asked, it only reads
    1  nothing asked, it changes KaiYou's own data (the undo log covers it)
    2  the command asks for its own typed `yes` (see the command's usage)
    3  this module: the owner must approve before it runs

The file is a small JSON map under the profile's data folder. A missing or broken file is treated as
"nothing approved" - it never raises and never grants anything.
"""
import json
import re
import os
import threading
import time

_LOCK = threading.RLock()
_FILE = "approvals.json"

COMMANDS = {
    "approvals": {"usage": "/approvals [list | approve <name> [minutes] | revoke <name> | revoke all]",
                  "desc": "Commands that are not proven safe (tier 3) and need your approval before they run",
                  "group": "Safety"},
}


def _path():
    from . import config
    return os.path.join(config.home(), "data", _FILE)


def _load():
    try:
        with open(_path(), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save(data):
    path = _path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, sort_keys=True)
    os.replace(tmp, path)


def approve(name, minutes=10, reason=""):
    """Approve a command name for `minutes` (0 = until the end of this process). Returns the expiry."""
    n = str(name or "").lstrip("/").lower()
    if not n:
        raise ValueError("a command name is needed")
    with _LOCK:
        data = _load()
        expires = 0.0 if not minutes else time.time() + max(0.0, float(minutes)) * 60.0
        data[n] = {"expires": expires, "reason": str(reason or "")[:200], "at": time.time()}
        _save(data)
        return expires


def revoke(name=None):
    """Remove one approval, or all of them when name is None. Returns how many were removed."""
    with _LOCK:
        data = _load()
        if name is None:
            n = len(data)
            _save({})
            return n
        key = str(name).lstrip("/").lower()
        if key in data:
            del data[key]
            _save(data)
            return 1
        return 0


def allow_once(name):
    """Approve a command for the rest of this process (0 = no expiry). Same as approve(name, 0)."""
    return approve(name, 0)


def approved(name, now=None):
    """True when this command name is approved right now."""
    key = str(name or "").lstrip("/").lower()
    if not key:
        return False
    with _LOCK:
        entry = _load().get(key)
    if not isinstance(entry, dict):
        return False
    expires = entry.get("expires", 0)
    if expires in (0, 0.0):
        return True  # approved until this process ends; the file is cleared on a fresh start
    return float(expires) > (now if now is not None else time.time())


def pending(name):
    """The one-line question to show the owner before a tier-3 command runs, or None if approved."""
    if approved(name):
        return None
    n = str(name or "").lstrip("/").lower()
    return (f"`/{n}` is not proven safe (tier 3: confirm). Approve it with `/approvals approve {n} 10` "
            f"or type `/{n} ... yes`.")


def confirm_prompt(name):
    """The shorter question for a command that asks for a typed `yes` itself (its own usage ends in [yes]).

    Those commands already hold a preview behind the word, so the gate only has to say how to go ahead."""
    if approved(name):
        return None
    n = str(name or "").lstrip("/").lower()
    return (f"`/{n}` needs a typed `yes` (tier 3: confirm). Run `/{n} ... yes`, or approve it once with "
            f"`/approvals approve {n} 10`.")


def asks_yes(usage):
    """True when a command's own usage asks for a typed yes, e.g. `/clean [yes]` or `/kill <name|pid> [yes]`."""
    return bool(re.search(r"\[yes\]", str(usage or ""), re.I))


def listing():
    """[(name, expires, reason)] for everything currently approved."""
    with _LOCK:
        data = _load()
    now = time.time()
    out = []
    for name, entry in sorted(data.items()):
        if not isinstance(entry, dict):
            continue
        expires = entry.get("expires", 0)
        if expires in (0, 0.0) or float(expires) > now:
            out.append((name, expires, entry.get("reason", "")))
    return out


def clear_expired(now=None):
    """Drop expired entries. Returns how many were removed."""
    now = now if now is not None else time.time()
    with _LOCK:
        data = _load()
        keep = {n: e for n, e in data.items()
                if isinstance(e, dict) and (e.get("expires", 0) in (0, 0.0) or float(e.get("expires", 0)) > now)}
        removed = len(data) - len(keep)
        if removed:
            _save(keep)
        return removed


def run(args="", ctx=None):
    """`/approvals [list | approve <name> [minutes] | revoke <name> | revoke all]` - a thin command view."""
    words = str(args or "").split()
    if not words or words[0] in ("list", "status"):
        items = listing()
        if not items:
            return {"text": "No command is approved. Tier 3 commands ask first: `/approvals approve <name> 10`.",
                    "needs_confirm": False, "confirm_cmd": None}
        lines = ["**Approved commands** (tier 3, this profile)"]
        for name, expires, reason in items:
            when = "until KaiYou closes" if expires in (0, 0.0) else time.strftime("%H:%M", time.localtime(expires))
            lines.append(f"- `/{name}` - until {when}" + (f" ({reason})" if reason else ""))
        return {"text": "\n".join(lines), "needs_confirm": False, "confirm_cmd": None}
    action = words[0].lower()
    if action == "approve" and len(words) >= 2:
        name = words[1]
        minutes = 10
        if len(words) >= 3:
            try:
                minutes = max(0, int(float(words[2])))
            except ValueError:
                return {"text": "Usage: `/approvals approve <name> [minutes]`", "needs_confirm": False, "confirm_cmd": None}
        expires = approve(name, minutes)
        when = "until KaiYou closes" if not expires else time.strftime("%H:%M", time.localtime(expires))
        return {"text": f"`/{name.lstrip('/')}` is approved {when}.", "needs_confirm": False, "confirm_cmd": None}
    if action == "revoke":
        if len(words) >= 2 and words[1].lower() == "all":
            n = revoke(None)
            return {"text": f"Removed {n} approval(s).", "needs_confirm": False, "confirm_cmd": None}
        if len(words) >= 2:
            n = revoke(words[1])
            return {"text": (f"Removed the approval for `/{words[1].lstrip('/')}`." if n
                             else f"`/{words[1].lstrip('/')}` was not approved."),
                    "needs_confirm": False, "confirm_cmd": None}
        return {"text": "Usage: `/approvals revoke <name>` or `/approvals revoke all`",
                "needs_confirm": False, "confirm_cmd": None}
    return {"text": "Usage: `/approvals [list | approve <name> [minutes] | revoke <name> | revoke all]`",
            "needs_confirm": False, "confirm_cmd": None}
