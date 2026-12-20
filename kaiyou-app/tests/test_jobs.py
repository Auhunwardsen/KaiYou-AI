"""Job queue: priority, pause, resume, cancel, polite waiting, restart persistence, /jobs, and the wiring of /image,
/makevideo and /model3d through it. Threads and events stand in for the heavy work."""
import json
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaiyou import genclient, jobs  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


def make_queue(tmp_path, busy=None):
    return jobs.JobQueue(path=str(tmp_path / "jobs.json"), busy_fn=busy or (lambda: None), poll=0.01, polite_poll=0.01)


class Runner:
    """Starts jobs in threads, in a fixed order, and records what ran."""

    def __init__(self, q):
        self.q, self.order, self.out, self.threads = q, [], {}, []

    def start(self, name, factory=None, **kw):
        before = len(self.q.jobs)

        def work():
            self.order.append(name)
            return iter([f"{name} ran\n"])

        def target():
            self.out[name] = list(self.q.submit_run("image", name, "/image " + name, factory or work, **kw))
        t = threading.Thread(target=target, daemon=True)
        t.start()
        self.threads.append(t)
        deadline = time.time() + 5
        while len(self.q.jobs) == before and time.time() < deadline:
            time.sleep(0.005)
        return max(self.q.jobs)

    def join(self):
        for t in self.threads:
            t.join(10)
            assert not t.is_alive()


def blocker(runner, name="A"):
    gate, started = threading.Event(), threading.Event()

    def work():
        runner.order.append(name)
        started.set()
        gate.wait(10)
        return iter([f"{name} ran\n"])
    return work, gate, started


def test_runs_one_job_and_lists_it(home):
    q = make_queue(home)
    r = Runner(q)
    r.start("A")
    r.join()
    assert r.out["A"] == ["A ran\n"] and q.get(1).state == "done" and q.running is None


def test_priority_then_first_come(home):
    q = make_queue(home)
    r = Runner(q)
    work, gate, started = blocker(r)
    r.start("A", work)
    assert started.wait(5)
    r.start("B")
    r.start("C", priority="high")
    r.start("D", priority="low")
    r.start("E")
    assert [q.get(i).state for i in (2, 3, 4, 5)] == ["queued"] * 4
    gate.set()
    r.join()
    assert r.order == ["A", "C", "B", "E", "D"]
    assert any("Queued as job" in s for s in r.out["B"])


def test_change_priority_while_queued(home):
    q = make_queue(home)
    r = Runner(q)
    work, gate, started = blocker(r)
    r.start("A", work)
    started.wait(5)
    r.start("B")
    c = r.start("C")
    q.set_priority(c, "high")
    gate.set()
    r.join()
    assert r.order == ["A", "C", "B"]


def test_pause_and_resume_a_queued_job(home):
    q = make_queue(home)
    r = Runner(q)
    work, gate, started = blocker(r)
    r.start("A", work)
    started.wait(5)
    b = r.start("B")
    r.start("C")
    assert q.pause(b).paused and q.get(b).shown_state == "paused"
    gate.set()
    deadline = time.time() + 5
    while "C" not in r.order and time.time() < deadline:
        time.sleep(0.01)
    time.sleep(0.1)
    assert r.order == ["A", "C"] and q.get(b).state == "queued"      # B waited out its turn
    q.resume(b)
    r.join()
    assert r.order == ["A", "C", "B"]


def test_pause_a_running_job_stops_at_the_next_step(home):
    q = make_queue(home)
    got, step = [], threading.Semaphore(0)

    def work():
        for i in range(4):
            time.sleep(0.25)
            yield f"step {i + 1}/4\n"

    def consume():
        for piece in q.submit_run("video", "v", "/makevideo v", work):
            got.append(piece)
            step.release()
    t = threading.Thread(target=consume, daemon=True)
    t.start()
    step.acquire(timeout=5)
    q.pause(1)
    time.sleep(0.6)
    paused_at = len(got)
    time.sleep(0.2)
    assert len(got) == paused_at < 4 and q.get(1).shown_state == "paused"
    q.resume(1)
    t.join(5)
    assert len(got) == 4 and q.get(1).state == "done"
    assert q.get(1).percent == 100


