"""What a running task may use. The runtime, not the worker, counts calls and enforces limits.

A worker reaches the model and capabilities only through its TaskServices (see `current_services()`), so model-call
and tool-call budgets, the timeout, cancellation, the owner-is-busy pause and repeat-call detection hold even when the
executor ignores them.
"""

import json
import threading
import time

from .contracts import TaskStatus
from .gateway import CapabilityBlocked

MAX_IDENTICAL_CALLS = 3      # the third identical tool call (same name and arguments) in one task is refused
MAX_BUSY_WAIT = 3600.0       # seconds a task waits for the owner to stop gaming before it is reported blocked

_tls = threading.local()


class RuntimeStop(Exception):
    """A task must stop. `status` is how it is reported."""
    status = TaskStatus.FAILED

    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


class TaskCancelled(RuntimeStop):
    status = TaskStatus.CANCELLED


class TaskTimeout(RuntimeStop):
    pass


class BudgetExceeded(RuntimeStop):
    pass


class LoopDetected(RuntimeStop):
    pass


class TaskBlocked(RuntimeStop):
    status = TaskStatus.BLOCKED


def current_services():
    """The TaskServices of the task running on this thread, or None outside a task."""
    return getattr(_tls, "services", None)


def _bind(services):
    _tls.services = services


def _unbind():
    _tls.services = None


def _estimate_tokens(messages):
    try:
        return len(json.dumps(messages, default=str)) // 4
    except (TypeError, ValueError):
        return len(str(messages)) // 4


class TaskServices:
    def __init__(self, supervisor, task, gateway, pool):
        self._sup = supervisor
        self.task = task
        self._gateway = gateway
        self._pool = pool
        self.cancel = threading.Event()
        self.stop_reason = ""
        self.paused = False
        self.deadline = time.monotonic() + float(task.budget.timeout_seconds)
        self.usage = {"model_calls": 0, "tool_calls": 0}
        self._calls = {}
        self._lock = threading.Lock()

    # -- limits ---------------------------------------------------------
    def check_cancel(self):
        if self.cancel.is_set():
            raise TaskCancelled(self.stop_reason or "cancelled")
        if not self.paused and time.monotonic() > self.deadline:
            raise TaskTimeout(f"timed out after {self.task.budget.timeout_seconds:g} seconds")

    def check(self):
        """Raise if the task must stop; wait while the owner is gaming or making music."""
        self.check_cancel()
        reason = self._sup._busy_reason()
        if not reason:
            return
        self.paused = True
        start = last = time.monotonic()
        try:
            while reason:
                now = time.monotonic()
                self.deadline += now - last      # waiting for the owner does not use up the time budget
                last = now
                if now - start > MAX_BUSY_WAIT:
                    raise TaskBlocked(f"paused too long: {reason}")
                self._sup._note_waiting(self.task.task_id, reason)
                self.cancel.wait(self._sup.poll)
                self.check_cancel()
                reason = self._sup._busy_reason()
        finally:
            self.deadline += time.monotonic() - last
            self.paused = False
            self._sup._note_waiting(self.task.task_id, "")

    def _count(self, key, limit, what):
        with self._lock:
            if self.usage[key] >= limit:
                raise BudgetExceeded(f"{what} budget of {limit} used up")
            self.usage[key] += 1

    # -- model ----------------------------------------------------------
    def chat(self, messages, **kwargs):
        """One model call through the shared pool. Counted, bounded and cancellable between calls."""
        self.check()
        limit = self.task.budget.max_context_tokens
        if _estimate_tokens(messages) > limit:
            raise BudgetExceeded(f"context of about {_estimate_tokens(messages)} tokens is above the budget of {limit}")
        self._count("model_calls", self.task.budget.max_model_calls, "model-call")
        remaining = max(1.0, self.deadline - time.monotonic())
        kwargs.setdefault("timeout", min(600, remaining))
        with self._pool.acquire(self.task.task_id, self.task.role, should_stop=self.check_cancel) as model:
            self.check_cancel()
            answer = model.chat(messages, **kwargs)
        self.check_cancel()
        return answer

    # -- capabilities ---------------------------------------------------
    def call_capability(self, name, arguments=None):
        """One capability call through the gateway. Counted, bounded and repeat-checked."""
        arguments = dict(arguments or {})
        self.check()
        key = (str(name), json.dumps(arguments, sort_keys=True, default=str))
        with self._lock:
            n = self._calls.get(key, 0) + 1
            self._calls[key] = n
        if n >= MAX_IDENTICAL_CALLS:
            raise LoopDetected(f"the same call to {name} with the same arguments was made {n} times")
        self._count("tool_calls", self.task.budget.max_tool_calls, "tool-call")
        out = self._gateway.invoke(self.task, name, arguments)
        self.check_cancel()
        return out

    # -- plan -----------------------------------------------------------
    def dependency_results(self):
        """AgentResult of each completed dependency, by task id."""
        return self._sup._dependency_results(self.task)

    def spawn_child(self, child):
        """Add a child task to this plan. Counts against the plan's task limit and is validated like any task."""
        import dataclasses
        self.check_cancel()
        child = dataclasses.replace(child, parent_task_id=self.task.task_id)
        return self._sup.add_task(self.task, child)


__all__ = ["BudgetExceeded", "CapabilityBlocked", "LoopDetected", "RuntimeStop", "TaskBlocked", "TaskCancelled",
           "TaskServices", "TaskTimeout", "current_services", "MAX_IDENTICAL_CALLS"]
