"""/memory: look after what KaiYou remembers - status, JSON export and import, tidy, repair.

Export writes facts, ideas, notes, to-dos, liked answers, corrections, saved preferences and the profile text
as one plain JSON file you can read, edit, back up or move to another PC. Reference files you taught KaiYou
are not copied (re-teach them with /learn); vectors are not copied (they are rebuilt for the new PC).
"""
import json
import os
import sqlite3
import time

from . import config
from .store import KINDS, norm_text

FORMAT = "kaiyou-memory"
VERSION = 1
MAX_IMPORT_BYTES = 64 * 1024 * 1024
MAX_TEXT = 4000


def default_export_path():
    return os.path.join(config.home(), "exports", time.strftime("kaiyou-memory-%Y%m%d-%H%M%S.json"))


def export_data(store, chats=False):
    items = store.query("SELECT kind,text,meta,done,importance,hits,created,last_used,confidence FROM items "
                        "ORDER BY id")
    out = {
        "format": FORMAT, "version": VERSION, "exported": time.time(),
        "items": [{"kind": k, "text": t, "meta": _loads(m), "done": bool(d), "importance": imp, "hits": h,
                   "created": c, "last_used": lu, "confidence": cf if cf is not None else 1.0}
                  for k, t, m, d, imp, h, c, lu, cf in items],
        "preferences": [{"key": k, "label": lb, "value": v} for k, lb, v in store.preferences()],
        "profile": store.kv_get("profile") or "",
    }
    if chats:
        out["conversations"] = [
            {"title": c["title"], "created": c.get("created"), "summary": store.get_conv(c["id"])["summary"],
             "messages": [{"role": m["role"], "content": m["content"], "ts": m["ts"]}
                          for m in store.get_messages(c["id"])]}
            for c in store.list_convs(100000)]
    return out


def _loads(raw):
    try:
        value = json.loads(raw or "{}")
        return value if isinstance(value, dict) else {}
    except ValueError:
        return {}


def export_file(store, path=None, chats=False):
    path = os.path.abspath(os.path.expanduser(path or default_export_path()))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    data = export_data(store, chats)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return path, len(data["items"])


def import_data(store, data):
    """Merge an export into this profile. Existing facts are never overwritten or duplicated.
    Returns {"added","skipped","preferences","conversations"}."""
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ValueError("not a KaiYou memory export")
    try:
        version = int(data.get("version", 0))
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid memory export version") from exc
    if version > VERSION:
        raise ValueError("this export was made by a newer KaiYou; update first")
    for key in ("items", "preferences", "conversations"):
        if data.get(key) is not None and not isinstance(data[key], list):
            raise ValueError(f"expected a list of {key} in the memory export")
    with store.lock, store.db:
        store.db.execute("BEGIN IMMEDIATE")
        return _merge_data(store, data)


def _merge_data(store, data):
    added = skipped = 0
    now = time.time()
    for it in data.get("items") or []:
        if not isinstance(it, dict):
            continue
        kind, text = it.get("kind"), str(it.get("text") or "").strip()[:MAX_TEXT]
        if kind not in KINDS or not text:
            skipped += 1
            continue
        if store.query("SELECT 1 FROM items WHERE kind=? AND norm=? LIMIT 1", (kind, norm_text(text))):
            skipped += 1
            continue
        rid = store.add_item(kind, text, meta=it.get("meta") if isinstance(it.get("meta"), dict) else {},
                             importance=_int(it.get("importance"), 3, 1, 5))
        store.execute("UPDATE items SET done=?, hits=?, created=?, last_used=?, confidence=? WHERE id=?",
                      (1 if it.get("done") else 0, _int(it.get("hits"), 0, 0, 10 ** 9),
                       _num(it.get("created"), now), _num(it.get("last_used"), now),
                       max(0.0, min(1.0, _num(it.get("confidence"), 1.0))), rid))
        added += 1
    prefs = 0
    for p in data.get("preferences") or []:
        if isinstance(p, dict) and p.get("key") and p.get("value") is not None and not store.query(
                "SELECT 1 FROM preferences WHERE key=?", (str(p["key"]),)):
            store.save_preference(str(p["key"]), str(p.get("label") or p["key"]), str(p["value"]))
            prefs += 1
    if data.get("profile") and not store.kv_get("profile"):
        store.kv_set("profile", str(data["profile"])[:4000])
    convs = 0
    for c in data.get("conversations") or []:
        if not isinstance(c, dict) or not isinstance(c.get("messages"), list):
            continue
        cid = store.create_conv(str(c.get("title") or "Imported chat")[:200])
        if c.get("summary"):
            store.update_conv(cid, summary=str(c["summary"])[:4000])
        for m in c["messages"]:
            if isinstance(m, dict) and m.get("role") in ("user", "assistant", "system"):
                store.add_message(cid, m["role"], str(m.get("content") or "")[:20000])
        convs += 1
    return {"added": added, "skipped": skipped, "preferences": prefs, "conversations": convs}


