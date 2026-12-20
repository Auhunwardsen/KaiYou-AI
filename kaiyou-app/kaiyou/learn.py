"""KaiYou's app-wide learning layer: every part of the app reports what happened, KaiYou learns from it.

    learn.note("export", "encode", ok=True, seconds=14.2, preset="YouTube 1080p", encoder="h264_nvenc")
    learn.preferred("export", "preset", default="YouTube 1080p")   # what you actually use most
    learn.avoided("encoder", "h264_amf")                          # True after repeated real failures
    learn.insights()                                              # plain-language list of what it has learned

Design rules (the user's):
- Local only. Stores names, settings and timings - never file paths, prompts, or file contents.
- Local SQLite transactions keep up to 2000 events and support writes from multiple processes.
- Learning changes defaults and avoids repeat failures; it never changes anything destructive. Everything it does is
  listed by /learned and can be wiped with /learned reset.
"""
from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import threading
import time
from collections import Counter, defaultdict, deque
from contextlib import suppress
from pathlib import Path

from kaiyou import config

MAX_EVENTS = 2000
SCHEMA_VERSION = 1   # PRAGMA user_version; later layouts are added to _MIGRATIONS (never edit version 1)
RECENT_HALF_LIFE_DAYS = 21.0   # a use this old counts half as much as one today when picking a favourite
log = logging.getLogger("kaiyou")
_failures = {"count": 0, "last": ""}
RECENT_DAYS = 60
FAIL_LIMIT = 3  # an option that failed this many times in a row (with no success since) is avoided
_LOCK = threading.RLock()
_CONNECTION: sqlite3.Connection | None = None
_CONNECTION_PATH: Path | None = None
COMMANDS = {"learned": {"usage": "/learned [reset]", "group": "Self",
                        "desc": "What KaiYou has learned from using the app (defaults, failures it avoids, slow spots)"}}
_SAFE_KEYS = ("preset", "encoder", "vendor", "codec", "res", "fps", "size", "quality", "profile", "model", "engine",
              "style", "tool", "reason", "kind", "scale", "accent", "backend", "mode", "steps", "name")


_INSERT = """
    INSERT INTO learning_events (recorded_at, area, event, ok, seconds, details)
    VALUES (?, ?, ?, ?, ?, ?)
"""


def _label(value: object) -> str:
    if not isinstance(value, str) or any(c in value for c in ("/", "\\", "\n", "\r", "\x00")):
        return ""
    # JSONL could contain escaped surrogates SQLite's UTF-8 text columns cannot store.
    return value[:60].encode("utf-8", errors="ignore").decode("utf-8")


def _clean(detail: dict) -> dict:
    out = {}
    for key in _SAFE_KEYS:
        if key not in detail:
            continue
        value = detail[key]
        if isinstance(value, (bool, int)) or value is None:
            out[key] = value
        elif isinstance(value, float) and math.isfinite(value):
            out[key] = value
        elif label := _label(value):
            out[key] = label
    return out


def _legacy_rows(path: Path) -> deque:
    rows = deque(maxlen=MAX_EVENTS)
    try:
        source = path.open("rb")
    except FileNotFoundError:
        return rows
    with source:
        for line in source:
            try:
                record = json.loads(line)
                if not isinstance(record, dict):
                    continue
                area, event = _label(record.get("a")), _label(record.get("e"))
                recorded_at = float(record["t"])
                if not area or not event or not math.isfinite(recorded_at):
                    continue
                seconds = record.get("s")
                if isinstance(seconds, (int, float)) and math.isfinite(seconds):
                    seconds = float(seconds)
                else:
                    seconds = None
                details = json.dumps(_clean(record), separators=(",", ":"))
                rows.append((recorded_at, area, event, bool(record.get("ok")), seconds, details))
            except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
                continue
    return rows


_MIGRATIONS: dict = {}   # {target_version: callable(db)}; each runs in its own transaction


def _migrate(db: sqlite3.Connection) -> None:
    current = db.execute("PRAGMA user_version").fetchone()[0]
    for version in range(current + 1, SCHEMA_VERSION + 1):
        with db:
            db.execute("BEGIN IMMEDIATE")
            _MIGRATIONS[version](db)
            db.execute(f"PRAGMA user_version = {version}")


def _backup_before_migration(db: sqlite3.Connection, path: Path, version: int) -> None:
    """Copy the learning database before a migration changes its layout (kept: the newest one)."""
    if not path.exists() or path.stat().st_size == 0:
        return  # nothing to lose on a brand-new file
    target = path.with_name(f"{path.name}.pre-migration-v{version}.bak")
    try:
        dest = sqlite3.connect(target)
        try:
            db.backup(dest)
        finally:
            dest.close()
    except (sqlite3.Error, OSError) as exc:
        log.warning("could not back up the learning database before migration: %s", exc)


