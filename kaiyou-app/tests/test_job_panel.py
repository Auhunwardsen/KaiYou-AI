import os
import sys
import pytest

from kaiyou import jobs


def test_job_progress():
    from kaiyou.job_panel import row
    job = jobs.Job(2, "image", "Sunset")
    job.state, job.percent = "running", 35
    assert "35%" in row(job)[-1]
    job.cancel = True
    assert row(job)[1] == "stopping"


def test_native_job_actions(tmp_path, monkeypatch):
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        pytest.skip("requires a display")
    from tk_test import tk_available
    if not tk_available():
        pytest.skip("tkinter cannot start a window in this Python (missing Tk data files or no display)")
    from kaiyou.live_center import LearningDashboard, Hub, KaiYouService, tk, ttk
    from kaiyou.job_panel import messagebox
    svc = KaiYouService(home=str(tmp_path), start_workers=False)
    root = tk.Tk()
    root.withdraw()
    ttk.Style(root).theme_use("clam")
    board = LearningDashboard.show(root, svc)
    board.nav.pack_forget()
    hub = board.hub = Hub(board, board.outer)
    try:
        root.update()
        hub.navigate("project")
        panel = hub.show_jobs()
        assert panel is hub.show_jobs()
        assert not panel.table.get_children()
        job = jobs.Job(7, "image", "Sunset", "/image sunset")
        panel.queue.jobs[job.id] = job
        panel.refresh()
        panel.buttons["pause"].invoke()
        assert job.paused
        panel.buttons["resume"].invoke()
        assert not job.paused
        monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: False)
        panel.buttons["cancel_job"].invoke()
        assert not job.cancel
        monkeypatch.setattr(messagebox, "askyesno", lambda *a, **kw: True)
        panel.buttons["cancel_job"].invoke()
        assert job.state == "cancelled"
        panel.buttons["draft"].invoke()
        assert not panel.win.winfo_exists()
        assert hub.apps["chat"]._input_text().strip() == job.cmd
        assert not hub.apps["chat"].streaming
    finally:
        hub.close()
        board.close()
        root.destroy()
        svc.shutdown()