def _int(v, default, lo, hi):
    try:
        return max(lo, min(hi, int(v)))
    except (TypeError, ValueError, OverflowError):
        return default


def _num(v, default):
    try:
        v = float(v)
        return v if v == v and abs(v) != float("inf") else default
    except (TypeError, ValueError, OverflowError):
        return default


def import_file(store, path):
    path = os.path.abspath(os.path.expanduser(path.strip().strip('"')))
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    if os.path.getsize(path) > MAX_IMPORT_BYTES:
        raise ValueError("file is larger than 64 MB")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except RecursionError as exc:
        raise ValueError("memory export has too many nested values") from exc
    return import_data(store, data)


def _size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB"


def run(args, ctx):
    """Text for /memory <status|export [path] [--chats]|import <path>|tidy|repair>."""
    store = ctx.store
    word, _, rest = (args or "status").strip().partition(" ")
    word, rest = word.lower(), rest.strip()
    if word in ("", "status"):
        st = store.status()
        c = st["counts"]
        lines = [f"**Memory** - {c['memory']} facts, {c['idea']} ideas, {c['note']} notes, {c['todo']} to-dos, "
                 f"{c['example']} liked answers, {c['correction']} corrections, {c['chunks']} reference passages.",
                 f"Database `{st['path']}` ({_size(st['size'])}, schema v{st['schema']}, "
                 f"keyword index {'FTS5' if st['fts'] else 'basic'})."]
        if st["recovered_from"]:
            lines.append(f"The database was damaged at the last start; the old file was kept as `{st['recovered_from']}`.")
        lines.append("`/memory export [file]`, `/memory import <file>`, `/memory tidy`, `/memory repair`.")
        return "\n\n".join(lines)
    if word == "export":
        chats = "--chats" in rest
        rest = rest.replace("--chats", "").strip()
        path, n = export_file(store, rest or None, chats=chats)
        return f"Exported {n} memory items to `{path}`" + (" (with chats)." if chats else ".")
    if word == "import":
        if not rest:
            return "Use `/memory import <file.json>`."
        try:
            r = import_file(store, rest)
        except (OSError, ValueError, sqlite3.Error) as exc:
            return f"Warning: could not import: {exc}"
        return (f"Imported {r['added']} items ({r['skipped']} already known or invalid), {r['preferences']} "
                f"preferences, {r['conversations']} chats.")
    if word == "tidy":
        r = store.maintain(ctx.cfg.get("memory_max_mb", 0))
        return (f"Tidied: {r['faded']} faded facts removed, {r['trimmed']} old liked answers/corrections trimmed, "
                f"{r['sources']} reference sources dropped" + (", file compacted." if r["vacuumed"] else "."))
    if word == "repair":
        store.rebuild_indexes()
        ok = store.db.execute("PRAGMA integrity_check").fetchone()[0]
        return f"Rebuilt the search indexes. Integrity check: {ok}."
    return "Use `/memory status`, `/memory export [file]`, `/memory import <file>`, `/memory tidy` or `/memory repair`."
