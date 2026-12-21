import dataclasses
import threading
import time

import pytest

from kaiyou.agent_runtime import (
    AgentPlan, AgentResult, AgentRole, AgentSupervisor, AgentTask, CapabilityBlocked, LLMAgentExecutor,
    LocalModelPool, PlanError, ReadOnlyGateway, TaskBudget, TaskStore, current_services, validate_plan,
)
from kaiyou.agent_runtime.contracts import TaskOutcome, TaskStatus
from kaiyou.agent_runtime.state import INTERRUPTED_QUEUED, INTERRUPTED_RUNNING
from kaiyou.agent_runtime.validation import MAX_DEPTH, MAX_TASKS_PER_PLAN

R = AgentRole
B = TaskBudget(max_model_calls=3, max_tool_calls=3, max_context_tokens=4096, timeout_seconds=5)


def task(tid, deps=(), role=R.RESEARCH, obj=None, caps=(), budget=TaskBudget(), parent=None):
    return AgentTask(tid, obj or f"objective {tid}", role, tuple(deps), permitted_capabilities=frozenset(caps),
                     budget=budget, parent_task_id=parent)


def plan(*tasks, pid="p1", budget=B):
    return AgentPlan(pid, "test plan", tuple(tasks), budget=budget)


def problems(p):
    with pytest.raises(PlanError) as e:
        validate_plan(p)
    return " | ".join(e.value.problems)


class FakeModel:
    def __init__(self):
        self.calls = []
        self.replies = []

    def chat(self, messages, **kw):
        self.calls.append((messages, kw))
        return self.replies.pop(0) if self.replies else "ok"


class Fake:
    """Executor driven by a function(task, services) -> AgentResult or None (completed)."""
    def __init__(self, fn=None):
        self.fn = fn
        self.ran = []
        self.running = 0
        self.max_running = 0
        self.lock = threading.Lock()

    def execute(self, t, context):
        with self.lock:
            self.ran.append(t.task_id)
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        try:
            res = self.fn(t, current_services()) if self.fn else None
            return res or AgentResult(t.task_id, TaskOutcome.COMPLETED, "done " + t.task_id)
        finally:
            with self.lock:
                self.running -= 1


@pytest.fixture
def make(tmp_path):
    made = []

    def build(fn=None, busy=None, max_parallel=1, model=None, store_path=None, executor=None, gateway=None):
        sup = AgentSupervisor(executor or Fake(fn), LocalModelPool(model or FakeModel()), gateway=gateway,
                              store=TaskStore(store_path or str(tmp_path / "t.json")),
                              busy_check=busy or (lambda: None), max_parallel=max_parallel, poll=0.01,
                              busy_cache_seconds=0)
        made.append(sup)
        return sup
    yield build
    for s in made:
        s.shutdown()


def status(sup, tid):
    return sup.snapshot(tid).status


# ------------------------------------------------------------ validation
def test_valid_plan_inherits_and_fills_budgets():
    tasks, pb = validate_plan(plan(task("a"), task("b", ["a"], budget=TaskBudget(max_model_calls=1))))
    assert tasks[0].budget.max_model_calls == 3 and tasks[1].budget.max_model_calls == 1
    assert tasks[1].budget.timeout_seconds == 5


def test_unset_plan_budget_gets_safe_default_not_unlimited():
    tasks, pb = validate_plan(AgentPlan("p", "o", (task("a"),)))
    assert None not in (pb.max_model_calls, pb.max_tool_calls, pb.max_context_tokens, pb.timeout_seconds)
    assert tasks[0].budget.timeout_seconds == pb.timeout_seconds


def test_rejects_structure_errors():
    assert "duplicate" in problems(plan(task("a"), task("a")))
    assert "unknown task" in problems(plan(task("a", ["zz"])))
    assert "itself" in problems(plan(task("a", ["a"])))
    assert "cycle" in problems(plan(task("a", ["b"]), task("b", ["a"])))
    assert "unknown role" in problems(plan(task("a", role="wizard")))
    assert "no tasks" in problems(plan())
    assert "unknown parent" in problems(plan(task("a", parent="nope")))


def test_rejects_unbounded_or_excessive_budgets():
    assert "above the limit" in problems(plan(task("a"), budget=TaskBudget(max_model_calls=10**6)))
    assert "above zero" in problems(plan(task("a"), budget=TaskBudget(timeout_seconds=0)))
    assert "max_parallel_agents" in problems(plan(task("a"), budget=TaskBudget(max_parallel_agents=99)))


