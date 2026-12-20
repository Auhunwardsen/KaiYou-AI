"""Plan validation: structure, limits, bounded budgets and non-escalating capabilities.

Every budget field must end up filled in and bounded. A task that leaves a field unset inherits it from its parent
task (or from the plan for a top-level task); a plan that leaves a field unset gets DEFAULT_BUDGET. A task can never
ask for more than its parent, and can never hold a capability its parent does not hold.
"""

import dataclasses
import re

from .contracts import AgentPlan, AgentTask, TaskBudget
from .roles import AgentRole

MAX_TASKS_PER_PLAN = 15
MAX_DEPTH = 3            # parent chain length below a top-level task (0 = top level)
MAX_PARALLEL = 4

# Safe defaults for a plan that leaves a field unset. Never unlimited.
DEFAULT_BUDGET = TaskBudget(max_model_calls=8, max_tool_calls=8, max_context_tokens=8192,
                            timeout_seconds=300.0, max_parallel_agents=1)
# Hard ceilings no plan may exceed.
HARD_LIMITS = {"max_model_calls": 50, "max_tool_calls": 100, "max_context_tokens": 131072,
               "timeout_seconds": 3600.0}
_BOUNDED = tuple(HARD_LIMITS)
_PERCENT = ("max_cpu_percent",)


class PlanError(ValueError):
    """The plan was rejected. `problems` lists every reason found."""

    def __init__(self, problems):
        self.problems = tuple(problems)
        super().__init__("; ".join(self.problems))


def normalize_objective(text):
    return re.sub(r"\s+", " ", str(text or "")).strip().casefold()


def _check_budget_values(label, budget, problems):
    for name, limit in HARD_LIMITS.items():
        value = getattr(budget, name)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
            problems.append(f"{label}: {name} must be a number")
        elif value <= 0:
            problems.append(f"{label}: {name} must be above zero")
        elif value > limit:
            problems.append(f"{label}: {name} {value} is above the limit {limit}")
    par = budget.max_parallel_agents
    if isinstance(par, bool) or not isinstance(par, int) or not 1 <= par <= MAX_PARALLEL:
        problems.append(f"{label}: max_parallel_agents must be 1 to {MAX_PARALLEL}")
    for name in ("max_cpu_percent", "max_ram_mb", "max_vram_mb"):
        value = getattr(budget, name)
        if value is not None and (isinstance(value, bool) or not isinstance(value, int) or value <= 0):
            problems.append(f"{label}: {name} must be a positive whole number")


def resolve_plan_budget(plan_budget):
    """Plan budget with every unset bounded field replaced by the documented default."""
    values = {name: (getattr(plan_budget, name) if getattr(plan_budget, name) is not None
                     else getattr(DEFAULT_BUDGET, name)) for name in _BOUNDED}
    return dataclasses.replace(plan_budget, **values)


def inherit_budget(child, parent):
    """Child budget with unset fields taken from the parent. Returns (budget, problems)."""
    problems = []
    values = {}
    for name in _BOUNDED + ("max_cpu_percent", "max_ram_mb", "max_vram_mb"):
        c, p = getattr(child, name), getattr(parent, name)
        if c is None:
            values[name] = p
        else:
            if p is not None and c > p:
                problems.append(f"{name} {c} is above the parent's {p}")
            values[name] = c
    return dataclasses.replace(child, **values), problems


def ancestry(task_id, by_id):
    """Parent chain of a task, nearest first. Stops at a missing parent or a repeated id."""
    out, seen = [], {task_id}
    node = by_id.get(task_id)
    while node is not None and node.parent_task_id and node.parent_task_id not in seen:
        seen.add(node.parent_task_id)
        node = by_id.get(node.parent_task_id)
        if node is not None:
            out.append(node)
    return out


def _find_cycle(by_id):
    """First dependency cycle as a list of ids, else None. Iterative, so deep plans cannot overflow the stack."""
    state = {}
    for start in by_id:
        if start in state:
            continue
        stack = [(start, iter(by_id[start].dependencies))]
        path = [start]
        state[start] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                state[node] = 2
                stack.pop()
                path.pop()
                continue
            if nxt not in by_id:
                continue
            if state.get(nxt) == 1:
                return path[path.index(nxt):] + [nxt]
            if nxt not in state:
                state[nxt] = 1
                path.append(nxt)
                stack.append((nxt, iter(by_id[nxt].dependencies)))
    return None


