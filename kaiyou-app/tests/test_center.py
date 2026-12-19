from pathlib import Path
import json
import os
import sys
import time

from kaiyou import center, learn


def test_worker_states(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    assert center.reports() == []
    root = tmp_path / "data" / "workers"
    root.mkdir(parents=True)
    path = root / "build.json"
    path.write_text(json.dumps(dict(state="running", task="Tests")), encoding="utf-8-sig")
    assert center.reports()[0][:3] == ("build", "running", "Tests")
    past = time.time() - 130
    os.utime(path, (past, past))
    assert center.reports()[0][1] == "stale"
    path.write_text("{")
    assert center.reports()[0][1] == "invalid"
    path.write_text(json.dumps(dict(state="done", task="Tests")))
    assert center.reports()[0][1] == "done"


def test_suite_exports(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "fl-companion"))
    from suite_events import record_midi
    record_midi("personal project")
    for _ in range(3):
        record_midi("Drums")
        learn.note("skin", "export", style="spray", size=1024)
    assert len(learn.events()) == 6
    text = learn.run("learned")["text"]
    assert "Drums" in text and "spray" in text
    assert all(row.get("kind") != "personal project" for row in learn.events())


def test_live_center(tmp_path, monkeypatch):
    import pytest
    pytest.importorskip("tkinter")
    if sys.platform != "win32" and not os.environ.get("DISPLAY"):
        pytest.skip("GUI display required")
    from kaiyou import gui, dashboard, create
    from fake_service import FakeService
    from test_gui import _pump
    from dev.report import report

    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr(create, "startup_check", lambda: "GPU check completed")
    monkeypatch.setattr(dashboard, "REFRESH_MS", 500)
    monkeypatch.setattr(dashboard.polite, "ok_to_work", lambda: (True, ""))
    win = gui.KaiYouWindow(FakeService())
    try:
        assert _pump(win, lambda: "GPU check completed" in win.tr.t.get("1.0", "end"))
        report("Build", "running", "First task")
        win.send("/center")
        board = dashboard.LearningDashboard._open
        assert board.tabs.select() == str(board.center)

        def has_state(state):
            return any(board.workers.item(row, "values")[:2] == ("Build", state)
                       for row in board.workers.get_children())

        assert _pump(win, lambda: has_state("running"))
        board.tabs.select(board.controls)
        win.root.update()
        # Tcl creates a popup list that Tkinter cannot resolve as a Python widget.
        board.dur.tk.call("ttk::combobox::Post", str(board.dur))
        try:
            report("Build", "done", "Finished")
            assert _pump(win, lambda: has_state("done"))
        finally:
            board.dur.tk.call("ttk::combobox::Unpost", str(board.dur))
        assert "What KaiYou has learned" in board.learned.get("1.0", "end")
        board.close()
        assert not win.errors
    finally:
        win.close()


def test_doctor_distinguishes_disabled_hardware(monkeypatch):
    from kaiyou import optimize
    monkeypatch.setattr(optimize, "IS_WIN", True)
    monkeypatch.setattr(optimize, "_pending_reboot", lambda: False)
    monkeypatch.setattr(optimize, "_uptime_days", lambda: 1)
    monkeypatch.setattr(optimize, "probe_rebar", lambda: None)
    monkeypatch.setattr(optimize.shutil, "which", lambda tool: None)
    monkeypatch.setattr(optimize, "_doctor_probe", lambda: dict(
        disks="", system="", apps="", defender="",
        devices="Integrated graphics|Display|22\nTest adapter|Net|10"))
    result = optimize.doctor("")["text"]
    assert "Disabled device: Integrated graphics" in result
    assert "Device problem: **Test adapter** (Net), code 10" in result
    assert "reinstall" not in result
