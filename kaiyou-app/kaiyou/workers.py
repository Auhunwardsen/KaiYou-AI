"""Sub-agents that do the reading and come back with notes: the supervisor behind `/workers`.

A worker is a bounded, read-only unit of work. It reads what the app already knows (the knowledge store, the
HexStore, the manifest, the to-do list) through the same read-only gateway the chat agents use, writes what it
found into the shared HexStore under `agent:<worker>:<topic>`, and reports one summary line. It never edits a
file, never runs a command and never calls a model: the reading is local, so it costs nothing and cannot be
blocked by an unavailable model.

Why a second layer beside `agent_runtime`: the runtime there runs plans through a model (LLMAgentExecutor) and
is the right thing for work that needs judgement. Most of the work that "more agents" is asked for is not
judgement, it is coverage - read every note, index it, summarise it, list the gaps. That is what this module
does, with the same rules: one shared resource gate (polite.busy_reason), a hard cap on workers, a per-worker
record budget, and results that are written down before they are reported.

Standing orders hold here too: nothing is changed outside the HexStore (a file KaiYou owns), a worker that
fails writes nothing, and every write is one revision with an author, so `hexstore.log()` says who learned
what and when.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from . import hexstore

MAX_WORKERS = 4            # workers running at the same time
MAX_TASKS = 32             # queued + running before new work is refused
MAX_ITEMS = 400            # records a single worker may read
MAX_NOTES = 40             # notes a single worker writes into the HexStore
MAX_SUMMARY = 600          # characters of summary kept in the report
MAX_QUERY = 200            # characters of a search query
WORKER_AUTHOR = "worker"

# The kinds of work a worker can be asked to do. Each is read-only and returns (summary, notes).
KINDS = ("index", "survey", "gaps", "search", "digest")


@dataclass
class WorkerTask:
    task_id: str
    kind: str
    topic: str = ""
    status: str = "queued"          # queued | running | done | failed | cancelled
    started: float = 0.0
    finished: float = 0.0
    notes: int = 0
    summary: str = ""
    error: str = ""

    def as_dict(self):
        return {"id": self.task_id, "kind": self.kind, "topic": self.topic, "status": self.status,
                "notes": self.notes, "summary": self.summary, "error": self.error,
                "seconds": round(max(0.0, (self.finished or time.time()) - self.started), 2) if self.started else 0.0}


def _store(store=None):
    return store if store is not None else hexstore.shared_store()


def _knowledge(brain):
    """The brain's knowledge records as (key, text) pairs, newest first, bounded by MAX_ITEMS."""
    out = []
    try:
        store = brain.store
        if hasattr(store, "list_items"):
            items = store.list_items(limit=MAX_ITEMS)
        elif hasattr(store, "all"):
            items = store.all()
        else:
            items = []
    except Exception:
        items = []
    for rec in list(items)[:MAX_ITEMS]:
        if isinstance(rec, dict):
            key = str(rec.get("id") or rec.get("key") or "")
            text = str(rec.get("text") or rec.get("value") or "")
        else:
            key, text = "", str(rec)
        if text.strip():
            out.append((key, text))
    return out


def _notes(brain):
    """Everything KaiYou already wrote down: ideas, notes, to-dos. Read-only."""
    out = []
    for name in ("ideas", "notes", "todos"):
        getter = getattr(brain, name, None)
        if callable(getter):
            try:
                for item in (getter() or [])[:MAX_ITEMS]:
                    out.append((name[:-1] if name.endswith("s") else name, str(item)))
            except Exception:
                continue
    return out


def _clip(text, limit=MAX_SUMMARY):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _key(worker, topic):
    return f"agent:{worker}:{topic or 'all'}"[: hexstore.MAX_KEY]


def _write(store, worker, topic, notes):
    """Put notes into the shared store, one revision, capped. Returns how many were written."""
    if not notes:
        return 0
    payload = "\n".join(f"- {_clip(n, 240)}" for n in notes[:MAX_NOTES])
    store.put(_key(worker, topic), payload, tags=("agent", worker, topic or "all"), author=WORKER_AUTHOR,
              note=f"{worker} worker: {len(notes)} note(s)")
    return min(len(notes), MAX_NOTES)


