"""Durable task state: one JSON file in the app data folder, written atomically (same pattern as journal.py).

A task that was queued or running when the app stopped comes back as cancelled or failed with the reason. It is
never rerun by itself.
"""

import json
import os
import threading
import time

from .contracts import AgentResult, ContextKind, ContextReference, TaskOutcome, TaskStatus

KEEP_PLANS = 100
TERMINAL = (TaskStatus.COMPLETED, TaskStatus.BLOCKED, TaskStatus.FAILED, TaskStatus.CANCELLED)

INTERRUPTED_RUNNING = "Interrupted: the app stopped while this task was running. It was not rerun."
INTERRUPTED_QUEUED = "Cancelled: the app stopped before this task started. It was not started; submit it again."


def default_path():
    from kaiyou import config
    d = config.path("data")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "agent_tasks.json")


def result_to_dict(r):
    if r is None:
        return None
    return {"task_id": r.task_id, "outcome": r.outcome.value, "summary": r.summary,
            "escalation_reason": r.escalation_reason,
            "evidence": [{"kind": e.kind.value, "identifier": e.identifier, "provenance": e.provenance,
                          "digest": e.digest} for e in r.evidence]}


def result_from_dict(d):
    if not d:
        return None
    return AgentResult(
        task_id=d["task_id"], outcome=TaskOutcome(d["outcome"]), summary=d.get("summary", ""),
        evidence=tuple(ContextReference(ContextKind(e["kind"]), e["identifier"], e.get("provenance"),
                                        e.get("digest")) for e in d.get("evidence", ())),
        escalation_reason=d.get("escalation_reason"))


class TaskStore:
    """In-memory records mirrored to disk on every change. Thread-safe."""

    def __init__(self, path=None):
        self.path = path or default_path()
        self._lock = threading.RLock()
        self.plans = {}      # plan_id -> {"objective", "created", "created_tasks", "max_parallel", "tasks": [ids]}
        self.tasks = {}      # task_id -> record dict
        self.recovered = []  # task ids changed by recovery on load
        self.load_note = ""
        self.write_error = ""
        self._load()

    # -- load / recover -------------------------------------------------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            self.plans = dict(data.get("plans", {}))
            self.tasks = dict(data.get("tasks", {}))
        except FileNotFoundError:
            return
        except (ValueError, OSError, AttributeError):
            try:
                os.replace(self.path, self.path + ".corrupt")
            except OSError:
                pass
            self.plans, self.tasks = {}, {}
            self.load_note = "The task file could not be read; it was set aside as agent_tasks.json.corrupt."
            return
        now = time.time()
        for tid, rec in self.tasks.items():
            status = rec.get("status")
            if status not in (TaskStatus.RUNNING.value, TaskStatus.QUEUED.value):
                continue
            running = status == TaskStatus.RUNNING.value
            reason = INTERRUPTED_RUNNING if running else INTERRUPTED_QUEUED
            outcome = TaskOutcome.FAILED if running else TaskOutcome.CANCELLED
            rec["status"] = (TaskStatus.FAILED if running else TaskStatus.CANCELLED).value
            rec["finished"] = now
            rec["result"] = result_to_dict(AgentResult(tid, outcome, reason, escalation_reason=reason))
            self.recovered.append(tid)
        if self.recovered:
            self._flush()

    def _flush(self):
        with self._lock:
            tmp = self.path + ".tmp"
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"version": 1, "plans": self.plans, "tasks": self.tasks}, f)
                for attempt in range(6):   # Windows can briefly lock the target (indexer, antivirus)
                    try:
                        os.replace(tmp, self.path)
                        break
                    except PermissionError:
                        if attempt == 5:
                            raise
                        time.sleep(0.02 * (attempt + 1))
                self.write_error = ""
            except OSError as e:           # keep running from memory; the next change tries again
                self.write_error = f"{type(e).__name__}: {e}"

    # -- writes ---------------------------------------------------------
    def add_plan(self, plan_id, objective, max_parallel):
        with self._lock:
            self.plans[plan_id] = {"objective": objective, "created": time.time(), "created_tasks": 0,
                                   "max_parallel": max_parallel, "tasks": []}
            self._prune()

    def add_task(self, plan_id, task):
        """Record an accepted (resolved) task as queued."""
        b = task.budget
        with self._lock:
            self.tasks[task.task_id] = {
                "task_id": task.task_id, "plan_id": plan_id, "objective": task.objective,
                "role": task.role.value, "dependencies": list(task.dependencies),
                "parent": task.parent_task_id, "capabilities": sorted(task.permitted_capabilities),
                "context": [{"kind": c.kind.value, "identifier": c.identifier, "provenance": c.provenance,
                             "digest": c.digest} for c in task.context.references],
                "budget": {"max_model_calls": b.max_model_calls, "max_tool_calls": b.max_tool_calls,
                           "max_context_tokens": b.max_context_tokens, "timeout_seconds": b.timeout_seconds,
                           "max_parallel_agents": b.max_parallel_agents},
                "status": TaskStatus.QUEUED.value, "result": None,
                "usage": {"model_calls": 0, "tool_calls": 0},
                "created": time.time(), "started": None, "finished": None}
            plan = self.plans[plan_id]
            plan["tasks"].append(task.task_id)
            plan["created_tasks"] += 1

    def set_status(self, task_id, status, result=None, usage=None):
        with self._lock:
            rec = self.tasks[task_id]
            rec["status"] = status.value
            now = time.time()
            if status is TaskStatus.RUNNING:
                rec["started"] = now
            if status in TERMINAL:
                rec["finished"] = now
            if result is not None:
                rec["result"] = result_to_dict(result)
            if usage is not None:
                rec["usage"] = dict(usage)

    def flush(self):
        with self._lock:
            self._flush()

    def _prune(self):
        if len(self.plans) <= KEEP_PLANS:
            return
        done = [pid for pid, p in sorted(self.plans.items(), key=lambda kv: kv[1]["created"])
                if p["tasks"] and all(self.tasks[t]["status"] in [s.value for s in TERMINAL] for t in p["tasks"])]
        for pid in done[:len(self.plans) - KEEP_PLANS]:
            for t in self.plans[pid]["tasks"]:
                self.tasks.pop(t, None)
            del self.plans[pid]

    # -- reads ----------------------------------------------------------
    def record(self, task_id):
        with self._lock:
            rec = self.tasks.get(task_id)
            return json.loads(json.dumps(rec)) if rec else None

    def plan_task_ids(self, plan_id):
        with self._lock:
            p = self.plans.get(plan_id)
            return list(p["tasks"]) if p else []
