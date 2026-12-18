"""
Daily helpers: /today brief, /go launch sets, /remind reminders.
Reads only KaiYou's own data files; launching apps only happens when you run /go.
Contract: COMMANDS + run(name, args) -> {"text","needs_confirm","confirm_cmd"} ; on_idle(ctx) -> alert or None
"""
import glob
import json
import os
import re
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta

IS_WIN = sys.platform == "win32"
from nova import config


def _data():
    return os.path.join(config.home(), "data")

COMMANDS = {
    "today": {"usage": "/today", "desc": "Daily brief: todos, reminders, alerts, price drops, studio time, recent changes", "group": "Daily"},
    "go": {"usage": "/go <name> | /go add <name> <app/folder/url>... | /go list | /go remove <name>",
           "desc": "Launch sets - open several apps/folders with one command (e.g. /go studio)", "group": "Daily"},
    "remind": {"usage": "/remind <when> <text>  (in 20m, at 7pm, tomorrow 9am) | /remind list | /remind clear <n>",
               "desc": "Reminders that pop up in KaiYou", "group": "Daily"},
}

DEFAULT_SETS = {
    "studio": ["fl", os.path.join(os.path.expanduser("~"), "Documents", "FL Companion", "Exports")],
}


def _r(t, **kw):
    d = {"text": t, "needs_confirm": False, "confirm_cmd": None}
    d.update(kw)
    return d