def _open_checked(path: Path) -> sqlite3.Connection:
    """Open the database; if it is damaged keep the bad file next to it and start a fresh one.
    These are only usage counts, so a fresh start costs little - but it must never crash the app."""
    db = sqlite3.connect(path, timeout=2, check_same_thread=False)
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0] == "ok":
            return db
    except sqlite3.DatabaseError:
        pass
    db.close()  # always: Windows cannot rename a file that is still open
    bad = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
    for suffix in ("-wal", "-shm"):
        with suppress(OSError):
            os.replace(str(path) + suffix, str(bad) + suffix)
    os.replace(path, bad)
    log.warning("learning database was damaged; kept %s and started a new one", bad)
    return sqlite3.connect(path, timeout=2, check_same_thread=False)


def close() -> None:
    """Release this process's learning database handle."""
    global _CONNECTION, _CONNECTION_PATH
    with _LOCK:
        if _CONNECTION is not None:
            _CONNECTION.close()
        _CONNECTION = _CONNECTION_PATH = None


def _db() -> sqlite3.Connection:
    """Reuse one connection for this profile. Call only with _LOCK held."""
    global _CONNECTION, _CONNECTION_PATH
    path = Path(config.home()).absolute() / "data" / "learn.sqlite"
    if _CONNECTION is not None:
        if path == _CONNECTION_PATH:
            return _CONNECTION
        close()

    path.parent.mkdir(parents=True, exist_ok=True)
    db = _open_checked(path)
    try:
        db.execute("PRAGMA busy_timeout=10000")
        db.execute("PRAGMA foreign_keys=ON")
        if db.execute("PRAGMA user_version").fetchone()[0] == 0:
            _backup_before_migration(db, path, 1)
            with db:
                db.execute("BEGIN IMMEDIATE")
                if db.execute("PRAGMA user_version").fetchone()[0] == 0:
                    db.execute("""CREATE TABLE learning_events (
                        id INTEGER PRIMARY KEY,
                        recorded_at REAL NOT NULL,
                        area TEXT NOT NULL,
                        event TEXT NOT NULL,
                        ok INTEGER NOT NULL,
                        seconds REAL,
                        details TEXT NOT NULL
                    )""")
                    db.execute("CREATE INDEX learning_time ON learning_events (recorded_at)")
                    db.execute("CREATE INDEX learning_kind ON learning_events (area, event, recorded_at)")
                    db.executemany(_INSERT, _legacy_rows(path.with_name("learn.jsonl")))
                    db.execute("PRAGMA user_version = 1")
        _migrate(db)
        # Simultaneous initial connections can temporarily leave the database in its default journal mode.
        try:
            mode = db.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        except sqlite3.OperationalError:
            mode = db.execute("PRAGMA journal_mode").fetchone()[0]
        if mode == "wal":
            db.execute("PRAGMA synchronous = NORMAL")
    except Exception:
        db.close()
        raise

    _CONNECTION, _CONNECTION_PATH = db, path
    return db


def note(area: str, event: str, ok: bool = True, seconds: float | None = None, **detail) -> None:
    """Record one thing that happened. Safe to call from any thread, any module."""
    try:
        area, event = _label(area), _label(event)
        if not area or not event:
            return
        if seconds is not None:
            seconds = round(float(seconds), 2)
            if not math.isfinite(seconds):
                seconds = None
        details = json.dumps(_clean(detail), separators=(",", ":"))
        with _LOCK:
            db = _db()
            with db:
                last = db.execute(_INSERT, (round(time.time(), 1), area, event, bool(ok), seconds, details)).lastrowid
                # SQLite generates consecutive row IDs here. Retention removes only the oldest prefix.
                if last > MAX_EVENTS:
                    db.execute("DELETE FROM learning_events WHERE id <= ?", (last - MAX_EVENTS,))
    except Exception as exc:  # learning must never break the feature that reported to it
        _failures["count"] += 1
        _failures["last"] = f"{type(exc).__name__}: {exc}"
        log.debug("learn.note failed: %s", _failures["last"])


def health() -> dict:
    """How many reports could not be saved this session (shown by /learned when not zero)."""
    return dict(_failures)


def events(area: str | None = None, event: str | None = None, days: float = RECENT_DAYS) -> list[dict]:
    """Recent events, oldest first, optionally filtered."""
    conditions = ["recorded_at >= ?"]
    parameters = [time.time() - days * 86400]
    if area is not None:
        conditions.append("area = ?")
        parameters.append(area)
    if event is not None:
        conditions.append("event = ?")
        parameters.append(event)
    sql = """SELECT recorded_at, area, event, ok, seconds, details FROM learning_events WHERE """
    with _LOCK:
        try:
            rows = _db().execute(sql + " AND ".join(conditions) + " ORDER BY id", parameters).fetchall()
        except (OSError, sqlite3.Error):
            return []
    out = []
    for recorded_at, area, event, ok, seconds, details in rows:
        record = {"t": recorded_at, "a": area, "e": event, "ok": bool(ok)}
        if seconds is not None:
            record["s"] = seconds
        record.update(json.loads(details))
        out.append(record)
    return out


def preferred(area: str, key: str, default=None, event: str | None = None, min_uses: int = 3):
    """The value of `key` you chose most often in this area (needs min_uses successful uses), else default."""
    return _preferred(events(area, event), key, default, min_uses)