def test_cancel_queued_and_running(home):
    q = make_queue(home)
    r = Runner(q)
    seen = {}

    def long_job():
        r.order.append("A")
        for i in range(500):
            seen["cancel_flag"] = q.cancel_requested()
            if seen["cancel_flag"]:
                return
            time.sleep(0.01)
            yield "."
    r.start("A", long_job)
    time.sleep(0.1)
    b = r.start("B")
    assert q.cancel_job(b).state == "cancelled"
    assert q.cancel_job(1).cancel
    r.join()
    assert q.get(1).state == "cancelled" and q.get(b).state == "cancelled" and "B" not in r.order
    assert any("cancelled" in s for s in r.out["A"]) and q.running is None
    r2 = Runner(q)
    r2.start("C")           # the queue is free again
    r2.join()
    assert r2.order == ["C"]


def test_cancel_stops_the_worker_through_the_queue(home, monkeypatch):
    """/jobs cancel on a running generation ends the worker request; the next job gets a fresh worker."""
    monkeypatch.setenv("KAIYOU_GEN_WORKER", "process")
    q = make_queue(home)
    monkeypatch.setitem(jobs._Q, "q", q)
    monkeypatch.setitem(jobs._Q, "home", str(home))
    c = genclient.WorkerClient(module="fake_genworker", extra_paths=[HERE], hang_seconds=30, start_timeout=60)
    try:
        def work():
            try:
                c.request("slow", {})
            except genclient.JobCancelled as e:
                yield str(e)
        out = []
        t = threading.Thread(target=lambda: out.extend(q.submit_run("image", "x", "/image x", work)), daemon=True)
        t.start()
        deadline = time.time() + 20
        while c.last_message == "" and time.time() < deadline:
            time.sleep(0.05)
        assert q.get(1).state == "running" and q.get(1).progress.startswith("step ")   # worker progress shows in /jobs
        q.cancel_job(1)
        t.join(20)
        assert not t.is_alive() and q.get(1).state == "cancelled" and any("Cancelled" in s for s in out)
        assert c.request("echo", {})["text"] == ""
    finally:
        c.stop()


def test_polite_wait_and_now(home):
    states = iter(["fl64.exe is open (protecting your audio)"] * 3)
    q = make_queue(home, busy=lambda: next(states, None))
    r = Runner(q)
    r.start("A")
    r.join()
    assert any("waiting: fl64.exe" in s for s in r.out["A"]) and r.order == ["A"]
    q2 = make_queue(home, busy=lambda: "a game is running")
    r2 = Runner(q2)
    r2.start("B", polite=False)     # --now / polite off
    r2.join()
    assert r2.order == ["B"] and not any("waiting" in s for s in r2.out["B"])


def test_polite_gives_up_after_the_limit(home):
    q = make_queue(home, busy=lambda: "the PC is on battery")
    q.polite_max_wait = 0.05
    r = Runner(q)
    r.start("A")
    r.join()
    assert r.order == [] and q.get(1).state == "failed" and "stayed busy" in r.out["A"][-1]


def test_closing_after_timeout_keeps_failure(home):
    q = make_queue(home, busy=lambda: "a game is running")
    q.polite_max_wait = 0
    job = q.submit_run("image", "a", "/image a", lambda: "ran")
    assert "waiting" in next(job)
    assert "stayed busy" in next(job)
    job.close()
    assert q.get(1).state == "failed"
    assert make_queue(home).get(1).note == "the PC stayed busy"


def test_cancel_while_waiting_for_polite(home):
    q = make_queue(home, busy=lambda: "a game is running")
    r = Runner(q)
    r.start("A")
    time.sleep(0.2)
    assert q.get(1).state == "waiting"
    q.cancel_job(1)
    r.join()
    assert q.get(1).state == "cancelled" and r.order == []


def test_failed_job_frees_the_queue(home):
    q = make_queue(home)

    def boom():
        raise RuntimeError("disk full")
        yield
    with pytest.raises(RuntimeError):
        list(q.submit_run("3d", "x", "/model3d x", boom))
    assert q.get(1).state == "failed" and "disk full" in q.get(1).note and q.running is None
    assert list(q.submit_run("3d", "y", "/model3d y", lambda: "text")) == ["text"]


