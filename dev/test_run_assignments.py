import json
import os
import re
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run_assignments as r  # noqa: E402


def event(tool, status="completed", **args):
    return {"type": "tool_use", "part": {"tool": tool, "state": {"status": status, "input": args}}}


def test_step_words():
    assert r.step_words(event("read", path="kaiyou-app/kaiyou/skins.py")) == ("Reading skins.py", False)
    assert r.step_words(event("edit", "error", path="a/b.py")) == ("Editing b.py", True)
    assert r.step_words(event("mystery")) is None
    assert r.step_words({"type": "text"}) is None


def test_assignments_are_well_formed():
    with open(os.path.join(HERE, "assignments.json"), encoding="utf-8") as f:
        tasks = json.load(f)["tasks"]
    assert len({t["id"] for t in tasks}) == len(tasks)
    for t in tasks:
        assert t["prompt"] and t["tests"] and t["check"]
        for name in t["files"]:
            assert re.match(r"kaiyou-app/(kaiyou|tests)/\w+\.py$", name), name
        compile("\n".join(t["check"]), t["id"], "exec")


def test_settings_stay_local():
    with open(os.path.join(HERE, "opencode", "opencode.jsonc"), encoding="utf-8") as f:
        cfg = json.loads(re.sub(r"^\s*//.*$", "", f.read(), flags=re.M))
    use = [p for p in cfg["policies"] if p["action"] == "provider.use"]
    assert [(p["resource"], p["effect"]) for p in use] == [("*", "deny"), ("ollama", "allow")]
    assert cfg["permissions"][0] == {"action": "*", "resource": "*", "effect": "deny"}
    rules = cfg["permissions"] + [p for a in cfg["agents"].values() for p in a.get("permissions", [])]
    assert not [p for p in rules if p["action"] in ("shell", "webfetch", "websearch") and p["effect"] != "deny"]


def test_only_the_lead_starts_helpers():
    with open(os.path.join(HERE, "opencode", "opencode.jsonc"), encoding="utf-8") as f:
        agents = json.loads(re.sub(r"^\s*//.*$", "", f.read(), flags=re.M))["agents"]
    for name, agent in agents.items():
        allowed = {p["resource"] for p in agent.get("permissions", []) if p["action"] == "subagent"}
        assert allowed == ({"finder", "coder", "tester", "checker"} if name == "lead" else set())
    assert (r.load_guard.NORMAL, r.load_guard.REDUCED) == (16, 10)


def test_removed_test_lines():
    app = "diff --git a/kaiyou-app/kaiyou/a.py b/kaiyou-app/kaiyou/a.py\n--- a/x\n+++ b/x\n-old\n+new\n"
    test = "diff --git a/kaiyou-app/tests/t.py b/kaiyou-app/tests/t.py\n--- a/x\n+++ b/x\n-    assert 1\n-\n+    pass\n"
    assert r.removed_test_lines(app) == []
    assert r.removed_test_lines(app + test) == ["    assert 1"]


def test_may_change():
    assert r.may_change({"files": ["kaiyou-app/kaiyou/a.py"]}, "kaiyou-app/kaiyou/a.py")
    assert not r.may_change({"files": ["kaiyou-app/kaiyou/a.py"]}, "kaiyou-app/kaiyou/b.py")
    free = {"files": []}
    assert r.may_change(free, "kaiyou-app/kaiyou/b.py") and r.may_change(free, "kaiyou-app/tests/test_b.py")
    for name in ("kaiyou-app/kaiyou/engines/hexbin.py", "package.py", "kaiyou-app/tests/conftest.txt", "AGENTS.md"):
        assert not r.may_change(free, name)


def test_manager_picks_only_listed_items(tmp_path, monkeypatch):
    monkeypatch.setattr(r.worker_status, "FOLDER", str(tmp_path))
    monkeypatch.setattr(r.handoff, "small_todo", lambda: ["first", "second", "third"])
    monkeypatch.setattr(r, "ask", lambda *a: a[-1].append("I choose 3, 99, 3 and 1."))
    r.pick_tasks("tree", None)
    assert [t["prompt"] for t in r.worker_status.read(r.work_log.MINE, [])] == ["third", "first"]
    r.pick_tasks("tree", None)  # 1 is now "second": what was picked before is not offered again
    assert [t["prompt"] for t in r.worker_status.read(r.work_log.MINE, [])] == ["third", "first", "second"]


