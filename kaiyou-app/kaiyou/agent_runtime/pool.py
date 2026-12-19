"""Shared model pool: roles lease the one already configured model. The foreground chat always goes first.

The pool does not load or choose a model; it hands out the object it was given (the app's LLM client). A lease is
held only for one model call, so the foreground chat can step in between a background task's calls. A call already
running cannot be interrupted; the chat waits for it to finish.
"""

import contextlib
import threading


class LocalModelPool:
    def __init__(self, model, slots=1):
        if slots < 1:
            raise ValueError("slots must be at least 1")
        self.model = model
        self.slots = slots
        self._cv = threading.Condition()
        self._held = 0
        self._fg_waiting = 0
        self.leases_granted = 0
        self.foreground_granted = 0

    @contextlib.contextmanager
    def foreground(self):
        """Lease for the foreground chat. Waits only for a running call, never for queued background work."""
        with self._cv:
            self._fg_waiting += 1
            try:
                while self._held >= self.slots:
                    self._cv.wait(0.05)
            finally:
                self._fg_waiting -= 1
            self._held += 1
            self.foreground_granted += 1
        try:
            yield self.model
        finally:
            self._release()

    @contextlib.contextmanager
    def acquire(self, task_id, role, should_stop=None):
        """Background lease. `should_stop` is called while waiting and may raise to abandon the wait."""
        with self._cv:
            while self._held >= self.slots or self._fg_waiting:
                if should_stop is not None:
                    should_stop()
                self._cv.wait(0.05)
            self._held += 1
            self.leases_granted += 1
        try:
            yield self.model
        finally:
            self._release()

    def _release(self):
        with self._cv:
            self._held -= 1
            self._cv.notify_all()

    @property
    def in_use(self):
        with self._cv:
            return self._held