def _jload(name, default):
    try:
        with open(os.path.join(_data(), name), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def _jsave(name, obj):
    os.makedirs(_data(), exist_ok=True)
    tmp = os.path.join(_data(), name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)
    os.replace(tmp, os.path.join(_data(), name))


# ------------------------------------------------------------------ /remind
def parse_when(text, now=None):
    """Returns (due_timestamp, remaining_text) or (None, text)."""
    now = now or datetime.now()
    t = text.strip()
    m = re.match(r"in\s+(\d+)\s*(s|sec|secs|m|min|mins|minutes?|h|hr|hrs|hours?|d|days?)\b\s*(.*)", t, re.I)
    if m:
        n, unit = int(m.group(1)), m.group(2).lower()[0]
        delta = {"s": timedelta(seconds=n), "m": timedelta(minutes=n), "h": timedelta(hours=n), "d": timedelta(days=n)}[unit]
        return (now + delta).timestamp(), m.group(3)
    m = re.match(r"(tomorrow\s+)?(?:at\s+)?(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\b\s*(.*)", t, re.I)
    if m and (m.group(1) or m.group(4) or m.group(3) or t.lower().startswith("at")):
        h, mi = int(m.group(2)), int(m.group(3) or 0)
        ap = (m.group(4) or "").lower()
        if ap == "pm" and h < 12:
            h += 12
        if ap == "am" and h == 12:
            h = 0
        if h > 23 or mi > 59:
            return None, text
        due = now.replace(hour=h, minute=mi, second=0, microsecond=0)
        if m.group(1):
            due += timedelta(days=1)
        elif due <= now:
            due += timedelta(days=1)
        return due.timestamp(), m.group(5)
    return None, text


def remind(args):
    rs = _jload("reminders.json", [])
    a = args.strip()
    if not a or a == "list":
        live = [r for r in rs if not r.get("done")]
        if not live:
            return _r("No reminders. Example: `/remind in 30m check the mixdown` or `/remind at 7pm studio session`")
        return _r("## Reminders\n" + "\n".join(
            f"{i + 1}. {datetime.fromtimestamp(r['due']).strftime('%a %I:%M %p')} - {r['text']}" for i, r in enumerate(live)))
    if a.startswith("clear"):
        live = [r for r in rs if not r.get("done")]
        n = a.split()[1] if len(a.split()) > 1 else "all"
        if n == "all":
            for r in live:
                r["done"] = True
        elif n.isdigit() and 0 < int(n) <= len(live):
            live[int(n) - 1]["done"] = True
        _jsave("reminders.json", rs)
        return _r("Cleared.")
    due, text = parse_when(a)
    if not due or not text.strip():
        return _r("I couldn't read the time. Try: `/remind in 20m stretch`, `/remind at 9:30pm export stems`, "
                  "`/remind tomorrow 10am call the studio`")
    rs.append({"due": due, "text": text.strip(), "done": False, "created": time.time()})
    _jsave("reminders.json", rs)
    return _r(f"Okay - {datetime.fromtimestamp(due).strftime('%a %I:%M %p')}: {text.strip()}")


def due_reminders():
    rs = _jload("reminders.json", [])
    now = time.time()
    hits = [r for r in rs if not r.get("done") and r["due"] <= now]
    for r in hits:
        r["done"] = True
    if hits:
        _jsave("reminders.json", rs)
    return hits


# ------------------------------------------------------------------ /go launch sets
def _find_fl():
    for pat in [r"C:\Program Files\Image-Line\FL Studio*\FL64.exe", r"C:\Program Files (x86)\Image-Line\FL Studio*\FL.exe"]:
        hits = sorted(glob.glob(pat))
        if hits:
            return hits[-1]
    return None


def _launch(target):
    t = os.path.expandvars(os.path.expanduser(target))
    if t.lower() in ("fl", "fl studio", "flstudio"):
        t = _find_fl() or ""
        if not t:
            return "FL Studio not found"
    if t.lower() in ("companion", "fl companion"):
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        for d in (os.path.join(os.path.dirname(here), "FL Companion"), os.path.join(os.path.dirname(here), "fl-companion")):
            p = os.path.join(d, "companion.pyw")
            if os.path.exists(p):
                exe = sys.executable.replace("python.exe", "pythonw.exe")
                subprocess.Popen([exe, p], cwd=d, creationflags=0x08000000 if IS_WIN else 0)
                return "opened FL Companion"
        return "FL Companion not found"
    try:
        if IS_WIN:
            os.startfile(t)  # noqa - apps, folders, files, URLs
        else:
            subprocess.Popen(["xdg-open", t], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return f"opened {t}"
    except Exception as e:
        return f"couldn't open {t} ({e})"


def go(args):
    sets = _jload("launch_sets.json", None)
    if sets is None:
        sets = dict(DEFAULT_SETS)
        sets["studio"] = ["fl", "companion"] + sets["studio"][1:]
        _jsave("launch_sets.json", sets)
    parts = args.split()
    if not parts or parts[0] == "list":
        if not sets:
            return _r("No launch sets yet. `/go add studio fl companion \"D:\\Samples\"`")
        return _r("## Launch sets\n" + "\n".join(f"- **{k}**: " + ", ".join(v) for k, v in sets.items()) +
                  "\n\n`/go <name>` runs one. `/go add <name> <things...>` makes one (apps, folders, files, URLs; "
                  "`fl` and `companion` are shortcuts).")
    if parts[0] == "add" and len(parts) >= 3:
        import shlex
        items = shlex.split(args, posix=not IS_WIN)[2:]
        sets[parts[1].lower()] = [i.strip('"') for i in items]
        _jsave("launch_sets.json", sets)
        return _r(f"Saved launch set **{parts[1]}**: {', '.join(sets[parts[1].lower()])}")
    if parts[0] == "remove" and len(parts) == 2:
        sets.pop(parts[1].lower(), None)
        _jsave("launch_sets.json", sets)
        return _r(f"Removed {parts[1]}.")
    name = parts[0].lower()
    if name not in sets:
        return _r(f"No launch set '{name}'. `/go list` shows them.")
    return _r(f"**{name}**: " + "; ".join(_launch(t) for t in sets[name]))


# ------------------------------------------------------------------ /today
def _todos():
    for db in glob.glob(os.path.join(_data(), "*.db")) + glob.glob(os.path.join(_data(), "*.sqlite*")):
        try:
            con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=1)
            rows = con.execute("SELECT text FROM items WHERE kind='todo' AND (done=0 OR done IS NULL) "
                               "ORDER BY id DESC LIMIT 8").fetchall()
            con.close()
            return [r[0] for r in rows]
        except Exception:
            continue
    return []


def _fmt_min(m):
    m = int(round(m))
    return f"{m // 60} h {m % 60:02d} min" if m >= 60 else f"{m} min"


def _screen_time_line(now):
    """'**Screen time today:** ...' from powertools' opt-in /activity tracker, or '' if there's no data.

    powertools writes data/activity.json as {"enabled": bool, "days": {"YYYY-MM-DD": {"fl64.exe": minutes}}}.
    Older builds wrote {"YYYY-MM-DD": {...}} at the top level; both are read.
    """
    try:
        from nova import powertools as pt  # friendly app names + the tracker's unsaved minutes
    except Exception:
        pt = None
    names = getattr(pt, "_APP_NAMES", {}) if pt else {}
    if pt and IS_WIN:
        try:
            pt._act_flush()  # include the last few minutes the tracker hasn't written yet
        except Exception:
            pass
    act = _jload("activity.json", {})
    if not isinstance(act, dict):
        return ""
    days = act.get("days") if isinstance(act.get("days"), dict) else act
    day = days.get(now.strftime("%Y-%m-%d"), {})
    if not isinstance(day, dict) or not day:
        return ""
    tot = {}
    for exe, mins in day.items():
        if not isinstance(mins, (int, float)) or mins <= 0:
            continue
        name = names.get(str(exe).lower()) or os.path.splitext(str(exe))[0]
        if str(exe).lower() in ("fl64.exe", "fl.exe") or name.lower().startswith("fl studio"):
            name = "FL Studio"
        tot[name] = tot.get(name, 0) + mins
    if not tot:
        return ""
    top = sorted(tot.items(), key=lambda x: -x[1])[:3]
    fl = tot.get("FL Studio", 0)
    return ("**Screen time today:** " + ", ".join(f"{k} {_fmt_min(v)}" for k, v in top) +
            f" (total {_fmt_min(sum(tot.values()))})" +
            (f"  ·  **FL Studio {_fmt_min(fl)}**" if fl and "FL Studio" not in dict(top) else "") + "  ·  `/activity` for details")


def today():
    now = datetime.now()
    lines = [f"## {now.strftime('%A, %B %d')}"]
    todos = _todos()
    lines.append("**Todos:** " + ("\n" + "\n".join(f"- [ ] {t}" for t in todos) if todos else "none open"))
    rs = [r for r in _jload("reminders.json", []) if not r.get("done") and r["due"] < (now + timedelta(days=1)).timestamp()]
    if rs:
        lines.append("**Coming up:** " + "; ".join(f"{datetime.fromtimestamp(r['due']).strftime('%I:%M %p')} {r['text']}" for r in rs))
    prices = _jload("prices.json", {})
    items = prices.get("items", prices if isinstance(prices, list) else [])
    drops = []
    for it in items if isinstance(items, list) else []:
        hist = [h.get("price") for h in it.get("history", []) if isinstance(h, dict) and h.get("price")]
        if len(hist) >= 2 and hist[-1] < hist[0]:
            drops.append(f"{it.get('name') or it.get('title') or it.get('url', '')[:40]}: {hist[0]} -> {hist[-1]}")
    if drops:
        lines.append("**Price drops:** " + "; ".join(drops[:5]))
    st = _screen_time_line(now)
    if st:
        lines.append(st)
    try:
        from nova import journal
        recent = [e for e in journal.listing() if e["time"] > time.time() - 86400 * 2]
        if recent:
            lines.append("**Recent PC changes by KaiYou:** " + "; ".join(f"#{e['id']} {e['desc']}" for e in recent[-4:]) +
                         " (`/revert` to undo)")
    except Exception:
        pass
    lines.append("\nQuick: `/doctor` health · `/optimize` speed · `/beat` make music · `/go studio` open the studio")
    return _r("\n".join(lines), llm_followup="Add one short, practical encouragement or focus suggestion for today "
                                             "based only on this brief. One sentence.")


def on_idle(ctx=None):
    hits = due_reminders()
    if hits:
        return "**Reminder:** " + " · ".join(r["text"] for r in hits)
    return None


def run(name, args=""):
    try:
        if name == "today":
            return today()
        if name == "go":
            return go(args or "")
        if name == "remind":
            return remind(args or "")
    except Exception as e:
        return _r(f"Error: {e}")
    return _r(f"Unknown command /{name}")
