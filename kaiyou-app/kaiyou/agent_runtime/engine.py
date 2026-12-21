"""AgentSupervisor: validates plans, schedules tasks in dependency order and enforces their limits.

Nothing here starts by itself: the scheduler thread starts on the first submit() and ends at shutdown(). The caller
never blocks (submit returns at once); work runs on daemon threads.
"""

import threading
import time

from .contracts import AgentResult, TaskOutcome, TaskSnapshot, TaskStatus
from .gateway import CapabilityBlocked, ReadOnlyGateway
from .services import RuntimeStop, TaskServices, _bind, _unbind
from .state import TERMINAL, TaskStore, result_from_dict
from .validation import MAX_TASKS_PER_PLAN, PlanError, _validate_tasks, validate_plan

_OUTCOME_STATUS = {TaskOutcome.COMPLETED: TaskStatus.COMPLETED, TaskOutcome.BLOCKED: TaskStatus.BLOCKED,
                   TaskOutcome.FAILED: TaskStatus.FAILED, TaskOutcome.CANCELLED: TaskStatus.CANCELLED}
_STATUS_OUTCOME = {v: k for k, v in _OUTCOME_STATUS.items()}


def _polite_busy():
    """Reason the owner is gaming or making music, else None. Never raises."""
    try:
        from kaiyou import polite
        return polite.user_busy()
    except Exception:
        return None


