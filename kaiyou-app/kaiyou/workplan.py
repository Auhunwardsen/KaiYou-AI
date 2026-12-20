"""The work plan: heavy creative work done in pieces, with a governor, so the machine is never stressed.

What this is, in one sentence: **a big job is cut into small steps, and each step is started only when the
machine has room for it** - measured, not guessed.

Why it is new in practice: creative software (Blender, Unreal, a game build) normally means "start it and hope".
Here a plan is a list of steps, each with an estimated load, and a governor decides when the next step may
start from what the machine is actually doing: free RAM, CPU busy-ness, the owner's own activity (gaming,
music, a meeting), and the battery. Between steps the plan breathes (`cooldown`), and the whole plan can be
paused, resumed or stopped at any time. Every step is one operation the Studio Bridge knows (`tool`, `op`),
so a plan cannot do anything the Bridge could not do.

Safety rules that hold for every plan:

  * a plan runs at most `MAX_STEPS` steps and holds a total time budget; past it the plan stops and says so;
  * a step is skipped (not failed) when the machine is busy, and the plan waits rather than pushes through;
  * the owner's activity always wins: a plan yields while they are gaming or making music, and resumes after;
  * nothing is deleted: a step writes to the path the plan names, and the plan records what it wrote;
  * the plan's own state is in memory; what it did goes into the shared HexStore under `plan:<id>`.

Public API:
  Step, Plan, Governor (pure: `verdict(sample)` -> ("go" | "wait", reason))
  PlanRunner(brain, store=None, governor=None, sample=None) with submit/status/pause/resume/stop/history
  `describe_plan(plan)` -> the sentence the chat shows
"""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field

from . import hexstore

MAX_STEPS = 24              # a plan may not be longer than this
MAX_PLAN_SECONDS = 6 * 3600  # nor run longer than this in total
DEFAULT_COOLDOWN = 2.0       # seconds to breathe between steps
PLAN_KEY = "plan:"

# ---- what the machine is doing --------------------------------------------
@dataclass
class Sample:
    ram_free_mb: int = 4096
    ram_total_mb: int = 8192
    cpu_percent: float = 0.0
    busy: bool = False           # the owner is gaming / making music / in a call
    on_battery: bool = False
    heavy_load: float = 0.0      # 0..1: the largest load any running step reported


@dataclass(frozen=True)
class Governor:
    """Decides whether the next step may start. Pure: same sample, same answer."""
    min_free_mb: int = 1200        # keep this much RAM free for the owner
    max_cpu_percent: float = 85.0  # do not add load to a busy CPU
    allow_on_battery: bool = False

    def verdict(self, sample):
        if sample.busy:
            return "wait", "the owner is busy"
        if sample.on_battery and not self.allow_on_battery:
            return "wait", "on battery"
        if sample.ram_free_mb < self.min_free_mb:
            return "wait", f"only {sample.ram_free_mb} MB RAM free"
        if sample.cpu_percent > self.max_cpu_percent:
            return "wait", f"CPU at {sample.cpu_percent:.0f}%"
        return "go", ""