def test_task_count_and_depth_limits():
    many = [task(f"t{i}") for i in range(MAX_TASKS_PER_PLAN + 1)]
    assert "limit" in problems(plan(*many))
    chain = [task("c0", obj="o0")] + [task(f"c{i}", obj=f"o{i}", parent=f"c{i-1}") for i in range(1, MAX_DEPTH + 2)]
    assert "deeper" in problems(plan(*chain))
    validate_plan(plan(*chain[:MAX_DEPTH + 1]))


def test_child_cannot_exceed_parent_budget_or_capabilities():
    parent = task("p", caps={"current_time"}, budget=TaskBudget(max_model_calls=2))
    assert "above the parent" in problems(plan(parent, task("c", parent="p", budget=TaskBudget(max_model_calls=3))))
    assert "not held" in problems(plan(parent, task("c", parent="p", caps={"search_memory"})))
    tasks, _ = validate_plan(plan(parent, task("c", parent="p", caps={"current_time"})))
    assert tasks[1].budget.max_model_calls == 2  # inherited


def test_ancestor_repeating_objective_and_role_is_a_loop():
    a = task("a", obj="Fix the  build")
    b = task("b", parent="a", obj="fix the build")
    assert "repeats" in problems(plan(a, b))
    validate_plan(plan(a, task("b", parent="a", obj="fix the build", role=R.TESTING)))


# ------------------------------------------------------------ scheduling
def test_runs_in_dependency_order_sequentially(make):
    ex = Fake()
    sup = make(executor=ex)
    sup.submit(plan(task("c", ["b"]), task("b", ["a"]), task("a")))
    assert sup.wait("p1")
    assert ex.ran == ["a", "b", "c"] and ex.max_running == 1
    assert status(sup, "c") is TaskStatus.COMPLETED
    assert sup.snapshot("a").result.summary == "done a"


def test_dependency_results_require_completed_same_plan_records(make):
    sup = make()
    sup.store.add_plan("owned", "Review", 1)
    sup.store.add_plan("other", "Unrelated review", 1)
    review = task("review", ["good", "foreign", "running", "blocked", "wrong-outcome",
                             "no-result", "malformed", "missing"])

    cases = [
        ("good", "owned", TaskStatus.COMPLETED, TaskOutcome.COMPLETED),
        ("foreign", "other", TaskStatus.COMPLETED, TaskOutcome.COMPLETED),
        ("running", "owned", TaskStatus.RUNNING, TaskOutcome.COMPLETED),
        ("blocked", "owned", TaskStatus.BLOCKED, TaskOutcome.BLOCKED),
        ("wrong-outcome", "owned", TaskStatus.COMPLETED, TaskOutcome.BLOCKED),
        ("no-result", "owned", TaskStatus.COMPLETED, None),
        ("malformed", "owned", TaskStatus.COMPLETED, None),
        ("undeclared", "owned", TaskStatus.COMPLETED, TaskOutcome.COMPLETED),
    ]
    for task_id, plan_id, status, outcome in cases:
        sup.store.add_task(plan_id, task(task_id))
        result = AgentResult(task_id, outcome, "Review result") if outcome is not None else None
        sup.store.set_status(task_id, status, result)
    sup.store.tasks["malformed"]["result"] = {"summary": "Missing outcome and task ID"}

    assert sup._dependency_results(review) == {}
    sup.store.add_task("owned", review)
    assert sup._dependency_results(review) == {
        "good": AgentResult("good", TaskOutcome.COMPLETED, "Review result"),
    }


def test_parallelism_is_bounded_by_plan_and_supervisor(make):
    gate = threading.Event()

    def fn(t, svc):
        gate.wait(2)
    ex = Fake(fn)
    sup = make(executor=ex, max_parallel=3)
    sup.submit(plan(*[task(f"t{i}") for i in range(5)], budget=dataclasses.replace(B, max_parallel_agents=2)))
    time.sleep(0.3)
    assert ex.max_running == 2
    gate.set()
    assert sup.wait("p1")


def test_failed_dependency_blocks_dependents_with_reason(make):
    def fn(t, svc):
        if t.task_id == "a":
            raise RuntimeError("boom")
    sup = make(fn)
    sup.submit(plan(task("a"), task("b", ["a"]), task("c", ["b"]), task("d")))
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.FAILED and "boom" in sup.snapshot("a").result.summary
    assert status(sup, "b") is TaskStatus.BLOCKED and "dependency a" in sup.snapshot("b").result.summary
    assert status(sup, "c") is TaskStatus.BLOCKED
    assert status(sup, "d") is TaskStatus.COMPLETED


