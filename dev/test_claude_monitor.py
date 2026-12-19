"""Claude log reader, worker status files and the monitor window (kept hidden, so it never takes focus)."""
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_log as cl  # noqa: E402
import worker_status as ws  # noqa: E402


def at(second):
    return f"2026-01-01T00:00:{second:02d}.000Z"


def said(second, part, mid="m1", out=10):
    return {"type": "assistant", "timestamp": at(second), "message": {
        "id": mid, "model": "m", "content": [part], "usage": {"output_tokens": out, "input_tokens": 5,
                                                              "cache_read_input_tokens": 1000}}}


def call(tid, text):
    return {"type": "tool_use", "id": tid, "name": "Bash", "input": {"command": "secret", "description": text}}


def result(second, tid, error=False, **extra):
    return {"type": "user", "timestamp": at(second), "toolUseResult": extra,
            "message": {"content": [{"type": "tool_result", "tool_use_id": tid, "is_error": error}]}}


def ask(second, text):
    return {"type": "user", "timestamp": at(second), "message": {"content": text}, "origin": {"kind": "human"}}


def add(path, *events):
    with open(path, "a", encoding="utf-8") as f:
        f.write("".join(json.dumps(e) + "\n" for e in events))


def test_turn_steps_tokens_and_background(tmp_path):
    log = tmp_path / "s.jsonl"
    add(log, ask(0, "Fix it"), said(1, {"type": "text", "text": "On it"}), said(1, call("a", "Run tests")),
        said(1, call("b", "Download model")))
    s = cl.Session(str(log))
    assert s.read() and not s.read()
    assert s.request == "Fix it" and s.status()[:2] == ("working", "Download model (+1 more)")
    assert sum(s.tokens.values()) == 10 and s.context == 1005  # several lines of one answer count once
    add(log, result(4, "a", True), result(5, "b", backgroundTaskId="bg1"))
    s.read()
    assert [x["state"] for x in s.steps] == ["failed", "done"]
    assert s.background["bg1"]["text"] == "Download model" and s.status(now=s.last + 1)[0] == "thinking"
    assert s.status(now=s.last + cl.QUIET_AFTER + 1)[0] == "quiet"
    add(log, {"type": "queue-operation", "content": "<task-id>bg1</task-id>\n<status>completed</status>"},
        {"type": "system", "subtype": "turn_duration", "timestamp": at(9)})
    s.read()
    assert not s.background and s.status()[0] == "waiting"
    s.background["bg2"] = {"text": "Wait", "started": 1}
    s._event(said(10, {"type": "tool_use", "id": "c", "name": "TaskStop", "input": {"task_id": "bg2"}}))
    s._event({"type": "system", "subtype": "turn_duration", "timestamp": at(11)})
    assert not s.background
    add(log, ask(20, "Next"))
    s.read()
    assert s.status(now=s.last)[0] == "thinking" and not s.tokens


def test_half_written_damaged_and_unknown_lines(tmp_path):
    log = tmp_path / "s.jsonl"
    log.write_bytes(b'not json\n[1]\n{"type": "user", "message": null}\n{"type": "new-thing"}\n'
                    + json.dumps(ask(1, "Hello there")).encode()[:40])
    s = cl.Session(str(log))
    s.read()
    assert s.request == ""
    with open(log, "ab") as f:
        f.write(json.dumps(ask(1, "Hello there")).encode()[40:] + b"\n")
    s.read()
    assert s.request == "Hello there"


def test_interrupted_turn_and_step_names():
    s = cl.Session("unused")
    for e in (ask(0, "Go"), said(1, call("a", "Work")), ask(2, "[Request interrupted by user]")):
        s._event(e)
    assert s.status()[0] == "waiting" and s.steps[0]["state"] == "stopped" and s.request == "Go"
    assert cl.step_text("Read", {"file_path": r"C:\x\y.py"}) == "Reading y.py"
    assert "secret" not in cl.step_text("Bash", {"command": "secret"})


def test_friendly_model():
    for name, want in (("claude-opus-5-5", "Opus 5.5"), ("claude-sonnet-5", "Sonnet 5"), (None, ""),
                       ("claude-haiku-4-5-20251001", "Haiku 4.5"), ("claude-sonnet-5-20260101", "Sonnet 5"),
                       ("qwen3.5-9b-agent:latest", "qwen3.5-9b-agent"), ("claude-3-5-sonnet-20241022",) * 2):
        assert cl.friendly_model(name) == want


