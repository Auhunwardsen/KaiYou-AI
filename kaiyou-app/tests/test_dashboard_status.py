import os
from types import SimpleNamespace

import pytest

pytest.importorskip("tkinter")

from kaiyou import dashboard
from kaiyou.studio_panel import StudioPanel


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


def test_studio_refresh_uses_one_worker_and_retries_after_error(monkeypatch):
    from queue import Queue
    from threading import Event, get_ident

    from kaiyou import hardware_layer, hexstore, recipes, studio_bridge

    started, release = Event(), Event()
    main_thread = get_ident()
    calls = []

    def detect_all(*, probe):
        calls.append((probe, get_ident()))
        if len(calls) == 1:
            started.set()
            assert release.wait(5)
            raise OSError("test Studio read failure")
        return []

    monkeypatch.setattr(studio_bridge, "detect_all", detect_all)
    store = SimpleNamespace(records_with_meta=lambda: [])
    monkeypatch.setattr(hexstore, "shared_store", lambda: store)
    monkeypatch.setattr(hardware_layer, "recent_routes", lambda **kwargs: [])
    monkeypatch.setattr(recipes, "all_recipes", lambda store: [])

    board = dashboard.LearningDashboard.__new__(dashboard.LearningDashboard)
    panel = StudioPanel.__new__(StudioPanel)
    panel._closed = panel._refreshing = False
    board.studio_page = panel
    board.q = panel.q = Queue()
    board.refresh_ms = 0
    board.win = SimpleNamespace(winfo_exists=lambda: True, after=lambda *args: None)
    messages, rendered = [], []
    panel.studio_tools_message = SimpleNamespace(configure=lambda *, text: messages.append(text))
    panel._fill_studio = lambda *snapshot: rendered.append(snapshot)

    panel.refresh()
    try:
        assert started.wait(5)
        panel.refresh()
        assert calls == [(False, calls[0][1])]
        assert calls[0][1] != main_thread
    finally:
        release.set()

    board.q.put(board.q.get(timeout=5))
    board._poll()
    assert messages[-1] == "Studio could not be read (OSError)."
    assert not panel._refreshing
    assert not rendered

    panel.refresh()
    board.q.put(board.q.get(timeout=5))
    board._poll()
    assert rendered == [([], [], [], [], 0)]
    assert len(calls) == 2
    assert not panel._refreshing


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="GUI display required")
def test_studio_pane_resizes_and_refresh_stays_visible(tmp_path, monkeypatch):
    import tkinter as tk
    from fake_service import FakeService
    from test_gui import _pump

    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    reads = []

    def read_studio():
        reads.append(True)
        return [], [], [], [], 0

    monkeypatch.setattr(StudioPanel, "_read_studio", staticmethod(read_studio))
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        pytest.skip(f"Tk window unavailable: {exc}")
    root.withdraw()
    board = dashboard.LearningDashboard(root, FakeService())
    try:
        board.win.geometry("450x650")
        board.win.minsize(350, 450)
        panel = board.studio_page
        board.tabs.select(panel)
        app = SimpleNamespace(root=root)
        assert _pump(app, lambda: reads and not panel._refreshing)
        assert panel.refresh_button.winfo_viewable()
        assert int(panel.details_button.cget("takefocus")) == 1
        assert str(panel.details) in map(str, panel.panes.panes())

        initial_x = panel.panes.sash_coord(0)[0]
        panel.panes.sash_place(0, initial_x - 50, 0)
        root.update_idletasks()
        assert panel.panes.sash_coord(0)[0] < initial_x
        resized_width = panel.details.winfo_width()

        panel.details_button.invoke()
        root.update_idletasks()
        assert not panel.details.winfo_ismapped()
        assert panel.details_button.cget("text") == "Show plans and recipes"

        panel.refresh_button.invoke()
        assert _pump(app, lambda: len(reads) == 2 and not panel._refreshing)
        panel.details_button.invoke()
        root.update_idletasks()
        assert panel.details.winfo_ismapped()
        assert panel.details.winfo_width() == resized_width
        assert panel.details_button.cget("text") == "Hide plans and recipes"
    finally:
        board.close()
        root.destroy()