def validate_plan(plan, existing=None):
    """Validate `plan` and return (tasks with fully resolved budgets, resolved plan budget).

    `existing` maps task_id to already accepted (resolved) tasks of the same plan; it is used when a running task
    adds a child. Raises PlanError listing every problem."""
    problems = []
    if not isinstance(plan, AgentPlan):
        raise PlanError(["not an AgentPlan"])
    if not str(plan.plan_id or "").strip():
        problems.append("plan_id is empty")
    if not str(plan.objective or "").strip():
        problems.append("plan objective is empty")
    if not plan.tasks:
        problems.append("plan has no tasks")
    for role in plan.additional_roles:
        if not isinstance(role, AgentRole):
            problems.append(f"unknown additional role {role!r}")
    _check_budget_values("plan", plan.budget, problems)
    if problems:
        raise PlanError(problems)
    plan_budget = resolve_plan_budget(plan.budget)
    tasks = _validate_tasks(plan.tasks, plan_budget, dict(existing or {}), MAX_TASKS_PER_PLAN, problems)
    if problems:
        raise PlanError(problems)
    return tasks, plan_budget


def _validate_tasks(new_tasks, plan_budget, existing, limit, problems):
    by_id = dict(existing)
    for t in new_tasks:
        if not isinstance(t, AgentTask):
            problems.append(f"not an AgentTask: {t!r}")
            continue
        tid = str(t.task_id or "").strip()
        if not tid:
            problems.append("a task has an empty id")
        elif t.task_id in by_id:
            problems.append(f"duplicate task id {t.task_id!r}")
        else:
            by_id[t.task_id] = t
    if len(by_id) > limit:
        problems.append(f"{len(by_id)} tasks is above the limit of {limit} per plan")
    if problems:
        return ()
    for t in new_tasks:
        if not isinstance(t.role, AgentRole):
            problems.append(f"{t.task_id}: unknown role {t.role!r}")
        if not str(t.objective or "").strip():
            problems.append(f"{t.task_id}: objective is empty")
        for dep in t.dependencies:
            if dep not in by_id:
                problems.append(f"{t.task_id}: depends on unknown task {dep!r}")
            elif dep == t.task_id:
                problems.append(f"{t.task_id}: depends on itself")
        if t.parent_task_id is not None:
            if t.parent_task_id not in by_id:
                problems.append(f"{t.task_id}: unknown parent {t.parent_task_id!r}")
            elif t.parent_task_id == t.task_id:
                problems.append(f"{t.task_id}: is its own parent")
        if not all(isinstance(c, str) and c for c in t.permitted_capabilities):
            problems.append(f"{t.task_id}: capability names must be non-empty strings")
        _check_budget_values(t.task_id, t.budget, problems)
    if problems:
        return ()
    cycle = _find_cycle(by_id)
    if cycle:
        problems.append("dependency cycle: " + " -> ".join(cycle))
        return ()
    # parent chains must end (no parent cycles) and respect depth
    for t in new_tasks:
        seen, node, depth = {t.task_id}, t, 0
        while node.parent_task_id:
            if node.parent_task_id in seen:
                problems.append(f"{t.task_id}: parent chain loops")
                break
            seen.add(node.parent_task_id)
            node = by_id[node.parent_task_id]
            depth += 1
            if depth > MAX_DEPTH:
                problems.append(f"{t.task_id}: nested deeper than {MAX_DEPTH} levels")
                break
    if problems:
        return ()
    # same objective and role as one of its own ancestors is a delegation loop
    for t in new_tasks:
        key = (normalize_objective(t.objective), t.role)
        for anc in ancestry(t.task_id, by_id):
            if (normalize_objective(anc.objective), anc.role) == key:
                problems.append(f"{t.task_id}: repeats the objective and role of its ancestor {anc.task_id}")
                break
    if problems:
        return ()
    # resolve budgets and capabilities parent-first
    resolved = dict(existing)
    pending = {t.task_id: t for t in new_tasks}

    def resolve(tid):
        if tid in resolved:
            return resolved[tid]
        t = pending[tid]
        parent = resolve(t.parent_task_id) if t.parent_task_id else None
        parent_budget = parent.budget if parent else plan_budget
        budget, errs = inherit_budget(t.budget, parent_budget)
        problems.extend(f"{tid}: {e}" for e in errs)
        if parent is not None and not set(t.permitted_capabilities) <= set(parent.permitted_capabilities):
            extra = sorted(set(t.permitted_capabilities) - set(parent.permitted_capabilities))
            problems.append(f"{tid}: capabilities {extra} are not held by parent {parent.task_id}")
        budget = dataclasses.replace(budget, max_parallel_agents=parent_budget.max_parallel_agents)
        resolved[tid] = dataclasses.replace(t, budget=budget)
        return resolved[tid]

    out = tuple(resolve(t.task_id) for t in new_tasks)
    return out
