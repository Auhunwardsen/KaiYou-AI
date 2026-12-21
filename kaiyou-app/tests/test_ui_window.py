"""Main window layout and settings behaviour, driven with FakeService. The window is built invisible (alpha 0, no
frame) so nothing appears or takes focus. Skipped in headless runs and when Tk is unavailable."""
import os
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))


def _make(gui_cfg=None, size="1100x750+40+40"):
    import tkinter as tk
    from fake_service import FakeService
    from kaiyou import create, gui
    create.startup_check = lambda: ""
    svc = FakeService()
    svc.settings_db["gui"] = dict(gui_cfg or {})
    root = tk.Tk()
    root.attributes("-alpha", 0)
    root.overrideredirect(True)
    win = gui.KaiYouWindow(svc, root)
    root.geometry(size)
    _pump(win, 0.5)
    return win, svc


def _pump(win, secs):
    end = time.time() + secs
    while time.time() < end:
        win.root.update()
        time.sleep(0.01)


def _skip_unless_tk():
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display")
    from tk_test import tk_available
    if not tk_available():
        import pytest
        pytest.skip("tkinter cannot start a window in this Python (missing Tk data files or no display)")


def test_sidebar_splitter_saves_and_restores():
    """KaiYouWindow sidebar splitter: limits, saved width, restore."""
    _skip_unless_tk()
    os.environ["KAIYOU_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    win, svc = _make()
    try:
        default = win.sidebar.winfo_width()
        assert win.sidebar_w is None and "sidebar_w" not in win.gui_state()
        win._set_sidebar_width(330)
        _pump(win, 0.2)
        assert win.sidebar.winfo_width() == 330
        win._set_sidebar_width(20)
        _pump(win, 0.2)
        assert win.sidebar.winfo_width() == 180
        win._set_sidebar_width(9999)
        _pump(win, 0.2)
        assert win.sidebar.winfo_width() <= 520
        win._set_sidebar_width(330)
        state = win.gui_state()
        assert state["sidebar_w"] == 330
        # narrower window: the chat keeps its minimum, the saved preference is kept for later
        win.root.geometry("700x600+40+40")
        _pump(win, 0.4)
        assert win.sidebar.winfo_width() == 700 - int(win.rail.cget("width")) - 360 and win.sidebar_w == 330
        win.root.geometry("1100x750+40+40")
        _pump(win, 0.4)
        assert win.sidebar.winfo_width() == 330
        assert not win.errors, win.errors
    finally:
        win.close()
    win2, _ = _make({"sidebar_w": 300})
    try:
        assert win2.sidebar.winfo_width() == 300
        win2.sidebar_w = None
        win2._apply_sidebar_width()
        _pump(win2, 0.2)
        assert win2.sidebar.winfo_width() == default
    finally:
        win2.close()


def test_right_panel_resizes_persists_and_shows_selection_details():
    _skip_unless_tk()
    os.environ["KAIYOU_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    win, _ = _make()
    try:
        assert not win.right_panel.winfo_ismapped()
        assert any(command["cmd"] == "/panel" for command in win.commands)

        win.toggle_right_panel(True)
        _pump(win, 0.2)
        win._set_right_panel_width(320)
        _pump(win, 0.2)
        assert win.right_panel.winfo_ismapped()
        assert win.right_panel.winfo_width() == 320

        win.show_tab("todo")
        _pump(win, 0.3)
        win.items = [{"text": "Finish the layout", "done": True, "created": "Today"}]
        win.item_list.delete(0, "end")
        win.item_list.insert("end", "Finish the layout")
        win.item_list.selection_set(0)
        win.item_list.event_generate("<<ListboxSelect>>")
        detail = win.detail_body.get("1.0", "end-1c")
        assert "Status: Complete" in detail and "Finish the layout" in detail

        win.root.geometry("700x600+40+40")
        _pump(win, 0.4)
        assert not win.right_panel.winfo_ismapped()
        assert win.gui_state()["right_panel"] is True

        win.root.geometry("420x400+40+40")
        _pump(win, 0.4)
        assert not win.right_panel.winfo_ismapped()
        assert not win.errors, win.errors

        win.root.geometry("1100x750+40+40")
        _pump(win, 0.4)
        assert win.right_panel.winfo_ismapped()
        assert win.right_panel.winfo_width() == 320

        win._set_input("/panel")
        win._update_palette()
        win._pal_accept(send_if_complete=True)
        assert not win.right_panel.winfo_ismapped()
        assert win.gui_state()["right_panel"] is False
    finally:
        win.close()

    win2, _ = _make({"right_panel": True, "right_panel_w": 300})
    try:
        assert win2.right_panel.winfo_ismapped()
        assert win2.right_panel.winfo_width() == 300
    finally:
        win2.close()


def test_saved_geometry_off_screen_is_pulled_back():
    _skip_unless_tk()
    os.environ["KAIYOU_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    import tkinter as tk
    from fake_service import FakeService
    from kaiyou import create, gui, winplace
    create.startup_check = lambda: ""
    svc = FakeService()
    svc.settings_db["gui"] = {"geometry": "1100x750+-9000+-9000"}
    root = tk.Tk()
    root.attributes("-alpha", 0)
    root.overrideredirect(True)
    win = gui.KaiYouWindow(svc, root)
    try:
        _pump(win, 0.3)
        mons = winplace.monitor_work_areas(root)
        w, h, x, y = winplace.parse_geometry(root.geometry())
        assert any(m[0] <= x <= m[0] + m[2] - 100 and m[1] <= y <= m[1] + m[3] - 32 for m in mons), (root.geometry(), mons)
    finally:
        win.close()


def test_theme_choice_applies_and_saves():
    """KaiYouWindow builds with the saved theme; Settings offers System/Dark/Light and saves the choice."""
    _skip_unless_tk()
    os.environ["KAIYOU_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    from kaiyou import gui, theme
    try:
        win, svc = _make({"theme": "light"})
        try:
            assert gui.THEME_MODE == "light" and gui.BG == theme.LIGHT["BG"]
            assert win.root.cget("bg") == theme.LIGHT["BG"]
            top = win.open_settings()
            _pump(win, 0.3)
            var = top._rows["_appearance"][2]
            assert var.get() == "Light"
            var.set("System")
            top._save()
            _pump(win, 0.3)
            assert win.settings["gui"]["theme"] == "system"
            assert not win.errors, win.errors
        finally:
            win.close()
        assert svc.settings_db["gui"]["theme"] == "system"  # kept in the saved window state too
        win, svc = _make({})
        try:
            assert gui.THEME_MODE == "dark" and gui.BG == theme.DARK["BG"] and gui.ACCENT == "#ff994d"
        finally:
            win.close()
    finally:
        gui.apply_theme({})


def _until(win, cond, secs=3.0):
    end = time.time() + secs
    while time.time() < end:
        win.root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_polish_states_focus_and_small_window():
    """KaiYouWindow polish: empty/error texts, visible focus rings, short window keeps Settings, compact composer."""
    _skip_unless_tk()
    os.environ["KAIYOU_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    from kaiyou import gui
    win, svc = _make()
    try:
        # visible keyboard focus: lists and the splitter draw a ring in the accent color when focused
        for lb in (win.conv_list, win.item_list):
            assert int(lb.cget("highlightthickness")) >= 1 and lb.cget("highlightcolor") == gui.ACCENT
        assert win.splitter.cget("takefocus") in ("1", 1)
        # empty list says what to do next
        win.show_tab("memory")
        win.search.set_value("zzzz-no-such-text")
        win.reload_items()
        assert _until(win, lambda: win.item_list.get(0).strip() == "No matches"), win.item_list.get(0)
        assert "Clear the search" in win.item_hint.cget("text")
        win.search.clear()
        win.reload_items()
        assert _until(win, lambda: "Produces trap" in win.item_list.get(0))
        assert "Double-click to edit" in win.item_hint.cget("text")
        # error text when the service fails
        def boom(*a, **k):
            raise RuntimeError("down")
        svc.conversations = boom
        win.show_tab(None)
        assert _until(win, lambda: "Couldn't load chats" in win.conv_list.get(0)), win.conv_list.get(0)
        # short and narrow window: Settings stays reachable, composer goes compact, nothing crashes
        win.root.geometry("420x400+40+40")
        _pump(win, 0.6)
        assert win.rail.winfo_height() > 1
        bottom = win._rail_bottom
        assert bottom.winfo_ismapped() and bottom.winfo_y() + bottom.winfo_height() <= win.rail.winfo_height()
        assert 0 < win._rail_shown < len(win._rail_top)
        for b in win._rail_top[:win._rail_shown]:
            assert b.winfo_y() + b.winfo_height() <= bottom.winfo_y() + 1
        assert win.send_btn.cget("compound") == "none" and win.input_hint.cget("text") == "Message…"
        win.root.geometry("1100x750+40+40")
        _pump(win, 0.6)
        assert win._rail_shown == len(win._rail_top) and win.send_btn.cget("compound") == "left"
        assert not win.errors, win.errors
    finally:
        win.close()

def _mock_activity_window():
    from unittest.mock import Mock
    from kaiyou.gui import KaiYouWindow

    win = object.__new__(KaiYouWindow)
    win.root = Mock()
    win.root.winfo_viewable.return_value = True
    win._closed = win._act_pending = False
    win._act_job = None
    win.kind = "activity"
    win.sidebar_on = True
    win.svc = Mock()
    win.act_text = Mock()
    win.bg = Mock()
    win._fill_activity = Mock()
    win._act_note = Mock()
    return win


def test_activity_single_flight_and_hidden_window():
    win = _mock_activity_window()
    for _ in range(10):
        win.refresh_activity()
    assert win.bg.call_count == 1
    win.bg.call_args.kwargs["err"](RuntimeError())
    win._act_note.assert_called_once()
    win.root.winfo_viewable.return_value = False
    win.refresh_activity()
    assert win.bg.call_count == 1
    win.root.winfo_viewable.return_value = True
    win.refresh_activity()
    assert win.bg.call_count == 2
    win.kind = "chats"
    win.bg.call_args.kwargs["then"]([])
    win._fill_activity.assert_not_called()
    assert not win._act_pending


def _mock_poll_window():
    from queue import Queue
    from unittest.mock import Mock
    from kaiyou.gui import KaiYouWindow

    win = object.__new__(KaiYouWindow)
    win.root = Mock()
    win.q = Queue()
    win.tr = Mock()
    win._closed = False
    win.cur = None
    win.streaming = False
    win._busy = 0
    win._last_render = 0
    return win


def test_poll_batches_backlog_in_fifo_order(monkeypatch):
    from kaiyou.ui import event_pump

    monkeypatch.setattr(event_pump, "monotonic", lambda: 0)
    win = _mock_poll_window()
    handled = []
    for item in range(70):
        win.q.put(("call", handled.append, item))

    win._poll()
    assert handled == list(range(64))
    delay, continuation = win.root.after.call_args.args
    assert 0 < delay < 30
    assert win._poll_id == win.root.after.return_value

    continuation()
    assert handled == list(range(70))
    win.root.after.assert_called_with(30, win._poll)
    win._poll()
    win.root.after.assert_called_with(250, win._poll)


def test_poll_yields_when_time_budget_expires(monkeypatch):
    from kaiyou.ui import event_pump

    now = 0.0
    monkeypatch.setattr(event_pump, "monotonic", lambda: now)
    win = _mock_poll_window()
    handled = []

    def handle(item):
        nonlocal now
        handled.append(item)
        now += 0.003

    for item in range(3):
        win.q.put(("call", handle, item))

    win._poll()
    assert handled == [0, 1]
    delay, continuation = win.root.after.call_args.args
    assert 0 < delay < 30

    continuation()
    assert handled == [0, 1, 2]
    win.root.after.assert_called_with(30, win._poll)


def test_poll_preserves_streaming_render_cadence(monkeypatch):
    from types import SimpleNamespace
    from kaiyou.ui import event_pump

    now = 0.05
    monkeypatch.setattr(event_pump, "monotonic", lambda: now)
    win = _mock_poll_window()
    win.streaming = True
    win.cur = SimpleNamespace(dirty=True, raw="text")

    win._poll()
    win.tr.render_body.assert_not_called()
    win.root.after.assert_called_with(30, win._poll)

    now = 0.07
    for _ in range(65):
        win.q.put(("call", None, None))
    win._poll()
    assert win.q.qsize() == 1
    win.tr.render_body.assert_called_once_with(win.cur, streaming=True)
    assert win._last_render == now

    win.cur.raw = "x" * 15000
    now = 0.18
    win._poll()
    assert win.tr.render_body.call_count == 1

    now = 0.33
    win._poll()
    assert win.tr.render_body.call_count == 2
    assert win._last_render == now


def test_poll_recovers_after_callback_error_and_stops_on_close():
    import pytest

    win = _mock_poll_window()
    win._busy = 2

    def fail(_):
        raise ValueError("callback")

    def close(_):
        win._closed = True

    win.q.put(("call", fail, None))
    win.q.put(("call", close, None))
    with pytest.raises(ValueError, match="callback"):
        win._poll()
    win.root.after.assert_called_once_with(30, win._poll)
    win._poll()
    assert win._closed
    assert win.root.after.call_count == 1


def test_pending_replies_preserve_fifo_order():
    from collections import deque
    from unittest.mock import Mock
    from kaiyou import gui

    win = Mock(cur=None, pending=deque(["first", "second"]))
    gui.KaiYouWindow._finish_reply(win)
    assert list(win.pending) == ["second"]
    win.root.after.call_args.args[1]()
    win.send.assert_called_once_with("first")
    gui.KaiYouWindow._finish_reply(win)
    win.root.after.call_args.args[1]()
    assert not win.pending
    assert [call.args[0] for call in win.send.call_args_list] == ["first", "second"]