def test_submit_does_not_block_and_ids_cannot_be_reused(make):
    gate = threading.Event()
    sup = make(lambda t, s: gate.wait(2))
    t0 = time.monotonic()
    sup.submit(plan(task("a")))
    assert time.monotonic() - t0 < 0.5
    with pytest.raises(PlanError):
        sup.submit(plan(task("a"), pid="p2"))
    gate.set()


def test_cancel_queued_running_and_children(make):
    started, gate = threading.Event(), threading.Event()

    def fn(t, svc):
        if t.task_id != "a":
            return
        started.set()
        while True:
            svc.check_cancel()
            time.sleep(0.01)
    sup = make(fn)
    sup.submit(plan(task("a"), task("kid", parent="a", obj="kid job"), task("after", ["a"]), task("q")))
    assert started.wait(2)
    assert sup.cancel("a") is True
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.CANCELLED
    assert status(sup, "kid") is TaskStatus.CANCELLED
    assert status(sup, "after") is TaskStatus.BLOCKED
    assert status(sup, "q") is TaskStatus.COMPLETED
    assert sup.cancel("a") is False and sup.cancel("missing") is False


def test_cancel_plan_cancels_queued(make):
    gate = threading.Event()
    sup = make(lambda t, s: gate.wait(2))
    sup.submit(plan(task("a"), task("b"), task("c")))
    time.sleep(0.1)
    assert sup.cancel("p1")
    gate.set()
    assert sup.wait("p1")
    assert {status(sup, i) for i in "bc"} == {TaskStatus.CANCELLED}


def test_timeout_enforced_even_if_worker_ignores_it(make):
    release = threading.Event()
    t = task("a", budget=TaskBudget(timeout_seconds=0.2))
    sup = make(lambda t_, s: release.wait(3) if t_.task_id == "a" else None)
    sup.submit(plan(t, task("b")))
    assert sup.wait("p1", 3)
    assert status(sup, "a") is TaskStatus.FAILED and "timed out" in sup.snapshot("a").result.summary
    assert status(sup, "b") is TaskStatus.COMPLETED
    release.set()
    assert status(sup, "a") is TaskStatus.FAILED   # late result is discarded


def test_model_and_tool_budgets_enforced_by_runtime(make):
    model = FakeModel()

    def fn(t, svc):
        for i in range(10):
            svc.chat([{"role": "user", "content": "hi"}])
    sup = make(fn, model=model)
    sup.submit(plan(task("a")))
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.FAILED and "model-call budget" in sup.snapshot("a").result.summary
    assert len(model.calls) == 3
    assert sup.describe("a")["usage"]["model_calls"] == 3


def test_tool_budget_and_repeat_detection(make, tmp_path):
    class GW:
        def invoke(self, t, name, args):
            return "x"

    def spam(t, svc):
        for i in range(10):
            svc.call_capability("current_time", {"n": i})

    def repeat(t, svc):
        for i in range(10):
            svc.call_capability("current_time", {"same": 1})
    sup = make(spam, gateway=GW())
    sup.submit(plan(task("a", caps={"current_time"})))
    assert sup.wait("p1")
    assert "tool-call budget" in sup.snapshot("a").result.summary
    sup2 = make(repeat, gateway=GW(), store_path=str(tmp_path / "other.json"))
    sup2.submit(plan(task("r", caps={"current_time"}), pid="p9"))
    assert sup2.wait("p9")
    assert status(sup2, "r") is TaskStatus.FAILED and "same call" in sup2.snapshot("r").result.summary


def test_context_budget_enforced(make):
    sup = make(lambda t, s: s.chat([{"role": "user", "content": "x" * 100000}]))
    sup.submit(plan(task("a")))
    assert sup.wait("p1")
    assert "context" in sup.snapshot("a").result.summary


def test_spawn_child_counts_toward_plan_limit(make):
    spawned = []

    def fn(t, svc):
        if t.task_id == "a":
            for i in range(MAX_TASKS_PER_PLAN + 5):
                try:
                    svc.spawn_child(task(f"k{i}", obj=f"kid {i}"))
                    spawned.append(i)
                except PlanError:
                    break
    sup = make(fn)
    sup.submit(plan(task("a")))
    assert sup.wait("p1", 5)
    sup.wait("p1", 5)
    assert len(spawned) == MAX_TASKS_PER_PLAN - 1


def test_spawned_child_cannot_exceed_parent(make):
    err = []

    def fn(t, svc):
        try:
            svc.spawn_child(task("k", budget=TaskBudget(max_model_calls=99)))
        except PlanError as e:
            err.append(str(e))
    sup = make(fn)
    sup.submit(plan(task("a")))
    assert sup.wait("p1")
    assert err