def _preferred(rows, key: str, default=None, min_uses: int = 3):
    """Most-used value, recent uses weighing more, so a changed habit takes over within a few uses."""
    used = [r for r in rows if r.get("ok") and r.get(key) not in (None, "")]
    if len(used) < min_uses:
        return default
    newest = max(r["t"] for r in used)
    weight = Counter()
    for r in used:
        weight[r[key]] += 0.5 ** ((newest - r["t"]) / 86400 / RECENT_HALF_LIFE_DAYS)
    best = max(weight.values())
    # ties go to the value used most recently
    return next(r[key] for r in reversed(used) if weight[r[key]] >= best - 1e-9)


def preferred_choice(area: str, key: str, choices, default, event: str | None = None, min_uses: int = 3):
    """Like preferred(), but only ever returns something that is still a valid choice (else `default`).
    Use it to pre-select a default in a menu: the user's habit wins once it is clear, nothing else changes."""
    value = preferred(area, key, None, event=event, min_uses=min_uses)
    return value if value in choices else default


def avoided(key: str, value: str, area: str | None = None) -> bool:
    """True when `value` of `key` failed FAIL_LIMIT times in a row and has not worked since (self-fixing)."""
    rows = [r for r in events(area) if r.get(key) == value]
    tail = rows[-FAIL_LIMIT:]
    return len(tail) >= FAIL_LIMIT and not any(r.get("ok") for r in tail)


def avg_seconds(area: str, event: str, **match) -> float | None:
    return _average(r for r in events(area, event) if all(r.get(k) == v for k, v in match.items()))


def _average(rows) -> float | None:
    xs = [r["s"] for r in rows if r.get("ok") and "s" in r]
    return round(sum(xs) / len(xs), 1) if len(xs) >= 2 else None


def insights() -> list[str]:
    """Plain-language things KaiYou has learned. Each one says what it will do or already does."""
    return _insights(events())


def _insights(ev: list[dict]) -> list[str]:
    out = []
    if not ev:
        return out
    by_area = defaultdict(list)
    by_kind = defaultdict(list)
    failures = {}
    for r in ev:
        by_area[r["a"]].append(r)
        by_kind[r["a"], r["e"]].append(r)
        for key in ("encoder", "engine", "model", "backend"):
            if value := r.get(key):
                pair = key, value
                failures[pair] = 0 if r["ok"] else failures.get(pair, 0) + 1

    for area, label in (("export", "export preset"), ("ui", "app section"), ("create", "generation profile")):
        for key in ("preset", "tool", "profile"):
            p = _preferred(by_area[area], key)
            if p:
                out.append(f"Your most-used {label} is **{p}**.")
                break
    for area, key, label in (("skin", "style", "skin style"), ("fl", "kind", "MIDI part")):
        value = _preferred(by_kind[area, "export"], key)
        if value is not None:
            out.append(f"Most exported {label} is **{value}**.")
    for (key, value), count in failures.items():
        if count >= FAIL_LIMIT:
            out.append(f"{key.capitalize()} **{value}** failed {FAIL_LIMIT} times in a row, so KaiYou now skips it "
                       f"until it works again (CPU or another option is used).")
    for area, event, label in (("export", "encode", "video exports"), ("create", "image", "image generation"),
                               ("create", "video", "video generation"), ("model3d", "generate", "3D models")):
        s = _average(by_kind[area, event])
        if s and s > 20:
            out.append(f"{label.capitalize()} take about {s:.0f} s on this PC.")
    fails = Counter((r["a"], r["e"]) for r in ev if not r.get("ok"))
    for (a, e), n in fails.most_common(3):
        if n >= 3:
            out.append(f"{a}/{e} failed {n} times recently; check `/selfcheck`.")
    return out


def reset() -> int:
    with _LOCK:
        db = _db()
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("PRAGMA secure_delete = ON")
            count = db.execute("DELETE FROM learning_events").rowcount
            # Keep the migration marker after clearing the rollback source.
            (Path(config.home()).absolute() / "data" / "learn.jsonl").unlink(missing_ok=True)
        with suppress(sqlite3.Error):
            db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    return count


def run(name, args=""):
    a = (args or "").strip().lower()
    if a == "reset":
        try:
            n = reset()
        except (OSError, sqlite3.Error):
            return {"text": "Could not clear learned events. Check that KaiYou can write to its data folder.",
                    "needs_confirm": False, "confirm_cmd": None}
        return {"text": f"Cleared {n} learned events. KaiYou starts learning again from now.", "needs_confirm": False,
                "confirm_cmd": None}
    ev = events()
    ins = _insights(ev)
    areas = Counter(r["a"] for r in ev)
    lines = ["## What KaiYou has learned", ""]
    lines += [f"- {i}" for i in ins] or ["- Not enough yet. It learns from how you use exports, the Editor, generation and commands."]
    lines += ["", f"{len(ev)} events from the last {RECENT_DAYS} days ("
              + ", ".join(f"{a} {n}" for a, n in areas.most_common(6)) + "). Stored only on this PC; no file names or prompts.",
              "`/learned reset` clears it."]
    return {"text": "\n".join(lines), "needs_confirm": False, "confirm_cmd": None}
