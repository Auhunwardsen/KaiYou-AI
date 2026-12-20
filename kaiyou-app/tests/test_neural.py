"""The neural system's shared memory: the agent runtime reads and writes the HexStore, and stands in the same
one-slice queue as the fabric, the video plan and the governed plan."""
import time

import pytest

from kaiyou import hexstore, slices
from kaiyou.agent_runtime import (AgentPlan, AgentRole, AgentSupervisor, AgentTask, ReadOnlyGateway, TaskBudget,
                                  TaskStore, neural)


class _Exec:
    """A tiny executor: no model, no tools, always completes."""

    def execute(self, task, context):
        from kaiyou.agent_runtime import AgentResult, TaskOutcome
        return AgentResult(task.task_id, TaskOutcome.COMPLETED, "did: " + task.objective)


@pytest.fixture()
def memory():
    store = hexstore.HexStore(str(_tmp("k.hex")))
    neural._STORE["store"] = store
    slices.reset()
    yield store
    neural._STORE["store"] = None
    slices.reset()


def _tmp(name):
    import tempfile, os
    return os.path.join(tempfile.mkdtemp(), name)


def _supervisor():
    return AgentSupervisor(_Exec(), pool=None, gateway=ReadOnlyGateway(None),
                           store=TaskStore(str(_tmp("agent_tasks.json"))), busy_check=lambda: None)


def _plan(pid, tid):
    task = AgentTask(tid, "build a metal material", AgentRole.DEVELOPER, permitted_capabilities=frozenset())
    return AgentPlan(pid, "one task", (task,),
                     budget=TaskBudget(max_model_calls=1, max_tool_calls=1, max_context_tokens=1000,
                                       timeout_seconds=30))


def test_a_finished_task_is_written_to_the_shared_memory(memory):
    sup = _supervisor()
    try:
        sup.submit(_plan("p1", "t1"))
        sup.wait("p1", timeout=10)
        record = neural.recall_task("t1")
        assert record and record["status"] == "completed" and record["role"] == "developer"
        assert any(r["task_id"] == "t1" for r in neural.recall_recent(5))
    finally:
        sup.shutdown()


def test_a_task_holds_the_one_slice_and_gives_it_back(memory):
    sup = _supervisor()
    try:
        sup.submit(_plan("p2", "t2"))
        sup.wait("p2", timeout=10)
        assert slices.busy() is None            # released when the task ended
    finally:
        sup.shutdown()


def test_a_held_slice_makes_the_next_task_wait_not_fail(memory):
    holder = slices.acquire("video:frame-0")
    sup = _supervisor()
    try:
        sup.submit(_plan("p3", "t3"))
        time.sleep(0.4)
        assert sup.store.tasks["t3"]["status"] == "queued"
        assert "holds the slice" in (sup.describe("t3").get("waiting") or "")
        slices.release(holder)
        sup.wait("p3", timeout=5)
        assert sup.store.tasks["t3"]["status"] == "completed"
    finally:
        sup.shutdown()


def test_the_shared_memory_cannot_break_a_task(memory):
    class _Broken:
        def put(self, *a, **k):
            raise OSError("disk full")

        def get(self, *a, **k):
            raise OSError("disk full")

    neural._STORE["store"] = _Broken()
    assert neural.remember_task(AgentTask("t9", "x", AgentRole.DEVELOPER), "completed") is False
    assert neural.recall_task("t9") is None
    assert neural.recall_recent(3) == []


def test_context_refs_point_at_what_the_store_already_knows(memory):
    memory.put("recipe:metal_material", "{}", tags=("recipe",), author="t")
    refs = neural.context_refs("build a metal material")
    assert any("recipe:metal_material" in r.identifier for r in refs)


def test_agents_of_one_team_share_the_slice(memory):
    """Two tasks run side by side, and the slice stays taken until the last one ends."""
    import threading
    from kaiyou.agent_runtime import AgentResult, TaskOutcome
    both, go = threading.Barrier(2), threading.Event()
    held = []

    class Exec:
        def execute(self, task, context):
            both.wait(5)
            if task.task_id == "b":
                go.wait(5)
            held.append(slices.busy())
            return AgentResult(task.task_id, TaskOutcome.COMPLETED, "done")

    sup = AgentSupervisor(Exec(), pool=None, gateway=ReadOnlyGateway(None), max_parallel=2,
                          store=TaskStore(str(_tmp("agent_tasks.json"))), busy_check=lambda: None)
    budget = TaskBudget(max_model_calls=1, max_tool_calls=1, max_context_tokens=1000, timeout_seconds=30,
                        max_parallel_agents=2)
    try:
        tasks = tuple(AgentTask(t, "look", AgentRole.DEVELOPER, permitted_capabilities=frozenset()) for t in "ab")
        sup.submit(AgentPlan("team", "two tasks", tasks, budget=budget))
        deadline = time.time() + 5
        while sup.store.tasks["a"]["status"] != "completed" and time.time() < deadline:
            time.sleep(0.01)
        assert slices.busy()                    # one is still working
        go.set()
        sup.wait("team", timeout=5)
        assert all(held) and len(held) == 2 and slices.busy() is None
    finally:
        go.set()
        sup.shutdown()
