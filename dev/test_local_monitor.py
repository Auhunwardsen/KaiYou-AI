import json
import os
import sqlite3
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import handoff  # noqa: E402
import local_monitor as lm  # noqa: E402
import work_log  # noqa: E402
import worker_status as ws  # noqa: E402


def store(tmp_path, start, parent="C:\\x\\"):
    path = tmp_path / "opencode.db"
    db = sqlite3.connect(path)
    db.execute("create table session_v2 (id, agent, title, directory, time_created, time_updated, time_idle, tokens_output, idle_outcome)")
    db.execute("create table session_part (session_id, type, data, time_created, time_updated)")
    db.execute("create table session_message (session_id, type, data, seq)")
    ms = int(start * 1000)
    tree = parent + lm.TREE
    db.executemany("insert into session_v2 values (?,?,?,?,?,?,?,?,?)", [
        ("old", "lead", "", tree, ms - 90_000, ms, ms, 1, "succeeded"),
        ("other", "lead", "", "C:\\x\\private", ms + 1, ms, None, 1, None),
        ("lead", "lead", None, tree, ms + 10, ms + 20, None, 5, None),
        ("code", "coder", "Fix it", tree, ms + 20, ms + 9000, ms + 9000, 7, "succeeded")])
    tool = {"name": "edit", "state": {"status": "completed", "input": {"path": "kaiyou-app/kaiyou/a.py"}}}
    start_one = {"name": "subagent", "state": {"status": "running", "input": {"agent": "coder"}}}
    db.executemany("insert into session_part values (?,?,?,?,?)", [
        ("lead", "tool", json.dumps(start_one), ms + 15, ms + 15), ("code", "reasoning", "{}", ms + 21, ms + 30),
        ("code", "tool", json.dumps(tool), ms + 31, ms + 40), ("code", "tool", "{half", ms + 41, ms + 42),
        ("code", "text", json.dumps({"text": "Changed a.py"}), ms + 50, ms + 60)])
    db.execute("insert into session_message values ('code', 'user', ?, 1)", (json.dumps({"text": "Do the fix"}),))
    db.commit()
    db.close()
    return str(path)


@pytest.mark.parametrize("parent", ["C:\\x\\", "/x/"])
def test_agents(tmp_path, parent):
    assert lm.agents(0, True, str(tmp_path / "none.db")) == []
    now = time.time()
    lead, coder = lm.agents(now, True, store(tmp_path, now, parent))
    assert (lead["name"], lead["state"], lead["doing"]) == ("Lead", "working", "Starting coder")
    assert (coder["name"], coder["state"], coder["files"]) == ("Coder: Fix it", "finished", ["a.py"])
    assert coder["said"] == "Changed a.py" and coder["task"] == "Do the fix"
    assert lm.agents(now, False, str(tmp_path / "opencode.db"))[0]["state"] == "finished"


def test_work_log(tmp_path, monkeypatch):
    monkeypatch.setattr(ws, "FOLDER", str(tmp_path / "w"))
    path = str(tmp_path / "LOG.md")
    todo = work_log.tasks()
    key = todo[0]["id"]
    work_log.add(key, {"state": "failed", "result": "1 failed", "time": 1000, "seconds": 5, "helpers": 2}, path)
    work_log.add(key, {"state": "ready", "result": "3 | passed", "time": 2000, "seconds": 6, "helpers": 4, "files": ["a.py"],
                       "commit": "abc1234", "note": "It  did\nthis."}, path)
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "Passed its tests | Waiting for review |" in text and text.count("Not done yet") == len(todo) - 1
    assert "3 / passed" in text and "Commit: abc1234" in text and "Earlier try" in text and "1 failed" in text
    assert "Manager (local model, not checked): It did this." in text


def test_window(tmp_path, monkeypatch):
    tk = pytest.importorskip("tkinter")
    monkeypatch.setattr(ws, "FOLDER", str(tmp_path / "w"))
    title = work_log.tasks()[0]["title"]
    ws.Run(title, "qwen", 2).update(step="1 of 1: Testing")
    monkeypatch.setattr(lm, "STORE", store(tmp_path, time.time()))
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    synced = []
    monkeypatch.setattr(handoff, "save", lambda: synced.append(1))
    mon = lm.LocalMonitor(root, loaded=lambda: "No local model loaded")
    end = time.time() + 5
    while not mon.rows and time.time() < end:
        root.update()
        time.sleep(0.02)
    root.after_cancel(mon.job)
    mon.draw()
    names = [mon.agents.item(i, "values")[0] for i in mon.agents.get_children()]
    assert names == ["All assignments", "Lead", "Coder: Fix it"]
    assert mon.state["text"] == "Working" and mon.stop.winfo_manager() == "pack" and title in mon.lines["task"]["text"]
    assert title in [mon.steps.item(i, "values")[1] for i in mon.steps.get_children()]
    assert synced == [1]  # kept up to date, but not at every read
    mon.start_task()
    assert "Type what" in mon.note["text"]
    started = []
    monkeypatch.setattr(mon, "start", lambda *a: started.append(a) or True)
    mon._clear_hint()
    mon.ask.insert(0, "Fix the typo")
    mon.start_task()
    assert "still working" in mon.note["text"] and not started  # one run at a time
    monkeypatch.setattr(mon, "busy", lambda: False)
    mon.start_task()
    task = work_log.tasks()[-1]
    assert started == [("--only", task["id"])] and task["prompt"] == "Fix the typo" and mon.ask.get() == ""
    mon.close()


def test_handoff_tracks_branch_upstream(monkeypatch):
    replies = {"log": "abc checkpoint", "status": "", "branch": "work-tools",
               "rev-parse": "origin/work-tools", "rev-list": "3\t1"}
    monkeypatch.setattr(handoff, "git", lambda tree, cmd, *args: replies[cmd])
    line = handoff.tree_lines("Current", "repo")[0]
    assert "3 ahead, 1 behind `origin/work-tools`" in line
    replies["rev-parse"] = ""
    assert "No upstream configured" in handoff.tree_lines("Current", "repo")[0]


def test_live_handoff(tmp_path, monkeypatch):
    monkeypatch.setattr(ws, "FOLDER", str(tmp_path / "w"))
    for i in range(12):
        handoff.note(f"note {i}")
    path = str(tmp_path / "H.md")
    handoff.save(path, str(tmp_path))
    with open(path, encoding="utf-8") as f:
        text = f.read()
    assert "No Claude session found" in text and "Local team: not working" in text and "Main plan: " in text
    assert "note 11" in text and "note 1\n" not in text
    todo = tmp_path / "TODO.md"
    todo.write_text("## Skin Studio\n- [ ] Big\n\n## Shared code (x)\n- [x] Done\n- [ ] One\n      more line\n- [ ] Two\n### Sub\n\n"
                    "Words\n", encoding="utf-8")
    assert handoff.small_todo(str(todo)) == ["One more line", "Two"]