# ------------------------------------------------------------ polite
def test_waits_while_owner_is_busy_then_runs(make):
    busy = {"v": "a game is fullscreen"}
    ex = Fake()
    sup = make(executor=ex, busy=lambda: busy["v"])
    sup.submit(plan(task("a")))
    time.sleep(0.2)
    assert status(sup, "a") is TaskStatus.QUEUED and ex.ran == []
    assert "fullscreen" in sup.describe("a")["waiting"]
    busy["v"] = None
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.COMPLETED


def test_running_task_pauses_between_calls_when_busy(make):
    busy = {"v": None}
    model = FakeModel()
    step, go = threading.Event(), threading.Event()

    def fn(t, svc):
        svc.chat([{"role": "user", "content": "1"}])
        step.set()
        go.wait(2)
        svc.chat([{"role": "user", "content": "2"}])
    sup = make(fn, busy=lambda: busy["v"], model=model)
    sup.submit(plan(task("a", budget=TaskBudget(timeout_seconds=0.4))))
    step.wait(2)
    busy["v"] = "music app open"
    go.set()
    time.sleep(0.8)   # longer than the timeout: waiting must not use the time budget
    assert status(sup, "a") is TaskStatus.RUNNING and len(model.calls) == 1
    busy["v"] = None
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.COMPLETED


# ------------------------------------------------------------ pool
def test_foreground_goes_before_queued_background():
    pool = LocalModelPool(FakeModel())
    order = []
    hold = threading.Event()

    def bg(n):
        with pool.acquire(n, R.RESEARCH):
            order.append(n)
            if n == "first":
                hold.wait(2)

    t1 = threading.Thread(target=bg, args=("first",)); t1.start()
    while pool.in_use == 0:
        time.sleep(0.005)
    t2 = threading.Thread(target=bg, args=("second",)); t2.start()
    time.sleep(0.1)

    def fg():
        with pool.foreground():
            order.append("chat")
    t3 = threading.Thread(target=fg); t3.start()
    time.sleep(0.1)
    hold.set()
    for t in (t1, t2, t3):
        t.join(2)
    assert order == ["first", "chat", "second"]


def test_one_model_one_lease_at_a_time():
    pool = LocalModelPool(FakeModel())
    peak, cur, lock = [0], [0], threading.Lock()

    def use():
        for _ in range(20):
            with pool.acquire("t", R.TESTING):
                with lock:
                    cur[0] += 1; peak[0] = max(peak[0], cur[0])
                with lock:
                    cur[0] -= 1
    ts = [threading.Thread(target=use) for _ in range(4)]
    [t.start() for t in ts]; [t.join(5) for t in ts]
    assert peak[0] == 1


# ------------------------------------------------------------ persistence
def test_state_survives_restart_and_interrupted_work_is_not_rerun(tmp_path):
    path = str(tmp_path / "s.json")
    store = TaskStore(path)
    from kaiyou.agent_runtime.validation import validate_plan as vp
    tasks, pb = vp(plan(task("done"), task("run"), task("wait", ["run"])))
    store.add_plan("p1", "o", 1)
    for t in tasks:
        store.add_task("p1", t)
    store.set_status("done", TaskStatus.COMPLETED, AgentResult("done", TaskOutcome.COMPLETED, "fine"))
    store.set_status("run", TaskStatus.RUNNING)
    store.flush()
    ex = Fake()
    sup = AgentSupervisor(ex, LocalModelPool(FakeModel()), store=TaskStore(path), busy_check=lambda: None)
    assert sup.snapshot("done").status is TaskStatus.COMPLETED and sup.snapshot("done").result.summary == "fine"
    assert sup.snapshot("run").status is TaskStatus.FAILED
    assert sup.snapshot("run").result.summary == INTERRUPTED_RUNNING
    assert sup.snapshot("wait").status is TaskStatus.CANCELLED
    assert sup.snapshot("wait").result.summary == INTERRUPTED_QUEUED
    time.sleep(0.2)
    assert ex.ran == []   # nothing was rerun
    sup.shutdown()