class AgentSupervisor:
    """Implements RuntimeSupervisor (submit, cancel, snapshot) plus add_task, wait, describe and shutdown."""

    def __init__(self, executor, pool, gateway=None, store=None, busy_check=None, max_parallel=1,
                 poll=0.05, busy_cache_seconds=3.0):
        self.executor = executor
        self.pool = pool
        self.gateway = gateway if gateway is not None else ReadOnlyGateway()
        self.store = store if store is not None else TaskStore()
        self._busy_fn = busy_check if busy_check is not None else _polite_busy
        self.max_parallel = max(1, int(max_parallel))
        self.poll = poll
        self._busy_cache_seconds = busy_cache_seconds
        self._busy_cache = (0.0, None)
        self._cv = threading.Condition(threading.RLock())
        self._tasks = {}      # task_id -> resolved AgentTask (live plans)
        self._slice = None    # the one heavy slot, shared by every running task of this supervisor
        self._live = {}       # task_id -> TaskServices of a running task
        self._waiting = {}    # task_id -> why it is waiting (owner busy)
        self._thread = None
        self._stop = False

    # -- RuntimeSupervisor ----------------------------------------------
    def submit(self, plan):
        tasks, plan_budget = validate_plan(plan)
        with self._cv:
            if self._stop:
                raise PlanError(["the supervisor was shut down"])
            clash = [t.task_id for t in tasks if t.task_id in self.store.tasks]
            if plan.plan_id in self.store.plans:
                clash.append(plan.plan_id)
            if clash:
                raise PlanError([f"id already used: {c!r}" for c in clash])
            self._check_capacity(len(tasks))
            self.store.add_plan(plan.plan_id, plan.objective, plan_budget.max_parallel_agents)
            # Durable history prunes old plans. Release their in-memory objectives too.
            for tid in self._tasks.keys() - self.store.tasks.keys():
                self._tasks.pop(tid)
            for t in tasks:
                self._tasks[t.task_id] = t
                self.store.add_task(plan.plan_id, t)
            self.store.flush()
            self._ensure_thread()
            self._cv.notify_all()
        return plan.plan_id

    def latest_plan(self):
        with self._cv:
            return next(reversed(self.store.plans), None)

    def _check_capacity(self, count):
        active = sum(row["status"] not in _TERMINAL_VALUES for row in self.store.tasks.values())
        if active + count > MAX_TASKS_PER_PLAN:
            raise PlanError([f"At most {MAX_TASKS_PER_PLAN} tasks may be queued or running at once."])

    def cancel(self, task_id):
        """Cancel a queued or running task (or every task of a plan id) and its children. True if anything changed."""
        with self._cv:
            if task_id in self.store.plans:
                ids = self.store.plan_task_ids(task_id)
            elif task_id in self.store.tasks:
                ids = [task_id]
            else:
                return False
            changed = False
            for tid in ids:
                changed |= self._cancel_tree_locked(tid, "cancelled on request")
            if changed:
                self.store.flush()
                self._cv.notify_all()
            return changed

    def snapshot(self, task_id):
        rec = self.store.record(task_id)
        if rec is None:
            raise KeyError(task_id)
        return TaskSnapshot(task_id, TaskStatus(rec["status"]), result_from_dict(rec["result"]))

    # -- extras ---------------------------------------------------------
    def describe(self, task_id):
        """Full stored record plus, while queued or running, why it is waiting."""
        rec = self.store.record(task_id)
        if rec is not None:
            rec["waiting"] = self._waiting.get(task_id, "")
        return rec

    def add_task(self, parent, child):
        """Add one child task to the parent's plan. Validated; counts toward the plan's task limit."""
        with self._cv:
            pid = self.store.tasks[parent.task_id]["plan_id"]
            plan = self.store.plans[pid]
            if plan["created_tasks"] + 1 > MAX_TASKS_PER_PLAN:
                raise PlanError([f"plan already created {plan['created_tasks']} tasks; the limit is "
                                 f"{MAX_TASKS_PER_PLAN}"])
            existing = {tid: self._tasks[tid] for tid in plan["tasks"] if tid in self._tasks}
            problems = []
            plan_budget = self._tasks[plan["tasks"][0]].budget  # only used when child has no parent (never here)
            out = _validate_tasks((child,), plan_budget, existing, MAX_TASKS_PER_PLAN, problems)
            if problems:
                raise PlanError(problems)
            if child.task_id in self.store.tasks:
                raise PlanError([f"id already used: {child.task_id!r}"])
            self._check_capacity(1)
            resolved = out[0]
            self._tasks[resolved.task_id] = resolved
            self.store.add_task(pid, resolved)
            self.store.flush()
            self._cv.notify_all()
            return resolved.task_id

    def wait(self, task_or_plan_id, timeout=10.0):
        """Block until the task (or every task of the plan) is finished. For tests and tools; True if finished."""
        end = time.monotonic() + timeout
        with self._cv:
            while True:
                ids = self.store.plan_task_ids(task_or_plan_id) or [task_or_plan_id]
                if all(self.store.tasks[i]["status"] in _TERMINAL_VALUES for i in ids if i in self.store.tasks):
                    return True
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cv.wait(min(left, 0.1))

    def shutdown(self, timeout=2.0):
        """Stop scheduling; running and queued tasks are recorded as cancelled."""
        with self._cv:
            self._stop = True
            for tid in list(self.store.tasks):
                self._cancel_tree_locked(tid, "cancelled: the supervisor shut down")
            self.store.flush()
            self._cv.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout)

    # -- owner busy -----------------------------------------------------
    def _busy_reason(self):
        now = time.monotonic()
        at, val = self._busy_cache
        if now - at < self._busy_cache_seconds:
            return val
        try:
            val = self._busy_fn() or None
        except Exception:
            val = None
        self._busy_cache = (now, val)
        return val

    def _note_waiting(self, task_id, reason):
        with self._cv:
            if reason:
                self._waiting[task_id] = reason
            else:
                self._waiting.pop(task_id, None)

    # -- scheduler ------------------------------------------------------
    def _ensure_thread(self):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True, name="agent-runtime-scheduler")
            self._thread.start()

    def _loop(self):
        while True:
            with self._cv:
                if self._stop:
                    return
                self._reap_locked()
                wants_start = bool(self._ready_locked())
            busy = self._busy_reason() if wants_start else None
            with self._cv:
                if self._stop:
                    return
                if busy:
                    for t in self._ready_locked(all_ready=True):
                        self._waiting[t.task_id] = busy
                else:
                    from kaiyou import slices as _slices
                    ready = self._ready_locked()
                    if ready and self._slice is None:
                        self._slice = _slices.acquire(f"agent:{ready[0].task_id}")
                    if self._slice is None:
                        for t in self._ready_locked(all_ready=True):
                            self._waiting[t.task_id] = f"waiting: {_slices.busy()} holds the slice"
                    else:
                        for t in ready:
                            self._waiting.pop(t.task_id, None)
                            self._start_locked(t)
                # With nothing queued or running, sleep until submit() or shutdown() wakes this thread.
                self._cv.wait(self.poll if self._live or self._queued_locked() else None)

    def _queued_locked(self):
        return any(r["status"] == TaskStatus.QUEUED.value for r in self.store.tasks.values())

    def _ready_locked(self, all_ready=False):
        running = [tid for tid in self._live]
        if len(running) >= self.max_parallel and not all_ready:
            return []
        per_plan = {}
        for tid in running:
            pid = self.store.tasks[tid]["plan_id"]
            per_plan[pid] = per_plan.get(pid, 0) + 1
        free = self.max_parallel - len(running)
        out = []
        for pid, plan in self.store.plans.items():
            for tid in plan["tasks"]:
                rec = self.store.tasks[tid]
                if rec["status"] != TaskStatus.QUEUED.value or tid not in self._tasks:
                    continue
                if not all(self.store.tasks[d]["status"] == TaskStatus.COMPLETED.value for d in rec["dependencies"]):
                    continue
                if not all_ready:
                    if free <= 0 or per_plan.get(pid, 0) >= plan["max_parallel"]:
                        continue
                    free -= 1
                    per_plan[pid] = per_plan.get(pid, 0) + 1
                out.append(self._tasks[tid])
        return out

    def _reap_locked(self):
        any_change = False
        changed = True
        while changed:
            changed = False
            for tid, rec in self.store.tasks.items():
                if rec["status"] != TaskStatus.QUEUED.value:
                    continue
                for dep in rec["dependencies"]:
                    d = self.store.tasks[dep]["status"]
                    if d in (TaskStatus.FAILED.value, TaskStatus.BLOCKED.value, TaskStatus.CANCELLED.value):
                        self._finish_locked(tid, TaskStatus.BLOCKED,
                                            f"blocked: dependency {dep} ended as {d}")
                        changed = any_change = True
                        break
        now = time.monotonic()
        for tid, svc in list(self._live.items()):
            if not svc.paused and now > svc.deadline:
                svc.stop_reason = "timed out"
                svc.cancel.set()
                self._finish_locked(tid, TaskStatus.FAILED,
                                    f"timed out after {svc.task.budget.timeout_seconds:g} seconds")
                for cid, rec in list(self.store.tasks.items()):
                    if rec["parent"] == tid:
                        self._cancel_tree_locked(cid, f"cancelled: parent {tid} timed out")
                any_change = True
        if any_change:
            self.store.flush()

    def _start_locked(self, task):
        svc = TaskServices(self, task, self.gateway, self.pool)
        self._live[task.task_id] = svc
        self.store.set_status(task.task_id, TaskStatus.RUNNING)
        self.store.flush()
        threading.Thread(target=self._work, args=(task, svc), daemon=True,
                         name=f"agent-task-{task.task_id}").start()

    def _work(self, task, svc):
        status, summary, result = TaskStatus.FAILED, "", None
        _bind(svc)
        try:
            res = self.executor.execute(task, task.context)
            if not isinstance(res, AgentResult) or res.task_id != task.task_id:
                summary = "the executor returned something other than this task's AgentResult"
            else:
                status, summary, result = _OUTCOME_STATUS[res.outcome], res.summary, res
        except RuntimeStop as e:
            status, summary = e.status, e.reason
        except CapabilityBlocked as e:
            status, summary = TaskStatus.BLOCKED, e.reason
        except BaseException as e:  # the worker must never take the supervisor down
            summary = f"{type(e).__name__}: {e}"
        finally:
            _unbind()
        with self._cv:
            if self._live.get(task.task_id) is svc:   # not already cancelled or timed out
                self._finish_locked(task.task_id, status, summary, result)
                self.store.flush()
                self._cv.notify_all()

    def _finish_locked(self, task_id, status, reason, result=None):
        svc = self._live.pop(task_id, None)
        if not self._live and self._slice is not None:
            from kaiyou import slices as _slices
            _slices.release(self._slice)
            self._slice = None
        usage = svc.usage if svc else None
        if result is None:
            result = AgentResult(task_id, _STATUS_OUTCOME[status], reason,
                                 escalation_reason=None if status is TaskStatus.COMPLETED else reason)
        self.store.set_status(task_id, status, result, usage)
        self._waiting.pop(task_id, None)
        # every task that ends is written to the shared memory the rest of KaiYou reads
        try:
            from . import neural
            task = self._tasks.get(task_id)
            if task is not None:
                neural.remember_task(task, status, reason or (result.summary if result else ""), usage)
        except Exception:
            pass
        self._cv.notify_all()

    def _cancel_tree_locked(self, task_id, reason):
        changed = False
        rec = self.store.tasks.get(task_id)
        if rec is None:
            return False
        status = rec["status"]
        if status == TaskStatus.QUEUED.value:
            self._finish_locked(task_id, TaskStatus.CANCELLED, reason)
            changed = True
        elif status == TaskStatus.RUNNING.value:
            svc = self._live.get(task_id)
            if svc is not None:
                svc.stop_reason = reason
                svc.cancel.set()
            self._finish_locked(task_id, TaskStatus.CANCELLED, reason)
            changed = True
        for cid, crec in list(self.store.tasks.items()):
            if crec["parent"] == task_id:
                changed |= self._cancel_tree_locked(cid, f"cancelled: parent {task_id} was cancelled")
        return changed

    def _dependency_results(self, task):
        out = {}
        owner = self.store.record(task.task_id)
        if not owner or not owner.get("plan_id"):
            return out
        for dep in task.dependencies:
            rec = self.store.record(dep)
            if (not rec or rec.get("plan_id") != owner["plan_id"]
                    or rec.get("status") != TaskStatus.COMPLETED.value):
                continue
            try:
                result = result_from_dict(rec.get("result"))
            except (KeyError, ValueError, TypeError, AttributeError):
                continue
            if result and result.task_id == dep and result.outcome is TaskOutcome.COMPLETED:
                out[dep] = result
        return out


_TERMINAL_VALUES = tuple(s.value for s in TERMINAL)