def _do_index(brain, store, topic):
    """Index what the knowledge store holds into the shared HexStore, one record per topic-sized chunk."""
    items = _knowledge(brain)
    notes = [f"{key or 'record'}: {text}" for key, text in items]
    return f"indexed {len(notes)} knowledge record(s)", notes


def _do_survey(brain, store, topic):
    """Count and describe what exists: knowledge, ideas, notes, to-dos, and the shared store's own records."""
    counts = {"knowledge": len(_knowledge(brain))}
    for name, _text in _notes(brain):
        counts[name] = counts.get(name, 0) + 1
    try:
        stats = store.stats()
        counts["hexstore_records"] = stats.get("records", 0)
    except Exception:
        counts["hexstore_records"] = 0
    summary = "survey: " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items()))
    return summary, [f"{k}: {v}" for k, v in sorted(counts.items())]


def _do_gaps(brain, store, topic):
    """List what is missing: knowledge records that are not in the shared store's index yet."""
    indexed = ""
    try:
        indexed = str(store.get(_key("index", "")) or "")
    except Exception:
        pass
    items = _knowledge(brain)
    missing = []
    for key, text in items:
        label = f"{key or 'record'}: {_clip(text, 120)}"
        if label not in indexed:
            missing.append(label)
    summary = f"{len(missing)} of {len(items)} knowledge record(s) not yet in the shared store"
    return summary, missing


def _do_search(brain, store, topic):
    """Search the shared store and the knowledge store for the topic, and report the best matches."""
    query = (topic or "").strip()[:MAX_QUERY]
    if not query:
        return "nothing to search for (give a topic)", []
    hits = []
    try:
        for rec in store.search(query, limit=10):
            hits.append(f"shared: {_clip(str(rec)[:200])}")
    except Exception:
        pass
    low = query.lower()
    for key, text in _knowledge(brain):
        if low in text.lower() or low in key.lower():
            hits.append(f"knowledge: {_clip(text, 200)}")
        if len(hits) >= MAX_NOTES:
            break
    return f"found {len(hits)} match(es) for {query!r}", hits


def _do_digest(brain, store, topic):
    """Summarise the shared store's agent records: who wrote what, how much, when."""
    rows = []
    try:
        for key, value, info in store.records_with_meta():
            if str(key).startswith("agent:"):
                rows.append(f"{key} · {len(str(value))} bytes · {info.get('time', '')}")
    except Exception:
        pass
    return f"{len(rows)} agent record(s) in the shared store", rows


RUNNERS = {"index": _do_index, "survey": _do_survey, "gaps": _do_gaps, "search": _do_search, "digest": _do_digest}


