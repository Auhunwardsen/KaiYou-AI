import os
from types import SimpleNamespace

import pytest

pytest.importorskip("tkinter")

from kaiyou import dashboard


def test_worker_report_sources_are_independent(monkeypatch):
    file_row = ("Build", "running", "Running tests", 2)
    guide_row = ("Build", "done", "Indexed a guide", 10)
    service = SimpleNamespace(guide_workers=SimpleNamespace(reports=lambda: [guide_row]))
    monkeypatch.setattr(dashboard.center, "reports", lambda: [file_row])

    assert dashboard._read_worker_reports(service) == (
        [("Worker files:Build", file_row), ("Guide workers:Build", guide_row)], []
    )

    def unavailable():
        raise OSError("test read failure")

    monkeypatch.setattr(dashboard.center, "reports", unavailable)
    assert dashboard._read_worker_reports(service) == (
        [("Guide workers:Build", guide_row)], ["Worker files"]
    )


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="GUI display required")
def test_dashboard_refresh_recovers_after_report_failure(tmp_path, monkeypatch):
    import tkinter as tk
    from tk_test import tk_available
    if not tk_available():
        pytest.skip("tkinter cannot start a window in this Python (missing Tk data files or no display)")
    from fake_service import FakeService
    from test_gui import _pump

    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    service = FakeService()
    service.guide_workers = SimpleNamespace(reports=lambda: [("Build", "done", "Guide indexed", 10)])
    healthy_status = service.status

    def unavailable():
        raise OSError("test read failure")

    monkeypatch.setattr(service, "status", unavailable)
    monkeypatch.setattr(dashboard.center, "reports", unavailable)
    root = tk.Tk()
    root.withdraw()
    board = dashboard.LearningDashboard(root, service)
    board.refresh_ms = 0
    try:
        app = SimpleNamespace(root=root)
        assert _pump(app, lambda: board.metrics[0][0].cget("text") == "Partial status")
        assert board.metrics[2][0].cget("text") == "Unavailable"
        assert board.workers.item("Guide workers:Build", "values")[1] == "done"
        assert board.workers.item("service", "values")[1] == "unknown"

        monkeypatch.setattr(service, "status", healthy_status)
        monkeypatch.setattr(dashboard.center, "reports", lambda: [("Build", "running", "Tests", 3)])
        board.refresh(heavy=True)
        assert _pump(app, lambda: board.metrics[0][0].cget("text") == "1 active")
        assert board.metrics[2][0].cget("text") == "Online"
        assert board.workers.item("Worker files:Build", "values")[1] == "running"
        assert board.workers.item("Guide workers:Build", "values")[1] == "done"
    finally:
        board.close()
        root.destroy()
