"""Worker status files and the monitor window (kept hidden, so it never takes focus)."""
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import worker_status as ws  # noqa: E402


def test_run_lifecycle(tmp_path):
    folder = str(tmp_path / "w")
    assert ws.current(folder) == {}
    run = ws.Run("Task", "model", 2, folder)
    assert ws.current(folder)["state"] == "running" and run.beat() is None
    ws.request_stop(folder)
    assert run.beat() == "stopped from the monitor"
    run.finish("stopped", "why")
    assert ws.current(folder)["state"] == "stopped"
    assert ws.Run("Next", "model", 1, folder).beat() is None  # an old stop request does not stop a new run


def test_lost_run_and_damaged_files(tmp_path):
    folder = str(tmp_path)
    ws.Run("Task", "model", 1, folder)
    assert ws.current(folder, now=time.time() + ws.STALE_AFTER + 5)["state"] == "lost"
    (tmp_path / "status.json").write_text("{half", encoding="utf-8")
    (tmp_path / "history.json").write_text('{"not": "a list"}', encoding="utf-8")
    assert ws.current(folder) == {} and ws.read("history.json", [], folder) == []


def test_history_is_capped_and_old_diffs_removed(tmp_path):
    for i in range(ws.KEEP + 3):
        run = ws.Run(f"Task {i}", "model", 1, str(tmp_path))
        run.data["id"] = f"run{i:03d}"
        run.finish("ready", "ok", "diff")
    assert len(ws.read("history.json", [], str(tmp_path))) == ws.KEEP
    assert len(list(tmp_path.glob("*.diff.txt"))) == ws.KEEP


def test_monitor_window(tmp_path):
    tk = pytest.importorskip("tkinter")
    import worker_monitor as wm
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("no display")
    root.withdraw()
    folder = str(tmp_path)
    mon = wm.Monitor(root, folder, models=lambda: "No model loaded")
    assert mon.state["text"] == "Idle" and str(mon.stop["state"]) == "disabled"
    run = ws.Run("Speed up a loop", "qwen", 2, folder)
    run.update(step="Writing code")
    root.after_cancel(mon.job)
    mon.refresh()
    assert mon.state["text"] == "Working" and "Writing code" in mon.info["text"]
    mon.stop.invoke()
    assert run.beat()
    run.finish("ready", "20 passed", "diff")
    root.after_cancel(mon.job)
    mon.refresh()
    assert mon.state["text"] == "Ready for review" and len(mon.tree.get_children()) == 1
    assert mon._on_screen("430x310+99999+0") == "" and mon._on_screen("junk") == ""
    mon.close()
    assert ws.read("monitor.json", {}, folder)["geometry"]
