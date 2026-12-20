"""The neural system's one shared memory: the agent runtime reads and writes the HexStore.

The runtime already has a durable task store (`agent_tasks.json`) and a read-only gateway. What it did not have is
the *shared* memory every other part of KaiYou writes to: the HexStore where the studio stack records what it
leased, what it learned, what it made and what it refused.

This module is that bridge, and it is deliberately small:

  remember_task(task, status, summary, usage)   one record per finished task, keyed by task id
  recall_task(task_id)                          the record of one task, or None
  recall_recent(limit)                          the newest task records
  context_refs(task, limit)                     ContextReferences to what the store already knows about a task's
                                                objective (a recipe, a remembered answer, a reference)
  shared_memory()                               the one HexStore the runtime uses

Rules:
  * a record is a *reading* of what happened, never a second source of truth: the task store stays the truth for
    status, the HexStore is where the rest of KaiYou can see it.
  * every write is one revision with an author, so `hexstore.log()` says which agent learned what.
  * a store that cannot be written never breaks a task: the write is best-effort and returns False.
"""
from __future__ import annotations

import json
import time

TASK_KEY = "agent:task:"
TASK_LOG = "agent:log:"

_STORE = {"store": None}


def shared_memory(store=None):
    """The HexStore the runtime shares with the rest of KaiYou. Never raises; a missing one is created."""
    if store is not None:
        return store
    if _STORE["store"] is None:
        from kaiyou import hexstore
        _STORE["store"] = hexstore.shared_store()
    return _STORE["store"]


def remember_task(task, status, summary="", usage=None, store=None, author="agent"):
    """Record what one task did in the shared memory. Returns True when it was written."""
    try:
        store = shared_memory(store)
        payload = {"task_id": getattr(task, "task_id", ""), "objective": getattr(task, "objective", "")[:400],
                   "role": str(getattr(getattr(task, "role", ""), "value", getattr(task, "role", ""))),
                   "status": str(getattr(status, "value", status)), "summary": str(summary or "")[:2000],
                   "usage": dict(usage or {}), "at": time.time()}
        store.put(f"{TASK_KEY}{payload['task_id']}", json.dumps(payload), tags=("agent", "task"), author=author)
        store.put(f"{TASK_LOG}{int(payload['at'] * 1000)}:{payload['task_id']}", json.dumps(payload),
                  tags=("agent", "log"), author=author)
        return True
    except Exception:
        return False


def recall_task(task_id, store=None):
    """The shared-memory record of one task, or None."""
    try:
        store = shared_memory(store)
        raw = store.get(f"{TASK_KEY}{task_id}")
        if not raw:
            return None
        return json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
    except Exception:
        return None


def recall_recent(limit=10, store=None):
    """The newest task records, newest first. Never raises."""
    out = []
    try:
        store = shared_memory(store)
        for key, value, _info in store.records_with_meta():
            if str(key).startswith(TASK_KEY):
                try:
                    out.append(json.loads(value.decode("utf-8") if isinstance(value, (bytes, bytearray)) else value))
                except Exception:
                    continue
    except Exception:
        return []
    out.sort(key=lambda r: r.get("at", 0.0), reverse=True)
    return out[:limit]


def context_refs(objective, limit=3, store=None):
    """ContextReferences to what the shared store already knows about an objective.

    A recipe that matches, a remembered answer, or a research reference: the task gets pointers, not copies.
    """
    try:
        from .contracts import ContextKind, ContextReference
    except Exception:
        return ()
    refs = []
    text = str(objective or "").strip().lower()
    if not text:
        return ()
    words = [w for w in text.replace("_", " ").replace("-", " ").split() if len(w) > 2]
    try:
        store = shared_memory(store)
        for key, _value, _info in store.records_with_meta():
            k = str(key)
            tail = k.split(":", 1)[-1].replace("_", " ").replace("-", " ").lower()
            if not any(w in tail for w in words):
                continue
            if k.startswith("recipe:"):
                refs.append(ContextReference(ContextKind.PROJECT, k, provenance="hexstore", digest=None))
            elif k.startswith("ref:"):
                refs.append(ContextReference(ContextKind.KNOWLEDGE, k, provenance="hexstore", digest=None))
            if len(refs) >= limit:
                break
    except Exception:
        return ()
    return tuple(refs)
