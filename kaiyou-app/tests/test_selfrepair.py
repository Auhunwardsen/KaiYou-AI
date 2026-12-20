import json
import os
import time
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kaiyou import commands, journal, selfrepair

BUGGY = "def half(x):\n    return x * 2\n"
TEST = "from kaiyou.mathx import half\n\n\ndef test_half():\n    assert half(8) == 4\n"


class Cfg(dict):
    def get(self, key, default=None):
        return super().get(key, default)

    def update(self, part):
        dict.update(self, part)


class FakeLLM:
    def __init__(self, replies):
        self.replies = list(replies)
        self.prompts = []

    def chat(self, messages, **kw):
        self.prompts.append(messages[-1]["content"])
        return json.dumps(self.replies.pop(0) if self.replies else {"summary": "", "edits": []})

    def is_up(self, max_age=0):
        return True


@pytest.fixture
def app(tmp_path, monkeypatch):
    home, root = tmp_path / "home", tmp_path / "app"
    (home / "data").mkdir(parents=True)
    (root / "kaiyou").mkdir(parents=True)
    (root / "tests").mkdir()
    (root / "kaiyou" / "__init__.py").write_text("", encoding="utf-8")
    (root / "kaiyou" / "mathx.py").write_text(BUGGY, encoding="utf-8")
    (root / "tests" / "test_mathx.py").write_text(TEST, encoding="utf-8")
    monkeypatch.setenv("KAIYOU_HOME", str(home))
    monkeypatch.setattr(selfrepair, "APP_ROOT", str(root))
    monkeypatch.setattr(selfrepair, "_user_busy", lambda: None)  # the real check reads this PC's foreground window
    log = (f"2026-12-18 10:00:00,000 ERROR MainThread: command failed\nTraceback (most recent call last):\n"
           f'  File "{root / "kaiyou" / "mathx.py"}", line 2, in half\nAssertionError: half(8) gave 16\n')
    (home / "data" / "kaiyou.log").write_text(log, encoding="utf-8")
    return root


def ctx_with(llm):
    return SimpleNamespace(llm=llm, brain=Mock(), store=Mock(), cfg=Cfg(self_repair=True))


