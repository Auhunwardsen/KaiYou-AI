"""One resource policy: one heavy job at a time, whoever asks (T-18).

Three parts of KaiYou rent slices from the same machine - the compute fabric (one slice per atom), the video
plan (one slice per frame) and the governed work plan (one slice per step). Left alone, each keeps its own
books and two of them can lease at the same moment, which is exactly the thing the layer promised would not
happen. This module is the single place that decides whether a slice may be held *right now*.

The rule is small and absolute:

    **One slice held at a time.** A second request waits, it is never granted and never refused for it.

It is the same rule `jobs.JobQueue` already applies to `/image`, `/makevideo` and `/model3d`; this module
makes that rule available to every other part of the stack, so a clip, a plan and an atom all stand in the
same queue instead of three private ones.

Public API:
  busy()                 -> the id of the slice being held, or None
  acquire(what, ...)     -> a Ticket (held) or None (somebody else holds one right now)
  release(ticket)        -> True when this ticket was the holder
  wait_for(what, ...)    -> acquire, waiting up to `timeout` seconds (for callers that may block)
  snapshot()             -> {"holder": ..., "waiting": n, "granted": n, "refused": n}
  reset()                -> forget everything (tests only)
"""
from __future__ import annotations

import threading
import time

_LOCK = threading.RLock()
_COND = threading.Condition(_LOCK)
_HOLDER = {"what": None, "at": 0.0, "token": None}
_STATS = {"granted": 0, "refused": 0, "waits": 0}


class Ticket:
    """The right to hold the one slice. Releasing it twice is harmless; releasing someone else's does nothing."""

    def __init__(self, what, token):
        self.what = str(what or "work")
        self.token = token
        self.held = True
        self.at = time.time()

    def __repr__(self):
        return f"Ticket({self.what!r}, held={self.held})"


def busy():
    """What is holding the slice right now, or None."""
    with _LOCK:
        return _HOLDER["what"]


def acquire(what="work", timeout=0.0):
    """Try to take the one slice. Returns a Ticket, or None when another job holds it.

    `timeout` > 0 waits that many seconds for the holder to finish before giving up. A caller that cannot wait
    (the fabric runs atoms synchronously) leaves it at 0 and treats None as "waiting", never as a failure.
    """
    deadline = time.time() + max(0.0, float(timeout or 0.0))
    with _COND:
        while _HOLDER["what"] is not None:
            left = deadline - time.time()
            if left <= 0:
                _STATS["refused"] += 1
                _STATS["waits"] += 1
                return None
            _COND.wait(min(0.1, left))
        _HOLDER["what"] = str(what or "work")
        _HOLDER["at"] = time.time()
        _STATS["granted"] += 1
        _HOLDER["token"] = token = object()
        return Ticket(what, token)


def release(ticket):
    """Give the slice back. True when this ticket really was the holder."""
    if ticket is None or not getattr(ticket, "held", False):
        return False
    with _COND:
        ticket.held = False
        if _HOLDER["token"] is not ticket.token:    # a ticket from before a reset never frees someone else's slice
            return False
        _HOLDER["what"] = _HOLDER["token"] = None
        _HOLDER["at"] = 0.0
        _COND.notify_all()
        return True


def wait_for(what="work", timeout=30.0):
    """Take the slice, waiting up to `timeout` seconds. None when it is still held by somebody else."""
    return acquire(what, timeout=timeout)


def snapshot():
    """What the policy has done: who holds the slice, and how many grants, waits and refusals."""
    with _LOCK:
        return {"holder": _HOLDER["what"], "held_at": _HOLDER["at"],
                "granted": _STATS["granted"], "waits": _STATS["waits"], "refused": _STATS["refused"]}


def describe():
    snap = snapshot()
    if snap["holder"]:
        return (f"**one slice held**: `{snap['holder']}` · {snap['granted']} granted, {snap['waits']} waited, "
                f"{snap['refused']} turned away")
    return f"**the slice is free** · {snap['granted']} granted, {snap['waits']} waited, {snap['refused']} turned away"


def reset():
    """Forget the holder and the counters. Tests only: a real caller releases its ticket."""
    with _COND:
        _HOLDER.update({"what": None, "at": 0.0, "token": None})
        _STATS.update({"granted": 0, "waits": 0, "refused": 0})
        _COND.notify_all()