def test_dict_and_string_results_are_accepted(home):
    q = make_queue(home)
    assert list(q.submit_run("image", "a", "/image a", lambda: {"text": "hello"})) == ["hello"]


def test_closing_the_generator_does_not_block_others(home):
    q = make_queue(home)
    g = q.submit_run("image", "a", "/image a", lambda: iter(["1", "2", "3"]))
    assert next(g) == "1"
    g.close()
    assert q.running is None and q.get(1).state in ("cancelled", "done")
    assert list(q.submit_run("image", "b", "/image b", lambda: iter(["ok"]))) == ["ok"]


def test_restart_lists_unfinished_jobs_as_not_run(home):
    q = make_queue(home)
    r = Runner(q)
    work, gate, started = blocker(r)
    r.start("A", work)
    started.wait(5)
    r.start("B")
    time.sleep(0.2)
    data = json.load(open(home / "jobs.json"))
    assert [j["state"] for j in data["jobs"]] == ["running", "queued"]
    q2 = make_queue(home)           # KaiYou restarted
    assert [(j.id, j.state) for j in q2.listing()] == [(1, "not run"), (2, "not run")]
    assert "closed while this was running" in q2.get(1).note and "closed before this ran" in q2.get(2).note
    text = jobs.table(q2)
    assert "not run" in text and "`/image B`" in text and "type the command again" in text
    assert q2._next == 3            # ids never repeat
    gate.set()
    r.join()


def test_finished_jobs_are_trimmed_and_cleared(home):
    q = make_queue(home)
    for i in range(jobs.KEEP + 5):
        list(q.submit_run("image", str(i), "/image", lambda: iter(["x"])))
    assert len(q.jobs) == jobs.KEEP
    assert q.clear() == jobs.KEEP and not q.jobs


@pytest.mark.parametrize("data", [[], {"jobs": None}, {"jobs": 1}])
def test_invalid_queue_container_can_start_new_work(home, data):
    (home / "jobs.json").write_text(json.dumps(data), encoding="utf-8")
    queue = make_queue(home)
    assert not queue.listing()
    assert list(queue.submit_run("image", "a", "/image a", lambda: "ran")) == ["ran"]


def test_deeply_nested_queue_does_not_prevent_starting(home):
    depth = sys.getrecursionlimit() + 10
    (home / "jobs.json").write_text("[" * depth + "0" + "]" * depth, encoding="utf-8")
    assert not make_queue(home).listing()


def test_queue_recovers_valid_rows_and_persists_priority(home):
    (home / "jobs.json").write_text(json.dumps({"next_id": None, "jobs": [
        None, {"id": 3, "title": None}, {"id": 10, "title": "Saved", "state": "done"},
    ]}), encoding="utf-8")
    queue = make_queue(home)
    assert [j.id for j in queue.listing()] == [10]
    assert "Saved" in jobs.table(queue)
    queue.set_priority(10, "high")
    restarted = make_queue(home)
    assert restarted.get(10).priority == jobs.PRIORITIES["high"]
    assert list(restarted.submit_run("image", "a", "/image a", lambda: "ran")) == ["ran"]
    assert [j.id for j in restarted.listing()] == [10, 11]


def test_queue_writes_to_the_profile_it_opened(home, monkeypatch):
    queue = jobs.get_queue()
    elsewhere = home / "other"
    monkeypatch.setenv("KAIYOU_HOME", str(elsewhere))
    assert list(queue.submit_run("image", "a", "/image a", lambda: "ran", polite=False)) == ["ran"]
    assert (home / "data" / "jobs.json").is_file()
    assert not (elsewhere / "data" / "jobs.json").exists()