FIX = {"summary": "half divides by two", "edits": [{"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "return x / 2"}]}


def test_collect_errors_dedupes_and_skips_protected(app):
    errs = selfrepair.collect_errors()
    assert len(errs) == 1 and errs[0]["signature"] == "AssertionError at kaiyou/mathx.py:half"
    assert selfrepair._rel("C:/x/kaiyou/engines/blackhole/core.py") is None
    assert selfrepair._rel("C:/x/kaiyou/journal.py") is None
    assert selfrepair._rel("C:/x/kaiyou/hexstore.py") is None      # the shared knowledge file is protected
    assert selfrepair._rel("C:/x/kaiyou/approvals.py") is None     # and so are the owner's approvals
    data = selfrepair.load_index()
    data["seen"].append(errs[0]["signature"])
    selfrepair.save_index(data)
    assert selfrepair.collect_errors() == []


def test_apply_edits_guards(app, tmp_path):
    stage = selfrepair.make_stage("t1")
    changed, problems = selfrepair.apply_edits(stage, [
        {"file": "kaiyou/journal.py", "old": "", "new": "x = 1"},
        {"file": "../evil.py", "old": "", "new": "x = 1"},
        {"file": "kaiyou/mathx.py", "old": "missing", "new": "x"},
        {"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "return ("},
        {"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "import subprocess\n    subprocess.run('x')\n    return x"},
    ])
    assert changed == [] and len(problems) == 5
    assert (app / "kaiyou" / "mathx.py").read_text(encoding="utf-8") == BUGGY  # main app untouched


def test_stage_hard_links_and_edit_never_touches_the_real_app(app):
    """Unchanged files in a testing copy share bytes with the app; editing one must replace the link, not write
    through it into the real app before the owner approves."""
    stage = selfrepair.make_stage("t-link")
    staged = os.path.join(stage, "kaiyou", "mathx.py")
    real = os.path.join(str(app), "kaiyou", "mathx.py")
    if os.stat(staged).st_ino == os.stat(real).st_ino:
        assert os.path.samefile(staged, real)
    changed, problems = selfrepair.apply_edits(stage, [
        {"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "return x / 2"},
    ])
    assert changed == ["kaiyou/mathx.py"] and problems == []
    assert open(real, encoding="utf-8").read() == BUGGY  # the real app is untouched
    assert "x / 2" in open(staged, encoding="utf-8").read()


def test_repair_cycle_tests_in_testing_version_then_apply_and_revert(app):
    ctx = ctx_with(FakeLLM([FIX]))
    out = selfrepair.run_cycle(ctx)
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "ready", (out, rec)
    assert rec["kind"] == "repair" and rec["files"] == ["kaiyou/mathx.py"]
    assert (app / "kaiyou" / "mathx.py").read_text(encoding="utf-8") == BUGGY  # still untouched before approval
    assert "x / 2" in selfrepair.diff(rec["id"])
    assert "mathx.py:half" in ctx.brain.add_item.call_args.args[1]  # lesson saved either way
    ctx.store.add_alert.assert_called_once()

    ok, msg = selfrepair.apply(rec["id"], validate=lambda: (True, "ok"))
    assert ok, msg
    assert "x / 2" in (app / "kaiyou" / "mathx.py").read_text(encoding="utf-8")
    assert selfrepair.get(rec["id"])["state"] == "applied"
    journal.revert("last")
    assert (app / "kaiyou" / "mathx.py").read_text(encoding="utf-8") == BUGGY


def test_bad_candidate_fails_and_failed_start_rolls_back(app):
    wrong = {"summary": "wrong", "edits": [{"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "return x * 3"}]}
    ctx = ctx_with(FakeLLM([wrong]))
    selfrepair.run_cycle(ctx)
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "failed"
    ok, _ = selfrepair.apply(rec["id"])
    assert not ok

    selfrepair.queue_goal("make half correct")
    ctx2 = ctx_with(FakeLLM([FIX]))
    selfrepair.run_cycle(ctx2)
    rec2 = selfrepair.load_index()["attempts"][-1]
    assert rec2["kind"] == "build" and rec2["state"] == "ready"
    ok, msg = selfrepair.apply(rec2["id"], validate=lambda: (False, "import error"))
    assert not ok and "rolled it back" in msg
    assert (app / "kaiyou" / "mathx.py").read_text(encoding="utf-8") == BUGGY


def test_conflict_when_main_changed(app):
    ctx = ctx_with(FakeLLM([FIX]))
    selfrepair.run_cycle(ctx)
    rec = selfrepair.load_index()["attempts"][-1]
    (app / "kaiyou" / "mathx.py").write_text(BUGGY + "# edited by hand\n", encoding="utf-8")
    ok, msg = selfrepair.apply(rec["id"], validate=lambda: (True, ""))
    assert not ok and "changed in the main app" in msg


def test_judge():
    assert selfrepair.judge({"ok": True, "failed": []}, {"ok": True, "failed": []})[0]
    assert not selfrepair.judge({"ok": True, "failed": []}, {"ok": False, "failed": ["t::a"], "summary": ""})[0]
    assert not selfrepair.judge({"ok": False, "failed": ["t::a"]}, {"ok": False, "failed": ["t::a"], "summary": ""})[0]
    assert selfrepair.judge({"ok": False, "failed": ["t::a", "t::b"]}, {"ok": False, "failed": ["t::b"], "summary": ""})[0]
    assert not selfrepair.judge({"ok": False, "failed": ["t::a"]}, {"ok": False, "failed": ["t::a", "t::b"], "summary": ""})[0]


def test_try_version_uses_own_port_and_no_self_repair(app, monkeypatch):
    ctx = ctx_with(FakeLLM([FIX]))
    selfrepair.run_cycle(ctx)
    rec = selfrepair.load_index()["attempts"][-1]
    popen = Mock()
    monkeypatch.setattr(selfrepair.subprocess, "Popen", popen)
    home = selfrepair.try_version(rec["id"])
    cfg = json.load(open(os.path.join(home, "data", "config.json"), encoding="utf-8"))
    assert cfg["port"] == 8775 and cfg["self_repair"] is False
    assert popen.call_args.kwargs["env"]["KAIYOU_HOME"] == home


def test_commands_registered():
    assert "selfrepair" in commands.REGISTRY and "selfbuild" in commands.REGISTRY


def test_retry_sees_test_failure_and_corrects_itself(app):
    wrong = {"summary": "first try", "edits": [{"file": "kaiyou/mathx.py", "old": "return x * 2", "new": "return x * 3"}]}
    right = {"summary": "divide instead", "edits": [{"file": "kaiyou/mathx.py", "old": "return x * 3", "new": "return x / 2"}]}
    llm = FakeLLM([wrong, right])
    selfrepair.run_cycle(ctx_with(llm))
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "ready" and rec["retries"] == 1
    assert "test_half" in llm.prompts[1] and "return x * 3" in llm.prompts[1]
    assert "x / 2" in selfrepair.diff(rec["id"])


def test_retry_after_import_error_and_rejected_snippet(app):
    first = {"summary": "add triple", "edits": [
        {"file": "tests/test_triple.py", "old": "", "new": "from kaiyou.mathx import triple\n\n\ndef test_triple():\n    assert triple(2) == 6\n"},
        {"file": "kaiyou/mathx.py", "old": "not in the file", "new": "x"}]}
    second = {"summary": "add triple and fix half", "edits": [
        {"file": "kaiyou/mathx.py", "old": "return x * 2\n", "new": "return x / 2\n\n\ndef triple(x):\n    return x * 3\n"}]}
    llm = FakeLLM([first, second])
    selfrepair.queue_goal("add triple")
    selfrepair.run_cycle(ctx_with(llm))
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "ready" and rec["retries"] == 1, rec
    assert "triple" in llm.prompts[1] and "NOT applied" in llm.prompts[1]
    assert sorted(rec["files"]) == ["kaiyou/mathx.py", "tests/test_triple.py"]


def test_judge_unclean_run_without_ids():
    ok, why = selfrepair.judge({"ok": True, "failed": []}, {"ok": False, "failed": [], "summary": "1 error"})
    assert not ok and "did not run cleanly" in why


def test_game_start_stops_attempt_and_requeues_goal(app, monkeypatch):
    calls = {"n": 0}

    def busy():
        calls["n"] += 1
        return "game.exe is fullscreen" if calls["n"] > 1 else None
    monkeypatch.setattr(selfrepair, "_user_busy", busy)
    selfrepair.queue_goal("make half correct")
    ctx = ctx_with(FakeLLM([FIX]))
    selfrepair.run_cycle(ctx)
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "stopped" and "game.exe" in rec["verdict"]
    assert selfrepair.load_index()["goals"] == ["make half correct"]
    ctx.brain._polite_unload.assert_called_once()
    ctx.brain.add_item.assert_not_called()  # no lesson from an interrupted run


def test_run_tests_killed_when_user_busy(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_slow.py").write_text("import time\n\ndef test_slow():\n    time.sleep(60)\n", encoding="utf-8")
    result = selfrepair.run_tests(str(tmp_path), stop_check=lambda: "game.exe is fullscreen")
    assert result["failed"] == ["stopped"] and "game.exe" in result["summary"]


def test_streamed_answer_is_cancelled_when_a_game_starts():
    import threading
    import time as _t
    from kaiyou.llm import Cancelled

    def stream(messages, options=None, format=None, cancel=None):
        assert format == "json"
        for _ in range(200):  # like thinking tokens: no text, but the cancel flag is checked each one
            if cancel.is_set():
                raise Cancelled()
            _t.sleep(0.02)
        yield "{}"
    with pytest.raises(selfrepair._Stopped):
        selfrepair._streamed(stream, [], lambda: "game.exe is fullscreen", every=0.05)
    assert selfrepair._streamed(lambda m, **k: iter(['{"a"', ": 1}"]), [], lambda: None, every=0.05) == '{"a": 1}'
    assert not [t for t in threading.enumerate() if t.name == "selfrepair-watch"]


def test_stopped_attempt_leaves_no_testing_copy(app, monkeypatch):
    calls = {"n": 0}

    def busy():
        calls["n"] += 1
        return "fl64.exe is open (audio)" if calls["n"] > 1 else None
    monkeypatch.setattr(selfrepair, "_user_busy", busy)
    selfrepair.queue_goal("make half correct")
    selfrepair.run_cycle(ctx_with(FakeLLM([FIX])))
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "stopped"
    assert not os.path.exists(os.path.join(selfrepair.root(), rec["id"]))


def test_build_without_a_test_is_not_ready_and_retries(app):
    (app / "kaiyou" / "mathx.py").write_text("def half(x):\n    return x / 2\n", encoding="utf-8")  # baseline passes
    feature = {"summary": "add double", "edits": [
        {"file": "kaiyou/mathx.py", "old": "return x / 2\n", "new": "return x / 2\n\n\ndef double(x):\n    return x * 2\n"}]}
    with_test = {"summary": "test double", "edits": [
        {"file": "tests/test_double.py", "old": "", "new": "from kaiyou.mathx import double\n\n\ndef test_double():\n    assert double(3) == 6\n"}]}
    llm = FakeLLM([feature, with_test])
    selfrepair.queue_goal("add double")
    selfrepair.run_cycle(ctx_with(llm))
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "ready" and rec["retries"] == 1, rec
    assert "no test added" in llm.prompts[1]

    selfrepair.queue_goal("add double again")
    selfrepair.run_cycle(ctx_with(FakeLLM([feature])))
    rec = selfrepair.load_index()["attempts"][-1]
    assert rec["state"] == "failed" and "no test" in rec["verdict"]


def test_tests_for_changed(tmp_path):
    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "test_a.py").write_text("from kaiyou import skins\n", encoding="utf-8")
    (tests / "test_b.py").write_text("from kaiyou import brain\n", encoding="utf-8")
    (tests / "test_c.py").write_text("import kaiyou.skinstudio\nfrom kaiyou import (\n    brain,\n    skins,\n)\n", encoding="utf-8")
    (tests / "test_d.py").write_text("x = 'skins in a word only'\n", encoding="utf-8")
    (tests / "helper.py").write_text("from kaiyou import skins\n", encoding="utf-8")
    assert selfrepair.tests_for_changed(["kaiyou/skins.py"], str(tmp_path)) == ["tests/test_a.py", "tests/test_c.py"]
    assert selfrepair.tests_for_changed(["tests/test_d.py"], str(tmp_path)) == ["tests/test_d.py"]
    assert selfrepair.tests_for_changed(["kaiyou/skinstudio.py"], str(tmp_path)) == ["tests/test_c.py"]
    assert selfrepair.tests_for_changed([], str(tmp_path)) == []
    assert selfrepair.tests_for_changed(["kaiyou/skins.py"], str(tmp_path / "nowhere")) == []


def _tree(tmp_path):
    for d in ("kaiyou", "tests"):
        (tmp_path / d).mkdir(exist_ok=True)
    (tmp_path / "kaiyou" / "a.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    return str(tmp_path)


def _uncached_tree_hash(base):
    selfrepair._hash_cache.clear()
    return selfrepair.tree_hash(base)


def test_tree_hash_is_unchanged_by_the_cache_and_skips_unchanged_files(tmp_path, monkeypatch):
    base = _tree(tmp_path)
    old = time.time() - 3600
    for p in (tmp_path / "kaiyou" / "a.py", tmp_path / "tests" / "test_a.py"):
        os.utime(p, (old, old))
    first = _uncached_tree_hash(base)
    assert first == selfrepair.tree_hash(base)
    reads = []
    real = selfrepair._sha
    monkeypatch.setattr(selfrepair, "_sha", lambda p: reads.append(p) or real(p))
    assert selfrepair.tree_hash(base) == first
    assert reads == []  # old, unchanged files are not read again


def test_tree_hash_sees_a_same_size_edit_made_right_after_hashing(tmp_path):
    base = _tree(tmp_path)
    target = tmp_path / "kaiyou" / "a.py"
    before = _uncached_tree_hash(base)
    target.write_text("x = 2\n", encoding="utf-8")  # same size, new file well inside one timestamp tick
    stat = os.stat(target)
    assert selfrepair.tree_hash(base) != before
    target.write_text("x = 3\n", encoding="utf-8")
    os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # same size AND same modified time
    assert selfrepair.tree_hash(base) == _uncached_tree_hash(base)  # fresh files are never trusted from the cache
    assert selfrepair.tree_hash(base) != before


def test_tree_hash_sees_size_and_new_files(tmp_path):
    base = _tree(tmp_path)
    old = time.time() - 3600
    for p in (tmp_path / "kaiyou" / "a.py", tmp_path / "tests" / "test_a.py"):
        os.utime(p, (old, old))
    before = _uncached_tree_hash(base)
    (tmp_path / "kaiyou" / "a.py").write_text("x = 11\n", encoding="utf-8")
    os.utime(tmp_path / "kaiyou" / "a.py", (old, old))  # same time, other size
    after = selfrepair.tree_hash(base)
    assert after != before and after == _uncached_tree_hash(base)
    (tmp_path / "kaiyou" / "b.py").write_text("", encoding="utf-8")
    assert selfrepair.tree_hash(base) != after


def _quick_result(ok, failed, code=None):
    return {"ran": "t", "ok": ok, "failed": failed, "summary": "s", "detail": "", "code": 0 if ok else (code or 1)}


def _staged(monkeypatch, tmp_path, quick, base_failed=()):
    (tmp_path / "tests").mkdir(exist_ok=True)
    (tmp_path / "tests" / "test_a.py").write_text("from kaiyou import skins\n", encoding="utf-8")
    calls = []

    def fake(stage, timeout=None, stop_check=None, targets=None):
        calls.append(targets)
        return quick if targets else _quick_result(True, [])

    monkeypatch.setattr(selfrepair, "run_tests", fake)
    res = selfrepair.run_tests_for_change(str(tmp_path), ["kaiyou/skins.py"], {"failed": list(base_failed)})
    return res, calls


def test_a_quick_failure_stops_before_the_full_suite_and_is_never_accepted(monkeypatch, tmp_path):
    res, calls = _staged(monkeypatch, tmp_path, _quick_result(False, ["tests/test_a.py::test_new"]))
    assert calls == [["tests/test_a.py"]]  # the full suite did not run
    assert res["partial"] and not res["ok"]
    ok, why = selfrepair.judge({"ok": True, "failed": []}, res)
    assert not ok
    ok, _ = selfrepair.judge({"ok": False, "failed": ["tests/test_a.py::test_old", "tests/test_z.py::t"]},
                             dict(_quick_result(False, ["tests/test_a.py::test_old"]), targeted=True))
    assert not ok  # a targeted run that fails only part of the old failures must not look like a fix


def test_a_passing_quick_run_still_needs_the_full_suite(monkeypatch, tmp_path):
    res, calls = _staged(monkeypatch, tmp_path, _quick_result(True, []))
    assert calls == [["tests/test_a.py"], None] and res["ok"] and not res.get("targeted")


def test_quick_failure_already_failing_in_the_unchanged_app_runs_the_full_suite(monkeypatch, tmp_path):
    res, calls = _staged(monkeypatch, tmp_path, _quick_result(False, ["tests/test_a.py::test_old"]),
                         base_failed=["tests/test_a.py::test_old"])
    assert calls == [["tests/test_a.py"], None]


def test_no_tests_collected_does_not_stop_the_run(monkeypatch, tmp_path):
    res, calls = _staged(monkeypatch, tmp_path, _quick_result(False, [], code=5))
    assert calls == [["tests/test_a.py"], None]