def sample_machine(busy_fn=None):
    """Read the machine's state without importing anything heavy. Never raises."""
    ram_free, ram_total, cpu = 4096, 8192, 0.0
    try:
        from . import polite
        cpu = float(polite.cpu_percent() or 0.0)
    except Exception:
        pass
    try:
        import psutil
        vm = psutil.virtual_memory()
        ram_free, ram_total = int(vm.available // (1024 * 1024)), int(vm.total // (1024 * 1024))
    except Exception:
        pass
    busy = False
    try:
        if busy_fn is not None:
            busy = bool(busy_fn())
        else:
            from . import polite
            busy = not polite.ok_to_work()[0]
    except Exception:
        busy = False
    on_battery = False
    try:
        import psutil
        bat = psutil.sensors_battery()
        on_battery = bool(bat is not None and not bat.power_plugged)
    except Exception:
        on_battery = False
    return Sample(ram_free_mb=ram_free, ram_total_mb=ram_total, cpu_percent=cpu, busy=busy, on_battery=on_battery)


# ---- the plan --------------------------------------------------------------
@dataclass
class Step:
    tool: str
    op: str
    out: str = ""
    extra: dict = field(default_factory=dict)
    timeout: float = 900.0
    status: str = "pending"      # pending | running | done | failed | skipped
    seconds: float = 0.0
    note: str = ""
    grid: dict = field(default_factory=dict)   # {param: [values]} -> the step is chosen by measurement
    device: object = None                      # hardware_layer.Device: the slice this step may use

    def as_dict(self):
        return {"tool": self.tool, "op": self.op, "out": self.out, "status": self.status,
                "seconds": round(self.seconds, 2), "note": self.note,
                "grid": self.grid or {}, "chosen": self.extra or {},
                "device": self.device.as_dict() if self.device is not None else {}}


@dataclass
class Plan:
    plan_id: str
    title: str
    steps: list = field(default_factory=list)
    status: str = "queued"       # queued | running | paused | done | failed | stopped
    created: float = field(default_factory=time.time)
    started: float = 0.0
    finished: float = 0.0
    note: str = ""

    def as_dict(self):
        return {"id": self.plan_id, "title": self.title, "status": self.status,
                "steps": [s.as_dict() for s in self.steps], "note": self.note,
                "seconds": round((self.finished or time.time()) - self.started, 1) if self.started else 0.0}


def make_plan(title, steps, plan_id=None, check=True):
    """A plan from a list of (tool, op, out) or Step. Raises ValueError when it is not a plan we can run.

    `check=False` skips the "is the tool installed" preflight: the plan is still built, and the runner fails
    the step itself when it gets there (useful for a plan the owner will run after installing the tool).
    """
    built = []
    for item in steps:
        step = item if isinstance(item, Step) else Step(*item[:3], **({"extra": item[3]} if len(item) > 3 else {}))
        built.append(step)
    if not built:
        raise ValueError("a plan needs at least one step")
    if len(built) > MAX_STEPS:
        raise ValueError(f"a plan may have at most {MAX_STEPS} steps (got {len(built)})")
    if check:
        from . import studio_bridge as SB
        for step in built:
            problems = SB.preflight(step.tool, step.op)
            if problems:
                raise ValueError("; ".join(problems))
    plan_id = plan_id or f"p{int(time.time() * 1000)}"
    return Plan(plan_id=plan_id, title=str(title or "untitled plan"), steps=built)


def describe_plan(plan):
    done = sum(1 for s in plan.steps if s.status == "done")
    rows = [f"**{plan.title}** · {plan.status} · {done}/{len(plan.steps)} step(s)"]
    if plan.note:
        rows.append(plan.note)
    for step in plan.steps[:8]:
        rows.append(f"- {step.tool} {step.op}: {step.status}" + (f" ({step.note})" if step.note else ""))
    if len(plan.steps) > 8:
        rows.append(f"- … and {len(plan.steps) - 8} more")
    return "\n".join(rows)


# ---- the runner ------------------------------------------------------------
class PlanRunner:
    """Runs one plan at a time, step by step, only when the governor says the machine has room."""

    def __init__(self, brain=None, store=None, governor=None, sample=None, cooldown=DEFAULT_COOLDOWN,
                 run_step=None):
        self.brain = brain
        self.store = store
        self.governor = governor or Governor()
        self._sample = sample or sample_machine
        self.cooldown = max(0.0, float(cooldown))
        self._run_step = run_step
        self._lock = threading.RLock()
        self._plans = {}
        self._order = []
        self._thread = None
        self._stop = False
        self._paused = threading.Event()

    # -- control ---------------------------------------------------------
    def research(self, plan, topics=None):
        """Look the plan's technique up before it runs, and keep it in the shared store.

        Best-effort: offline or a busy PC simply means the plan runs without a reference, never that it fails.
        Returns the number of topics that were found.
        """
        try:
            from . import references
        except Exception:
            return 0
        wanted = list(topics or [plan.title])[:6]
        found = 0
        for topic in wanted:
            try:
                if references.lookup(topic, store=self.store) is not None:
                    found += 1
            except Exception:
                continue
        return found

    def submit(self, plan, research=True):
        with self._lock:
            if self._stop:
                raise ValueError("the plan runner was shut down")
            if plan.plan_id in self._plans:
                raise ValueError(f"a plan called {plan.plan_id!r} already exists")
            self._plans[plan.plan_id] = plan
            self._order.append(plan.plan_id)
            self._ensure_thread()
        if research:
            try:
                self.research(plan)
            except Exception:
                pass
        return plan.plan_id

    def _ensure_thread(self):
        with self._lock:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._loop, name="kaiyou-plan", daemon=True)
                self._thread.start()

    def status(self, plan_id=None):
        with self._lock:
            if plan_id is not None:
                plan = self._plans.get(plan_id)
                return plan.as_dict() if plan else None
            return [self._plans[p].as_dict() for p in reversed(self._order)]

    def pause(self, plan_id):
        with self._lock:
            plan = self._plans.get(plan_id)
            if not plan or plan.status != "running":
                return False
            plan.status = "paused"
            self._paused.set()
            return True

    def resume(self, plan_id):
        with self._lock:
            plan = self._plans.get(plan_id)
            if not plan or plan.status != "paused":
                return False
            plan.status = "running"
            self._paused.clear()
            return True

    def stop(self, plan_id):
        with self._lock:
            plan = self._plans.get(plan_id)
            if not plan or plan.status not in ("queued", "running", "paused"):
                return False
            plan.status = "stopped"
            plan.finished = time.time()
            for step in plan.steps:
                if step.status in ("pending", "running"):
                    step.status = "skipped"
                    step.note = "plan stopped"
            self._paused.clear()
            return True

    def shutdown(self, timeout=2.0):
        self._stop = True
        self._paused.clear()
        t = self._thread
        if t is not None:
            t.join(timeout)

    # -- the loop --------------------------------------------------------
    def _next_plan(self):
        with self._lock:
            for pid in self._order:
                plan = self._plans[pid]
                if plan.status == "queued":
                    return plan
                if plan.status == "running":
                    return plan
        return None

    def _loop(self):
        while not self._stop:
            plan = self._next_plan()
            if plan is None:
                time.sleep(0.05)
                continue
            if plan.status == "queued":
                with self._lock:
                    plan.status = "running"
                    plan.started = time.time()
            self._advance(plan)
            time.sleep(0.02)

    def _advance(self, plan):
        if plan.status == "paused":
            self._paused.wait(0.1)
            return
        if plan.status != "running":
            return
        step = next((s for s in plan.steps if s.status == "pending"), None)
        if step is None:
            with self._lock:
                failed = any(s.status == "failed" for s in plan.steps)
                plan.status = "failed" if failed else "done"
                plan.finished = time.time()
            self._record(plan)
            if plan.status == "done":
                try:                      # what worked once becomes a recipe others start from
                    from . import recipes
                    recipes.learn_from(plan, store=self.store)
                except Exception:
                    pass
            return
        if time.time() - plan.started > MAX_PLAN_SECONDS:
            with self._lock:
                plan.status = "stopped"
                plan.note = f"stopped after {MAX_PLAN_SECONDS // 3600}h budget"
                plan.finished = time.time()
            self._record(plan)
            return
        try:
            sample = self._sample()
        except Exception:
            sample = Sample()
        verdict, reason = self.governor.verdict(sample)
        if verdict != "go":
            plan.note = f"waiting: {reason}"
            time.sleep(max(0.1, self.cooldown))
            return
        if getattr(step, "device", None) is not None:
            from . import slices as _slices
            ticket = _slices.acquire(f"plan:{plan.plan_id}")
            if ticket is None:                      # one heavy job at a time: wait, never fail
                plan.note = f"waiting: {_slices.busy()} holds the slice"
                time.sleep(max(0.1, self.cooldown))
                return
            try:
                lease_ = self._lease_step(step)
                if lease_ is None or not lease_.held:
                    plan.note = f"waiting: {getattr(lease_, 'reason', '') or 'no slice for this step'}"
                else:
                    self._run(plan, step, lease_)
                    return
            finally:
                _slices.release(ticket)
            time.sleep(max(0.1, self.cooldown))
            return
        self._run(plan, step)

    def _collapse(self, step):
        """Hold every candidate of a step at once, let the evidence interfere, and measure one.

        Returns the chosen `extra` (the step's own extra merged with the measured values) or the step's own
        extra when it has no grid. Never raises: a broken superposition is just the base values.
        """
        if not step.grid:
            return dict(step.extra or {})
        try:
            from . import quantum
            template = {"tool": step.tool, "op": step.op, "out": step.out, "extra": dict(step.extra or {})}
            candidates = quantum.vary(template, step.grid)
            space = quantum.Space(candidates).interfere()
            winner = space.measure(self._rng())
            data = dict(winner.data or {})
            return dict(data.get("extra") or {})
        except Exception:
            return dict(step.extra or {})

    def _rng(self):
        """The random source for a measurement: a callable returning one, or None for the default."""
        source = getattr(self, "rng", None)
        return source() if callable(source) else source

    def _lease_step(self, step):
        """Rent the step's slice before it runs. Returns the Lease (or None when the step names no device)."""
        if getattr(step, "device", None) is None:
            return None
        try:
            from . import hardware_layer as HL
            lease_ = HL.lease(step.device, store=self.store, author="plan")
            if lease_ is not None and lease_.held:
                return lease_
            if lease_ is not None:
                step.note = f"waiting: {lease_.reason}"[:200]
            return lease_
        except Exception:
            return None

    def _run(self, plan, step, lease_=None):
        with self._lock:
            step.status = "running"
            plan.note = f"running {step.tool} {step.op}"
        chosen = self._collapse(step)
        if chosen != (step.extra or {}):
            step.extra = chosen
            step.note = "measured " + ", ".join(f"{k}={v}" for k, v in chosen.items())
            plan.note = f"measured {step.tool} {step.op}: " + ", ".join(f"{k}={v}" for k, v in chosen.items())
        started = time.time()
        try:
            if self._run_step is not None:
                result = self._run_step(step)
            else:
                from . import studio_bridge as SB
                result = SB.run(step.tool, step.op, script=SB.script_for(step.tool, step.op), out=step.out or None,
                                extra=dict(step.extra or {}), timeout=step.timeout, store=self.store,
                                device=step.device)
            step.status = "done" if getattr(result, "ok", False) else "failed"
            step.note = "" if getattr(result, "ok", False) else str(getattr(result, "error", "") or "")[:200]
        except Exception as exc:
            step.status = "failed"
            step.note = f"{type(exc).__name__}: {exc}"[:200]
        step.seconds = time.time() - started
        if lease_ is not None:
            try:
                from . import hardware_layer as HL
                HL.release(lease_, store=self.store, author="plan")
            except Exception:
                pass
        if step.status == "failed" and step.note:
            with self._lock:
                plan.note = f"step failed: {step.note}"
        time.sleep(self.cooldown)

    def _record(self, plan):
        try:
            store = self.store if self.store is not None else hexstore.shared_store()
            store.put(f"{PLAN_KEY}{plan.plan_id}", json.dumps(plan.as_dict()), tags=("plan",),
                      author="planner", note=f"{plan.title}: {plan.status}")
        except Exception:
            pass

    # -- the sentence the chat shows -------------------------------------
    def describe(self):
        rows = self.status()
        if not rows:
            return "No plans yet. `/plan <title> | <tool>:<op> [out=path]` makes one."
        return "\n\n".join(describe_plan(self._plans[row["id"]]) for row in rows[:3])


_shared = {}
_shared_lock = threading.Lock()


def shared(brain=None, store=None):
    with _shared_lock:
        key = id(brain)
        runner = _shared.get(key)
        if runner is None or runner._stop:
            runner = PlanRunner(brain, store=store)
            _shared[key] = runner
        return runner