# ---------------------------------------------------------------- /jobs command
def test_jobs_command(home):
    q = jobs.get_queue()
    assert "No jobs yet" in jobs.run("jobs", "")["text"]
    list(q.submit_run("video", "a clip", "/makevideo a", lambda: iter(["x"])))
    t = jobs.run("jobs", "")["text"]
    assert "| 1 | video | done |" in t and "/jobs pause|resume|cancel" in t
    assert "No active job 1" in jobs.run("jobs", "cancel 1")["text"]
    assert "Usage" in jobs.run("jobs", "pause")["text"] and "Usage" in jobs.run("jobs", "cancel x")["text"]
    assert "Usage" in jobs.run("jobs", "cancel ²")["text"]
    assert "high, normal or low" in jobs.run("jobs", "priority 1 urgent")["text"]
    assert "now high" in jobs.run("jobs", "priority 1 high")["text"]
    assert "Cleared 1" in jobs.run("jobs", "clear")["text"]
    gate = threading.Event()

    def work():
        gate.wait(5)
        return iter(["x"])
    t = threading.Thread(target=lambda: list(q.submit_run("image", "p", "/image p", work)), daemon=True)
    t.start()
    time.sleep(0.2)
    assert "paused and stops at its next step" in jobs.run("jobs", "pause 2")["text"]
    assert "| paused |" in jobs.run("jobs", "")["text"]
    assert "continues" in jobs.run("jobs", "resume 2")["text"]
    assert "being cancelled" in jobs.run("jobs", "cancel 2")["text"]
    gate.set()
    t.join(5)


def test_jobs_is_a_registered_command():
    from kaiyou import commands
    assert "kaiyou.jobs" in commands.BUILTIN_MODULES
    assert "jobs" in jobs.COMMANDS and jobs.COMMANDS["jobs"]["group"] == "Create"


# ---------------------------------------------------------------- the three commands go through the queue
def test_image_video_and_3d_commands_use_the_queue(home, monkeypatch):
    from kaiyou import create, hwprofile, model3d, videogen
    prof = {"polite": True, "name": "cpu", "backend": "cpu"}
    monkeypatch.setattr(create, "current_profile", lambda: prof)
    monkeypatch.setattr(create, "missing_deps", lambda kind, p: [])
    monkeypatch.setattr(create, "plan_image", lambda p, o: {})
    monkeypatch.setattr(create, "draft_then_refine", lambda *a, **k: iter(["drawing\n", {"ok": True}]))
    monkeypatch.setattr(create, "busy_reason", lambda: None)
    out = list(create.run("image", "a red fox"))
    assert "drawing\n" in out
    monkeypatch.setattr(videogen, "generate_video", lambda *a, **k: {"ok": True, "text": "Video ready"})
    assert any("Video ready" in s for s in list(videogen.run("makevideo", "a.png")))
    monkeypatch.setattr(model3d, "generate", lambda d, **k: {"ok": True, "text": "Model built."})
    assert any("Model built." in s for s in list(model3d.run("model3d", "a tree")))
    rows = jobs.get_queue().listing()
    assert [(j.kind, j.state) for j in rows] == [("image", "done"), ("video", "done"), ("3d", "done")]
    assert rows[0].cmd == "/image a red fox" and rows[1].cmd.startswith("/makevideo")


def test_now_flag_skips_the_polite_gate(home, monkeypatch):
    from kaiyou import create
    monkeypatch.setattr(create, "current_profile", lambda: {"polite": True, "name": "cpu"})
    monkeypatch.setattr(create, "missing_deps", lambda kind, p: [])
    monkeypatch.setattr(create, "plan_image", lambda p, o: {})
    monkeypatch.setattr(create, "draft_then_refine", lambda *a, **k: iter(["ok\n"]))
    monkeypatch.setattr(create, "busy_reason", lambda: "a game is running")
    jobs.get_queue().polite_max_wait = 0.02
    jobs.get_queue().polite_poll = 0.01
    assert "ok\n" in list(create.run("image", "a fox --now"))
    out = list(create.run("image", "a fox"))
    assert "ok\n" not in out and any("stayed busy" in s for s in out)


def test_real_job_leases_a_hardware_layer_slice(home):
    """The imaginary-hardware layer is attached to real jobs: a run job leases a slice, records the route in the
    shared store, and gives the slice back when it finishes."""
    from kaiyou import hardware_layer, hexstore
    q = make_queue(home)
    r = Runner(q)
    r.start("A")
    r.join()
    assert q.get(1).state == "done"
    routes = hardware_layer.recent_routes(store=hexstore.shared_store(), limit=8)
    statuses = [row.get("status") for row in routes]
    assert "held" in statuses and "released" in statuses, routes
    assert any(row.get("device", {}).get("cores", 0) >= 1 for row in routes)
    assert "slice:" in (q.get(1).note or "")
