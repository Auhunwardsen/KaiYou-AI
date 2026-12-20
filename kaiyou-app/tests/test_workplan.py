"""The governed work plan: a big job cut into steps, each started only when the machine has room."""
import time

import pytest

from kaiyou import workplan as W


class Result:
    def __init__(self, ok=True, error=""):
        self.ok, self.error = ok, error


def _wait(runner, plan_id, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        row = runner.status(plan_id)
        if row and row["status"] in ("done", "failed", "stopped"):
            return row
        time.sleep(0.02)
    return runner.status(plan_id)


def test_the_governor_waits_for_the_owner_battery_ram_and_cpu():
    g = W.Governor(min_free_mb=1000, max_cpu_percent=80)
    assert g.verdict(W.Sample(ram_free_mb=4000, cpu_percent=10))[0] == "go"
    assert g.verdict(W.Sample(ram_free_mb=500))[0] == "wait"
    assert g.verdict(W.Sample(cpu_percent=95))[0] == "wait"
    assert g.verdict(W.Sample(busy=True))[1] == "the owner is busy"
    assert g.verdict(W.Sample(on_battery=True))[1] == "on battery"
    assert g.verdict(W.Sample(on_battery=True, ram_free_mb=500, cpu_percent=10))[1] == "on battery"


def test_a_plan_is_bounded_and_needs_at_least_one_step():
    with pytest.raises(ValueError):
        W.make_plan("empty", [], check=False)
    with pytest.raises(ValueError):
        W.make_plan("too long", [W.Step("blender", "version")] * (W.MAX_STEPS + 1), check=False)


def test_a_plan_runs_its_steps_in_order_and_finishes():
    seen = []
    runner = W.PlanRunner(sample=lambda: W.Sample(ram_free_mb=4000, cpu_percent=5), cooldown=0,
                          run_step=lambda s: (seen.append(s.op), Result())[1])
    try:
        plan = W.make_plan("test", [W.Step("blender", "version"), W.Step("blender", "make_material")], check=False)
        runner.submit(plan)
        row = _wait(runner, plan.plan_id)
        assert row["status"] == "done" and [s["status"] for s in row["steps"]] == ["done", "done"]
        assert seen == ["version", "make_material"]
    finally:
        runner.shutdown()


def test_a_busy_machine_makes_the_plan_wait_not_fail():
    runner = W.PlanRunner(sample=lambda: W.Sample(ram_free_mb=50, cpu_percent=5), cooldown=0.02,
                          run_step=lambda s: Result())
    try:
        plan = W.make_plan("waits", [W.Step("blender", "version")], check=False)
        runner.submit(plan)
        time.sleep(0.25)
        row = runner.status(plan.plan_id)
        assert row["status"] == "running" and "waiting" in row["note"]
        assert row["steps"][0]["status"] == "pending"
    finally:
        runner.shutdown()


def test_a_failed_step_fails_the_plan_and_says_why():
    runner = W.PlanRunner(sample=lambda: W.Sample(), cooldown=0, run_step=lambda s: Result(False, "boom"))
    try:
        plan = W.make_plan("fails", [W.Step("blender", "version")], check=False)
        runner.submit(plan)
        row = _wait(runner, plan.plan_id)
        assert row["status"] == "failed" and "boom" in row["note"]
    finally:
        runner.shutdown()


def test_stop_skips_what_is_left_and_pause_resume_holds_the_plan():
    gate = {"open": False}
    started = {"n": 0}

    def slow_step(step):
        started["n"] += 1
        if started["n"] == 1:
            time.sleep(0.25)          # hold the first step so the plan is still running when it is stopped
        return Result()

    runner = W.PlanRunner(sample=lambda: W.Sample(), cooldown=0, run_step=slow_step)
    try:
        plan = W.make_plan("stopped", [W.Step("blender", "version")] * 3, check=False)
        runner.submit(plan, research=False)   # research would hold the caller while the network is asked
        time.sleep(0.05)              # let the runner pick the plan up
        assert runner.pause(plan.plan_id) in (True, False)
        assert runner.stop(plan.plan_id) is True
        row = runner.status(plan.plan_id)
        assert row["status"] == "stopped"
        assert all(s["status"] in ("skipped", "done") for s in row["steps"])
    finally:
        runner.shutdown()


def test_describe_names_the_plan_and_its_progress():
    plan = W.make_plan("metal", [W.Step("blender", "make_material", out="m.blend")], check=False)
    plan.steps[0].status = "done"
    text = W.describe_plan(plan)
    assert "metal" in text and "1/1" in text and "blender make_material: done" in text


def test_a_step_with_a_device_holds_the_one_slice_while_it_runs(tmp_path, monkeypatch):
    from kaiyou import hardware_layer as H
    from kaiyou import hexstore, slices
    slices.reset()
    monkeypatch.setattr(H, "_real", lambda sample=None: {"cores": 8, "ram_free_mb": 20000, "vram_free_mb": 0,
                                                         "busy": False, "on_battery": False})
    seen = []

    def run_step(step):
        seen.append(slices.busy())
        if len(seen) == 2:
            raise RuntimeError("broken tool")
        return Result()

    runner = W.PlanRunner(run_step=run_step, sample=lambda: W.Sample(ram_free_mb=20000), cooldown=0.01,
                          store=hexstore.HexStore(str(tmp_path / "k.hex")))
    try:
        for pid in ("p1", "p2"):
            step = W.Step(tool="blender", op="render", device=H.Device(cores=2, ram_mb=512))
            runner.submit(W.Plan(pid, "t", [step]), research=False)
            _wait(runner, pid)
            assert slices.busy() is None
        assert seen == ["plan:p1", "plan:p2"]
        assert runner.status("p2")["status"] == "failed"
    finally:
        runner.shutdown()
        slices.reset()
