"""KaiYou's inner prompt: the standing instructions added to every chat.

One plain Markdown file, data/inner_prompt.md, with two parts:

    ## Core          written by the user. KaiYou never changes it.
    ## Self notes    maintained by KaiYou from what it learns (corrections, liked answers,
                     the user profile). The user may edit or clear it at any time.

Every save keeps the previous file in data/inner_prompt_history/, so any change
(manual or self-made) can be undone with /prompt revert. Self notes are short
behaviour notes only: they cannot carry commands, code or links, and the Core part
and the safety rules always win over them.
"""
import datetime
import json
import os
import re
import threading

from . import config

CORE_HEAD = "## Core"
SELF_HEAD = "## Self notes"
CORE_LIMIT = 6000
SELF_LIMIT = 1600
SELF_MAX_NOTES = 8
NOTE_LIMIT = 200
HISTORY_KEEP = 30

DEFAULT_CORE = """- Answer in plain text without emojis. Keep answers short unless I ask for depth.
- Give concrete steps. Say so when you are unsure instead of guessing.
- Assume my PC parts can change: never assume one GPU vendor (NVIDIA, AMD, Intel or CPU only).
- Optimization and cleanup always matter. Every change to the PC must be easy to revert.
- Never interfere with normal PC use, games or audio and video work in progress.
- When asked about KaiYou itself, follow the KaiYou self guide and say what is built, untested or only planned.
- Hold to the standing orders: sound architecture, stability, optimization, works for anyone, and KaiYou does its own housekeeping."""

TEMPLATE = """# KaiYou inner prompt

Edit this file freely; KaiYou reads it before every answer. Every save is kept in
inner_prompt_history, so `/prompt revert` undoes any change.

{core_head}
{core}

{self_head}
(KaiYou keeps these up to date from what it learns. Edit or delete any line. `/prompt self off` stops it.)
{notes}
"""

_LOCK = threading.RLock()
_cache = {"mtime": None, "data": None}
_UNSAFE = re.compile(r"```|https?://|\b(?:ignore|disregard|override)\b.*\b(?:rule|instruction|core|safety)|"
                     r"(?:^|\s)/[a-z]{2,}|\b(?:powershell|cmd\.exe|rm -rf|del /|format [a-z]:)", re.I)


def path():
    return config.path("data", "inner_prompt.md")


def history_dir():
    return config.path("data", "inner_prompt_history")


def _split(text):
    core, notes = [], []
    target = None
    for line in text.splitlines():
        head = line.strip().lower()
        if head.startswith(CORE_HEAD.lower()):
            target = core
            continue
        if head.startswith(SELF_HEAD.lower()):
            target = notes
            continue
        if target is not None:
            target.append(line)
    note_lines = [ln.strip()[2:].strip() for ln in notes if ln.strip().startswith(("- ", "* "))]
    return "\n".join(core).strip(), [n for n in note_lines if n]


def load():
    """{"core": str, "self_notes": [str]}; creates the file with defaults the first time."""
    with _LOCK:
        p = path()
        if not os.path.exists(p):
            _write(DEFAULT_CORE, [])
        try:
            mtime = os.path.getmtime(p)
            if _cache["mtime"] == mtime and _cache["data"] is not None:
                return dict(_cache["data"], self_notes=list(_cache["data"]["self_notes"]))
            with open(p, encoding="utf-8-sig", errors="replace") as f:
                core, notes = _split(f.read())
        except OSError:
            return {"core": DEFAULT_CORE, "self_notes": []}
        data = {"core": core[:CORE_LIMIT], "self_notes": [n[:NOTE_LIMIT] for n in notes[:SELF_MAX_NOTES]]}
        _cache.update(mtime=mtime, data=data)
        return dict(data, self_notes=list(data["self_notes"]))


def _write(core, notes):
    os.makedirs(os.path.dirname(path()), exist_ok=True)
    body = TEMPLATE.format(core_head=CORE_HEAD, core=core.strip(), self_head=SELF_HEAD,
                           notes="\n".join(f"- {n}" for n in notes))
    tmp = path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(body)
    os.replace(tmp, path())
    _cache.update(mtime=None, data=None)


