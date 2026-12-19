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
    from nova import create, gui
    create.startup_check = lambda: ""
    svc = FakeService()
    svc.settings_db["gui"] = dict(gui_cfg or {})
    root = tk.Tk()
    root.attributes("-alpha", 0)
    root.overrideredirect(True)
    win = gui.NovaWindow(svc, root)
    root.geometry(size)
    _pump(win, 0.5)
    return win, svc


def _pump(win, secs):
    end = time.time() + secs
    while time.time() < end:
        win.root.update()
        time.sleep(0.01)


def _skip_unless_tk():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        import pytest
        pytest.skip("tkinter not available in this Python")
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display")


def test_sidebar_splitter_saves_and_restores():
    """NovaWindow sidebar splitter: limits, saved width, restore."""
    _skip_unless_tk()
    os.environ["NOVA_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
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


def test_saved_geometry_off_screen_is_pulled_back():
    _skip_unless_tk()
    os.environ["NOVA_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    import tkinter as tk
    from fake_service import FakeService
    from nova import create, gui, winplace
    create.startup_check = lambda: ""
    svc = FakeService()
    svc.settings_db["gui"] = {"geometry": "1100x750+-9000+-9000"}
    root = tk.Tk()
    root.attributes("-alpha", 0)
    root.overrideredirect(True)
    win = gui.NovaWindow(svc, root)
    try:
        _pump(win, 0.3)
        mons = winplace.monitor_work_areas(root)
        w, h, x, y = winplace.parse_geometry(root.geometry())
        assert any(m[0] <= x <= m[0] + m[2] - 100 and m[1] <= y <= m[1] + m[3] - 32 for m in mons), (root.geometry(), mons)
    finally:
        win.close()


def test_theme_choice_applies_and_saves():
    """NovaWindow builds with the saved theme; Settings offers System/Dark/Light and saves the choice."""
    _skip_unless_tk()
    os.environ["NOVA_HOME"] = tempfile.mkdtemp(prefix="kaiyou_ui_")
    from nova import gui, theme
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
