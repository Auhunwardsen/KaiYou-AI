"""
Change journal - every change KaiYou makes to your PC is recorded here so it can be undone.

Each entry: {"id", "time", "kind", "desc", "undo": {...}, "reverted": bool}
Undo kinds understood by revert():
  {"type": "registry", "hive": "HKCU"|"HKLM", "path": str, "name": str, "old": value|None, "regtype": int}
  {"type": "moves", "pairs": [[new_path, original_path], ...]}         # moved files go back
  {"type": "command", "cmd": [..]}                                      # e.g. powercfg /setactive <old guid>
  {"type": "appx", "names": [...]}                                      # informational: reinstall from Store
  {"type": "cleared", "what": str, "bytes": int}                        # caches/temp files that rebuild: cannot be undone
Stored as JSON lines in ~/KaiYou/data/changes.jsonl (KAIYOU_HOME override).
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time

from kaiyou.replies import reply as _r

_LOCK = threading.Lock()
IS_WIN = sys.platform == "win32"


def _path():
    home = os.environ.get("KAIYOU_HOME") or os.path.join(os.path.expanduser("~"), "KaiYou")
    d = os.path.join(home, "data")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "changes.jsonl")


def _load():
    try:
        with open(_path(), encoding="utf-8") as f:
            return [json.loads(l) for l in f if l.strip()]
    except FileNotFoundError:
        return []


def _save(entries):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e) + "\n")
    os.replace(tmp, _path())


def record(kind, desc, undo):
    """Log a change. Returns the entry id."""
    with _LOCK:
        entries = _load()
        eid = (entries[-1]["id"] + 1) if entries else 1
        entries.append({"id": eid, "time": time.time(), "kind": kind, "desc": desc, "undo": undo, "reverted": False})
        _save(entries)
        return eid


def listing(include_reverted=False):
    return [e for e in _load() if include_reverted or not e["reverted"]]


def _revert_one(e):
    u = e["undo"]
    t = u.get("type")
    if t == "registry":
        if not IS_WIN:
            return "skipped (not Windows)"
        import winreg
        hive = winreg.HKEY_CURRENT_USER if u.get("hive", "HKCU") == "HKCU" else winreg.HKEY_LOCAL_MACHINE
        with winreg.CreateKey(hive, u["path"]) as k:
            if u.get("old") is None:
                try:
                    winreg.DeleteValue(k, u["name"])
                except OSError:
                    pass
            else:
                winreg.SetValueEx(k, u["name"], 0, u.get("regtype", winreg.REG_DWORD), u["old"])
        return "restored"
    if t == "moves":
        back, missing = 0, 0
        for new, orig in reversed(u["pairs"]):
            if os.path.exists(new) and not os.path.exists(orig):
                os.makedirs(os.path.dirname(orig), exist_ok=True)
                shutil.move(new, orig)
                back += 1
            else:
                missing += 1
        # remove folders the operation created if they are now empty
        for d in sorted({os.path.dirname(n) for n, _ in u["pairs"]}, key=len, reverse=True):
            try:
                os.rmdir(d)
            except OSError:
                pass
        return f"moved {back} file(s) back" + (f", {missing} already moved/renamed by you" if missing else "")
    if t == "command":
        flags = 0x08000000 if IS_WIN else 0
        subprocess.run(u["cmd"], capture_output=True, timeout=30, creationflags=flags)
        return "restored"
    if t == "restore_files":  # self-repair: put the backed-up files back, set aside files it created
        back = 0
        for backup, target in u.get("pairs", []):
            if os.path.exists(backup):
                os.makedirs(os.path.dirname(target), exist_ok=True)
                shutil.copy2(backup, target)
                back += 1
        moved = 0
        for target in u.get("created", []):
            if os.path.exists(target):
                dest = os.path.join(u.get("quarantine") or os.path.dirname(target), os.path.basename(target))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                shutil.move(target, dest)
                moved += 1
        return f"restored {back} file(s)" + (f", set aside {moved} new file(s)" if moved else "") + "; restart KaiYou"
    if t == "cleared":
        return "cannot be undone (these files rebuild themselves); nothing to restore"
    if t == "appx":
        return "reinstall from the Microsoft Store: " + ", ".join(u.get("names", []))
    return "nothing to undo"


def revert(target="last"):
    """target: 'last', 'all', or an id. Returns a text report."""
    with _LOCK:
        entries = _load()
        live = [e for e in entries if not e["reverted"]]
        if not live:
            return "Nothing to revert - KaiYou hasn't changed anything (or it's all undone)."
        if target == "all":
            chosen = list(reversed(live))
        elif target == "last":
            chosen = [live[-1]]
        else:
            chosen = [e for e in live if str(e["id"]) == str(target)]
            if not chosen:
                return f"No active change #{target}. `/changes` lists them."
        lines = []
        for e in chosen:
            try:
                res = _revert_one(e)
                e["reverted"] = True
                lines.append(f"#{e['id']} {e['desc']}: {res}")
            except Exception as ex:
                lines.append(f"#{e['id']} {e['desc']}: FAILED ({ex})")
        _save(entries)
        return "\n".join(lines)


# ---- command module contract (same as optimize/pctools) ----
COMMANDS = {
    "changes": {"usage": "/changes", "desc": "Everything KaiYou has changed on your PC (all undoable)", "group": "Safety"},
    "revert": {"usage": "/revert [last|all|<id>] [yes]", "desc": "Undo KaiYou's changes - one or all", "group": "Safety"},
    "restorepoint": {"usage": "/restorepoint [yes]", "desc": "Create a Windows System Restore point (admin prompt)", "group": "Safety"},
}


def run(name, args=""):
    a = (args or "").split()
    try:
        if name == "changes":
            items = listing()
            if not items:
                return _r("KaiYou hasn't changed anything on this PC. Every future change shows up here and can be undone with /revert.")
            rows = [f"- **#{e['id']}** {time.strftime('%b %d %H:%M', time.localtime(e['time']))} - {e['desc']}" for e in items[-40:]]
            return _r("## Changes KaiYou made (undoable)\n" + "\n".join(rows) + "\n\n`/revert` undoes the last one, "
                      "`/revert <id>` a specific one, `/revert all` everything.")
        if name == "revert":
            target = next((x for x in a if x != "yes"), "last")
            if a[-1:] != ["yes"]:
                items = listing()
                if not items:
                    return _r("Nothing to revert.")
                which = items if target == "all" else ([items[-1]] if target == "last" else [e for e in items if str(e["id"]) == target])
                return {"text": "Will undo:\n" + "\n".join(f"- #{e['id']} {e['desc']}" for e in reversed(which)),
                        "needs_confirm": True, "confirm_cmd": f"/revert {target} yes"}
            return _r(revert(target))
        if name == "restorepoint":
            if not IS_WIN:
                return _r("System Restore is Windows-only.")
            if a[-1:] != ["yes"]:
                return {"text": "Creates a Windows System Restore point named 'KaiYou'. Windows will ask for admin "
                                "permission. (Windows allows one restore point per 24 h by default.)",
                        "needs_confirm": True, "confirm_cmd": "/restorepoint yes"}
            import ctypes
            ps = "Checkpoint-Computer -Description 'KaiYou' -RestorePointType MODIFY_SETTINGS; Read-Host 'Done - press Enter'"
            ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", f'-NoProfile -Command "{ps}"', None, 1)
            return _r("Opened the restore-point window - approve the Windows prompt.")
    except Exception as e:
        return _r(f"Journal error: {e}")
    return _r(f"Unknown command /{name}")
