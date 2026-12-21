"""Drain worker events and schedule the next Tk poll."""

from queue import Empty
from time import monotonic

_MAX_EVENTS = 64
_DRAIN_SECONDS = 0.005
_BACKLOG_DELAY_MS = 1
_ACTIVE_DELAY_MS = 30
_IDLE_DELAY_MS = 250


def poll_window(window):
    if window._closed:
        return

    handled = 0
    budget_used = False
    deadline = monotonic() + _DRAIN_SECONDS
    try:
        while handled < _MAX_EVENTS and not window._closed and (not handled or monotonic() < deadline):
            try:
                item = window.q.get_nowait()
            except Empty:
                break
            handled += 1
            window._handle(item)
        else:
            budget_used = True

        if window._closed:
            return
        current = window.cur
        if current is not None and current.dirty and window.streaming:
            gap = 0.06 if len(current.raw) < 15000 else 0.25
            if monotonic() - window._last_render >= gap:
                window.tr.render_body(current, streaming=True)
                window._last_render = monotonic()
    finally:
        # Tk reports callback failures. Keep later worker completions flowing.
        if not window._closed:
            if budget_used and not window.q.empty():
                delay = _BACKLOG_DELAY_MS
            elif window.streaming or window._busy > 0 or handled:
                delay = _ACTIVE_DELAY_MS
            else:
                delay = _IDLE_DELAY_MS
            window._poll_id = window.root.after(delay, window._poll)