class WorkerSupervisor:
    """A small pool that runs read-only workers and keeps their reports.

    `brain` is the running service (used for reading); `store` is the shared HexStore; `busy` is the one
    resource gate (`polite.user_busy`), checked before each worker starts.
    """

    def __init__(self, brain, store=None, busy=None, max_workers=MAX_WORKERS):
        self.brain = brain
        self.store = store
        self.busy = busy
        self.max_workers = max(1, int(max_workers))
        self._lock = threading.RLock()
        self._tasks = {}
        self._order = []
        self._threads = []
        self._stop = False
        self._counter = 0

    # -- submission ------------------------------------------------------
    def submit(self, kind, topic=""):
        """Queue one worker. Returns its task id. Raises ValueError for an unknown kind or a full queue."""
        kind = str(kind or "").strip().lower()
        if kind not in RUNNERS:
            raise ValueError(f"unknown worker kind {kind!r}; use one of: {', '.join(KINDS)}")
        with self._lock:
            if self._stop:
                raise ValueError("the worker supervisor was shut down")
            live = [t for t in self._tasks.values() if t.status in ("queued", "running")]
            if len(live) >= MAX_TASKS:
                raise ValueError(f"too many workers queued ({MAX_TASKS}); wait for some to finish")
            self._counter += 1
            task = WorkerTask(task_id=f"w{self._counter}-{kind}", kind=kind, topic=str(topic or "")[:MAX_QUERY])
            self._tasks[task.task_id] = task
            self._order.append(task.task_id)
        self._ensure_threads()
        return task.task_id

    def _ensure_threads(self):
        with self._lock:
            self._threads = [t for t in self._threads if t.is_alive()]
            while len(self._threads) < self.max_workers:
                t = threading.Thread(target=self._loop, name="kaiyou-worker", daemon=True)
                self._threads.append(t)
                t.start()

    # -- running ---------------------------------------------------------
    def _next(self):
        with self._lock:
            for tid in self._order:
                task = self._tasks.get(tid)
                if task is not None and task.status == "queued":
                    return task
        return None

    def _loop(self):
        while not self._stop:
            task = self._next()
            if task is None:
                time.sleep(0.05)
                continue
            self._run(task)

    def _run(self, task):
        with self._lock:
            task.status = "running"
            task.started = time.time()
        try:
            if self.busy is not None and self.busy():
                raise RuntimeError("the owner is busy; this worker waits until they stop")
            store = _store(self.store)
            summary, notes = RUNNERS[task.kind](self.brain, store, task.topic)
            written = _write(store, task.kind, task.topic, notes)
            with self._lock:
                task.notes = written
                task.summary = _clip(summary)
                task.status = "done"
        except Exception as exc:            # a worker never takes the app down with it
            with self._lock:
                task.error = _clip(f"{type(exc).__name__}: {exc}", 300)
                task.status = "failed"
        finally:
            with self._lock:
                task.finished = time.time()

    # -- reporting -------------------------------------------------------
    def snapshot(self, task_id=None):
        """One worker's report, or every report (newest first) when no id is given."""
        with self._lock:
            if task_id is not None:
                task = self._tasks.get(task_id)
                return task.as_dict() if task else None
            return [self._tasks[tid].as_dict() for tid in reversed(self._order) if tid in self._tasks]

    def latest(self, n=5):
        return self.snapshot()[: max(0, int(n))]

    def wait(self, task_id, timeout=10.0):
        """Wait for one worker to finish; returns its report or None when the timeout ran out."""
        deadline = time.monotonic() + max(0.0, float(timeout))
        while time.monotonic() < deadline:
            row = self.snapshot(task_id)
            if row is None:
                return None
            if row["status"] in ("done", "failed", "cancelled"):
                return row
            time.sleep(0.02)
        return self.snapshot(task_id)

    def cancel(self, task_id):
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.status not in ("queued", "running"):
                return False
            task.status = "cancelled"
            task.finished = time.time()
            return True

    def clear(self):
        """Forget finished reports (the records they wrote stay in the shared store)."""
        with self._lock:
            self._order = [tid for tid in self._order
                           if self._tasks[tid].status in ("queued", "running")]
            self._tasks = {tid: self._tasks[tid] for tid in self._order}
        return len(self._order)

    def shutdown(self, timeout=2.0):
        self._stop = True
        for t in list(self._threads):
            t.join(timeout)
        self._threads = []

    # -- the sentence the chat shows -------------------------------------
    def describe(self):
        rows = self.snapshot()
        if not rows:
            return "No workers have run yet. Try /workers index, /workers survey or /workers gaps."
        lines = []
        for row in rows[:8]:
            note = row["summary"] or row["error"] or row["status"]
            lines.append(f"**{row['kind']}** · {row['status']} · {row['notes']} note(s)\n{_clip(note, 300)}")
        return "\n".join(lines)


_shared = {}
_shared_lock = threading.Lock()


def shared(brain, store=None, busy=None):
    """One supervisor per running app, so /workers run and /workers status see the same queue."""
    key = id(brain)
    with _shared_lock:
        sup = _shared.get(key)
        if sup is None or sup._stop:
            sup = WorkerSupervisor(brain, store=store, busy=busy)
            _shared[key] = sup
        return sup


def forget(brain):
    with _shared_lock:
        sup = _shared.pop(id(brain), None)
    if sup is not None:
        sup.shutdown()