def test_corrupt_state_file_is_set_aside(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{not json")
    s = TaskStore(str(p))
    assert s.tasks == {} and s.load_note and (tmp_path / "bad.json.corrupt").exists()


def test_snapshot_unknown_task_raises(make):
    with pytest.raises(KeyError):
        make().snapshot("nope")


# ------------------------------------------------------------ gateway
def test_gateway_allows_only_permitted_readonly_and_reports_blocked():
    calls = []
    gw = ReadOnlyGateway(brain="B", lookup=lambda n: (lambda brain, a: calls.append((brain, n, a)) or "ok")
                         if n == "current_time" else None)
    t = task("a", caps={"current_time", "delete_everything"})
    assert gw.invoke(t, "current_time", {}) == "ok" and calls == [("B", "current_time", {})]
    with pytest.raises(CapabilityBlocked) as e:
        gw.invoke(t, "delete_everything", {})
    assert "needs the owner's yes" in e.value.reason
    with pytest.raises(CapabilityBlocked):
        gw.invoke(t, "current_time_not_permitted_here", {})
    with pytest.raises(CapabilityBlocked):
        gw.invoke(task("b"), "current_time", {})


def test_default_lookup_uses_agent_tools_readonly_set():
    from kaiyou.agent_runtime.gateway import lookup_capability
    assert lookup_capability("current_time") is not None
    assert lookup_capability("forget_everything") is None
    out = ReadOnlyGateway().invoke(task("a", caps={"current_time"}), "current_time", {})
    assert "tool_result" in out


def test_blocked_capability_marks_task_blocked(make):
    sup = make(lambda t, s: s.call_capability("run_shell", {"cmd": "x"}))
    sup.submit(plan(task("a", caps={"run_shell"}), task("b", ["a"])))
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.BLOCKED
    assert "needs the owner's yes" in sup.snapshot("a").result.summary
    assert status(sup, "b") is TaskStatus.BLOCKED


# ------------------------------------------------------------ real executor with a fake llm
def test_llm_executor_runs_tool_loop_through_runtime(make):
    model = FakeModel()
    model.replies = [{"content": "", "tool_calls": [{"function": {"name": "current_time", "arguments": {}}}]},
                     {"content": "It is late."}]
    sup = make(executor=LLMAgentExecutor(), model=model, gateway=ReadOnlyGateway())
    sup.submit(plan(task("a", caps={"current_time"})))
    assert sup.wait("p1")
    snap = sup.snapshot("a")
    assert snap.status is TaskStatus.COMPLETED and snap.result.summary == "It is late."
    assert len(model.calls) == 2 and model.calls[0][1]["tools"][0]["function"]["name"] == "current_time"
    assert model.calls[1][0][-1]["role"] == "tool"


def test_llm_executor_reports_blocked_tool(make):
    model = FakeModel()
    model.replies = [{"content": "", "tool_calls": [{"function": {"name": "current_time", "arguments": {}}}]}]
    sup = make(executor=LLMAgentExecutor(), model=model, gateway=ReadOnlyGateway())
    sup.submit(plan(task("a")))   # tool not permitted for this task
    assert sup.wait("p1")
    assert status(sup, "a") is TaskStatus.BLOCKED


def test_repeated_runs_have_no_race(make, tmp_path):
    for i in range(5):
        sup = make(store_path=str(tmp_path / f"r{i}.json"))
        sup.submit(plan(*[task(f"x{j}", [f"x{j-1}"] if j else []) for j in range(6)], pid=f"r{i}"))
        assert sup.wait(f"r{i}", 5)


def test_scheduler_sleeps_when_there_is_no_work(make):
    sup = make()
    sup.submit(plan(task("a")))
    assert sup.wait("p1", 3)
    looks = []
    real = sup._reap_locked
    sup._reap_locked = lambda: (looks.append(1), real())[1]
    time.sleep(0.2)  # the test supervisor polls every 0.01 s, so a busy loop would look about 20 times
    assert len(looks) <= 2
    sup.submit(plan(task("b"), pid="p2"))
    assert sup.wait("p2", 3) and sup.snapshot("b").status is TaskStatus.COMPLETED


def test_children_stop_when_their_parent_times_out(make):
    release = threading.Event()

    def work(t, svc):
        if t.task_id == "a":
            svc.spawn_child(task("kid"))
        release.wait(3)
    sup = make(work)
    sup.submit(plan(task("a", budget=TaskBudget(timeout_seconds=0.2))))
    assert sup.wait("p1", 3)
    release.set()
    assert sup.snapshot("a").status is TaskStatus.FAILED
    kid = sup.snapshot("kid")
    assert kid.status is TaskStatus.CANCELLED and "parent a timed out" in kid.result.summary


def test_pruning_never_drops_a_plan_that_is_being_added(tmp_path, monkeypatch):
    monkeypatch.setattr("kaiyou.agent_runtime.state.KEEP_PLANS", 1)
    store = TaskStore(str(tmp_path / "t.json"))
    store.add_plan("p1", "x", 1)
    store.add_task("p1", validate_plan(plan(task("a")))[0][0])
    store.add_plan("p2", "x", 1)
    assert set(store.plans) == {"p1", "p2"}