@pytest.fixture
def tree(tmp_path, monkeypatch):
    """A small repository on the right branch; agents, records and the handoff are stubbed."""
    folder = tmp_path / "tree"
    (folder / "kaiyou-app" / "kaiyou").mkdir(parents=True)
    (folder / "kaiyou-app" / "kaiyou" / "a.py").write_text("x = 1\n")
    for args in (["init", "-q", "-b", "local-model"], ["config", "user.email", "t@example.invalid"],
                 ["config", "user.name", "T"], ["add", "-A"], ["commit", "-q", "-m", "start"]):
        subprocess.run(["git", "-C", str(folder), *args], check=True, capture_output=True)
    monkeypatch.setattr(r.worker_status, "FOLDER", str(tmp_path / "w"))
    monkeypatch.setattr(r.work_log, "PATH", str(tmp_path / "LOG.md"))
    monkeypatch.setattr(r.handoff, "save", lambda: None)
    for name in ("review", "describe"):
        monkeypatch.setattr(r, name, lambda *a, name=name: (name, None))
    monkeypatch.setattr(r, "sum_up", lambda *a: None)
    monkeypatch.setattr(r.work_log, "tasks", lambda: [{"id": i, "title": i, "prompt": i, "files": []} for i in ("one", "two")])
    return folder


def outcome(tree, monkeypatch, state, after=None):
    def work(folder, task, run, where):
        (tree / "kaiyou-app" / "kaiyou" / "a.py").write_text(f"x = '{task['id']}'\n")
        if after:
            after(task)
        return state, "result", ""
    monkeypatch.setattr(r, "work", work)
    r.run_all(str(tree), None, False)
    return r.worker_status.read("assignments.json", {})


def test_pass_is_committed_and_failure_is_undone_but_kept(tree, monkeypatch):
    done = outcome(tree, monkeypatch, "ready")
    assert [done[i]["state"] for i in ("one", "two")] == ["ready", "ready"] and done["one"]["commit"]
    assert "two" in (tree / "kaiyou-app" / "kaiyou" / "a.py").read_text() and done["two"]["opinion"] == "review"
    r.worker_status.write("assignments.json", {})
    done = outcome(tree, monkeypatch, "failed", lambda t: (tree / "kaiyou-app" / "mine.txt").write_text("owner"))
    assert r.changed(str(tree)) == [] and done["one"]["note"] == "describe"
    with open(os.path.join(r.worker_status.FOLDER, done["one"]["diff"]), encoding="utf-8") as f:
        assert "owner" in f.read()


def test_stop_between_tasks_is_kept(tree, monkeypatch):
    done = outcome(tree, monkeypatch, "ready", lambda t: r.worker_status.request_stop())
    assert list(done) == ["one"]


@pytest.mark.parametrize("error", [KeyboardInterrupt, ValueError])
def test_crash_undoes_and_records_without_starting_agents(tree, monkeypatch, error):
    monkeypatch.setattr(r, "describe", lambda *a: pytest.fail("started an agent"))

    def crash(task):
        raise error
    with pytest.raises(error):
        outcome(tree, monkeypatch, "ready", crash)
    assert r.changed(str(tree)) == []
    assert r.worker_status.read("assignments.json", {})["one"]["state"] == "failed"


def test_agent_is_killed_after_an_error(tmp_path, monkeypatch):
    started = []
    real = subprocess.Popen

    def popen(args, **kw):
        started.append(real([sys.executable, "-c", "import time; time.sleep(60)"], **kw))
        return started[-1]

    class Run:
        data, helpers = {"steps": []}, 0

        def beat(self):
            raise KeyboardInterrupt
    monkeypatch.setattr(r, "opencode", lambda: "opencode")
    monkeypatch.setattr(r.subprocess, "Popen", popen)
    with pytest.raises(KeyboardInterrupt):
        r.ask(str(tmp_path), "x", Run(), "1", 1)
    assert started[0].wait(10) is not None


def test_only_one_runner(tmp_path):
    with r.worker_status.locked("run", 0, str(tmp_path)):
        with pytest.raises(TimeoutError):
            with r.worker_status.locked("run", 0, str(tmp_path)):
                pass
    with r.worker_status.locked("run", 0, str(tmp_path)):
        pass


def test_high_load_lowers_the_limit():
    now, load = [0], {"processor": 99, "memory": 50}
    guard = r.load_guard.Guard(lambda: dict(load), lambda: now[0])

    def after(checks):
        for _ in range(checks):
            now[0] += r.load_guard.EVERY
            guard.check()
        return guard.limit
    assert after(2) == 16
    load["processor"] = 20
    assert after(1) == 16  # a short peak does not count
    load["memory"] = 95
    assert after(2) == 16 and after(1) == 10 and "memory 95%" in guard.why
    load["memory"] = 10
    assert after(5) == 10  # stays low until the run ends