def make_agent(tmp_path, name, finished, *events):
    folder = tmp_path / "s" / "subagents"
    folder.mkdir(parents=True, exist_ok=True)
    meta = {"description": name, "model": "sonnet", **({"finished": True} if finished else {})}
    (folder / f"agent-{name}.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    add(folder / f"agent-{name}.jsonl", *({**e, "isSidechain": True} for e in events))


def test_team_lists_helpers(tmp_path):
    log = tmp_path / "s.jsonl"
    add(log, ask(0, "Go"), {**said(1, call("x", "Not mine")), "isSidechain": True})
    edit = {"type": "tool_use", "id": "e", "name": "Edit", "input": {"file_path": r"C:\x\craft.py"}}
    make_agent(tmp_path, "running", False, ask(1, "Merge it"), said(2, edit), result(3, "e", True), said(4, call("t", "Test")))
    make_agent(tmp_path, "finished", True, ask(1, "Review"), said(2, call("r", "Look")), result(3, "r"))
    team = cl.Team(str(log))
    team.read()
    now = cl._time(at(5))
    first, second = team.listed(now)
    assert (first.name, first.status(now)[:2], first.files, first.errors, first.count) == (
        "running", ("working", "Test"), ["craft.py"], 1, 2)
    assert second.name == "finished" and not second.active and not team.main.steps
    assert team.listed(now + cl.SHOW_FINISHED + 10) == []


def test_newest_log(tmp_path):
    assert cl.newest_log(str(tmp_path)) is None
    for i, name in enumerate(("old", "new")):
        p = tmp_path / "projects" / name / "x.jsonl"
        p.parent.mkdir(parents=True)
        p.write_text("{}\n")
        os.utime(p, (1000 + i, 1000 + i))
    assert "new" in cl.newest_log(str(tmp_path))


def test_worker_run_lifecycle(tmp_path):
    folder = str(tmp_path / "w")
    assert ws.current(folder) == {}
    run = ws.Run("Task", "model", 2, folder)
    assert ws.current(folder)["state"] == "running" and run.beat() is None
    assert ws.current(folder, now=time.time() + ws.STALE_AFTER + 5)["state"] == "lost"
    ws.request_stop(folder)
    assert run.beat() == "stopped from the monitor"
    run.finish("stopped", "why")
    assert ws.current(folder)["state"] == "stopped"
    assert ws.Run("Next", "model", 1, folder).beat() is None  # an old stop request does not stop a new run
    (tmp_path / "w" / "status.json").write_text("{half", encoding="utf-8")
    assert ws.current(folder) == {}


def test_worker_history_is_capped(tmp_path):
    for i in range(ws.KEEP + 3):
        run = ws.Run(f"Task {i}", "model", 1, str(tmp_path))
        run.data["id"] = f"run{i:03d}"
        run.finish("ready", "ok", "diff")
    assert len(ws.read("history.json", [], str(tmp_path))) == ws.KEEP
    assert len(list(tmp_path.glob("*.diff.txt"))) == ws.KEEP


def test_window(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    import claude_monitor as cm
    monkeypatch.setattr(ws, "FOLDER", str(tmp_path / "w"))
    log = tmp_path / "projects" / "p" / "s.jsonl"
    log.parent.mkdir(parents=True)
    add(log, ask(0, "Build it"), said(1, call("a", "Run tests")))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    monkeypatch.setattr(cl, "SHOW_FINISHED", 10 ** 12)  # the sample log is from a fixed date
    ws.Run("Draft a function", "qwen:latest", 1).update(step="Writing code")
    make_agent(log.parent, "merge", False, ask(1, "Merge it"), said(2, call("t", "Test the merge")))
    mon = cm.Monitor(root, str(tmp_path), loaded=lambda: "No local model loaded")
    end = time.time() + 5
    while not mon.rows and time.time() < end:
        root.update()
        time.sleep(0.02)
    root.after_cancel(mon.job)
    mon.draw()
    assert mon.state["text"] == "Working" and "Run tests" in mon.lines["doing"]["text"]
    assert "Build it" in mon.lines["task"]["text"] and mon.stop.winfo_manager() == "pack"
    who = [mon.agents.item(i, "values")[0] for i in mon.agents.get_children()]
    assert who == ["Claude", "m: merge", "Local model"]
    mon.agents.selection_set(mon.agents.get_children()[1])
    mon._pick()
    assert "Merge it" in mon.lines["task"]["text"]
    assert mon.steps.item(mon.steps.get_children()[0], "values")[1] == "Test the merge"
    root.after_cancel(mon.job)
    mon.draw()
    assert "Merge it" in mon.lines["task"]["text"]  # the choice stays after a refresh
    mon.stop.invoke()
    assert os.path.exists(tmp_path / "w" / "stop.json")
    assert mon._on_screen("430x310+99999+0") == "" and mon._on_screen("junk") == ""
    mon.close()
    assert ws.read("monitor2.json", {})["geometry"]


def test_messages_sent_while_working_count_as_requests(tmp_path):
    log = tmp_path / "s.jsonl"
    queued = {"type": "attachment", "timestamp": at(2), "attachment": {
        "type": "queued_command", "prompt": "Also do this", "origin": {"kind": "human"}}}
    notice = {"type": "attachment", "timestamp": at(3), "attachment": {
        "type": "queued_command", "prompt": "<task-notification>", "origin": {"kind": "task-notification"}}}
    add(log, ask(0, "Build it"), said(1, call("a", "Run tests")), queued, notice)
    s = cl.Session(str(log))
    s.read()
    assert s.request == "Also do this" and [t for _, t in s.asked] == ["Build it", "Also do this"]