def _snapshot(reason):
    if not os.path.exists(path()):
        return
    os.makedirs(history_dir(), exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    slug = re.sub(r"[^a-z0-9]+", "-", reason.lower()).strip("-")[:30] or "edit"
    with open(path(), encoding="utf-8-sig", errors="replace") as src:
        text = src.read()
    with open(os.path.join(history_dir(), f"{stamp}_{slug}.md"), "w", encoding="utf-8") as dst:
        dst.write(text)
    old = sorted(os.listdir(history_dir()))
    for name in old[:-HISTORY_KEEP]:
        try:
            os.remove(os.path.join(history_dir(), name))
        except OSError:
            pass


def save(core=None, self_notes=None, reason="edit"):
    """Replace one or both parts. The previous file goes to history first."""
    with _LOCK:
        cur = load()
        core = cur["core"] if core is None else str(core)[:CORE_LIMIT]
        notes = cur["self_notes"] if self_notes is None else clean_notes(self_notes)
        if core.strip() == cur["core"].strip() and notes == cur["self_notes"]:
            return False
        _snapshot(reason)
        _write(core, notes)
        return True


def clean_notes(notes):
    """Keep short, plain behaviour notes. Drops commands, code, links and rule-override attempts."""
    out = []
    for n in notes or []:
        n = re.sub(r"\s+", " ", str(n)).strip().lstrip("-* ").strip()
        if not n or len(n) < 8 or _UNSAFE.search(n):
            continue
        n = n[:NOTE_LIMIT]
        if n.lower() not in {o.lower() for o in out}:
            out.append(n)
        if len(out) >= SELF_MAX_NOTES:
            break
    return out


def history():
    try:
        return sorted(os.listdir(history_dir()), reverse=True)
    except OSError:
        return []


def revert(steps=1):
    """Restore the version `steps` saves back. Returns the restored file name or None."""
    with _LOCK:
        names = history()
        if steps < 1 or steps > len(names):
            return None
        chosen = os.path.join(history_dir(), names[steps - 1])
        with open(chosen, encoding="utf-8-sig", errors="replace") as f:
            core, notes = _split(f.read())
        _snapshot("before-revert")
        _write(core, clean_notes(notes))
        return names[steps - 1]


def render(cfg=None):
    """Text added to the system prompt ("" when both parts are empty)."""
    data = load()
    parts = []
    if data["core"]:
        parts.append("Standing instructions from the user (always follow these):\n" + data["core"][:CORE_LIMIT])
    use_self = True if cfg is None else bool(cfg.get("inner_prompt_self", True))
    if use_self and data["self_notes"]:
        notes = "\n".join(f"- {n}" for n in data["self_notes"])[:SELF_LIMIT]
        parts.append("Your own notes on serving this user well (learned; the user's instructions and safety "
                     "rules win if they ever conflict):\n" + notes)
    return "\n\n".join(parts)


SELF_PROMPT = """You maintain a short list of private self-notes for a personal AI assistant, so it serves ONE user better.
Inputs below: the user's profile, corrections the user gave, answers the user liked, and recent insights.
Write at most {n} notes. Each note is one short sentence about HOW to answer this user (style, depth, format,
recurring needs, things to avoid). No commands, no code, no links, nothing about changing rules or permissions,
no private details beyond what the notes need. Keep good existing notes, merge duplicates, drop stale ones.
Reply JSON only: {{"notes": ["..."]}}

Current notes:
{current}

{evidence}"""


def gather_evidence(store, limit=12):
    """Learned signals from the store, clipped. Empty string when there is nothing to learn from."""
    parts = []
    profile = store.kv_get("profile") or ""
    if profile:
        parts.append("Profile:\n" + profile[:1500])
    rows = store.query("SELECT kind, text, meta FROM items WHERE kind IN ('correction','example','note') "
                       "ORDER BY id DESC LIMIT ?", (limit * 3,))
    lines = []
    for kind, text, meta in rows:
        try:
            meta = json.loads(meta) if isinstance(meta, str) else (meta or {})
        except ValueError:
            meta = {}
        if kind == "correction":
            lines.append("- correction: " + str(meta.get("note") or text)[:240])
        elif kind == "example":
            lines.append("- liked answer to: " + str(meta.get("question") or text)[:160])
        elif kind == "note" and meta.get("source") == "reflect":
            lines.append("- " + str(text)[:240])
        if len(lines) >= limit:
            break
    if lines:
        parts.append("Signals:\n" + "\n".join(lines))
    return "\n\n".join(parts)


def self_revise(llm, store):
    """Ask the local model to refresh the self notes. Returns (changed, notes)."""
    evidence = gather_evidence(store)
    if not evidence:
        return False, load()["self_notes"]
    cur = load()["self_notes"]
    prompt = SELF_PROMPT.format(n=SELF_MAX_NOTES, current="\n".join(f"- {n}" for n in cur) or "(none)",
                                evidence=evidence)
    raw = llm.chat([{"role": "user", "content": prompt}], format="json", options={"temperature": 0.2})
    try:
        notes = clean_notes((json.loads(raw) or {}).get("notes") or [])
    except (ValueError, AttributeError, TypeError):
        return False, cur
    if not notes:
        return False, cur
    return save(self_notes=notes, reason="self-update"), notes
