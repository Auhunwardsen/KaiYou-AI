"""Tray icon and minimized-reply alerts (hub_desktop.py), tested with fakes for Tk and the Win32 calls.

No real tray icon is added, no drag-and-drop hook is installed and no window is created.
"""
import ctypes
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from kaiyou import gui as gui_mod
from kaiyou import hub_desktop as desk
from kaiyou import live_center, owned


class FakeStore:
    def __init__(self):
        self.values = {}

    def kv_get(self, key, default=None):
        return self.values.get(key, default)

    def kv_set(self, key, value):
        self.values[key] = value


class FakeVar:
    def __init__(self, master=None, value=False):
        self._value = value

    def get(self):
        return self._value

    def set(self, value):
        self._value = value


@pytest.fixture
def window_hooks(monkeypatch):
    """Stand-ins for the Win32 drag-and-drop hook and its cleanup. A non-empty list means drops are available."""
    def enable_dnd(self):
        self._dnd = [(0, 0, None, Mock())]

    cleanup = Mock()
    monkeypatch.setattr(gui_mod.KaiYouWindow, "_enable_dnd", enable_dnd)
    monkeypatch.setattr(gui_mod.KaiYouWindow, "_win_cleanup", cleanup)
    monkeypatch.setattr(desk, "tk", SimpleNamespace(BooleanVar=FakeVar))
    return cleanup


@pytest.fixture
def tray_class(monkeypatch):
    fake = Mock(name="Tray")
    monkeypatch.setattr(desk, "Tray", fake)
    return fake


def make_windows(store_values=None):
    store = FakeStore()
    store.values.update(store_values or {})
    root = MagicMock()
    root.after.return_value = "job-1"
    root.wm_frame.return_value = "0x1234"
    root.state.return_value = "normal"
    hub = SimpleNamespace(win=root, svc=SimpleNamespace(store=store), board=MagicMock(), apps={},
                          navigate=Mock(), menu_error=None)
    menu = Mock()
    windows = desk.Windows(hub, menu)
    return SimpleNamespace(windows=windows, hub=hub, root=root, store=store, menu=menu)


def test_tray_is_off_by_default(window_hooks, tray_class):
    env = make_windows()
    assert env.windows.enabled.get() is False
    assert env.windows.icon is None
    tray_class.assert_not_called()
    assert "tray_enabled" not in env.store.values
    options = env.menu.add_checkbutton.call_args_list[0].kwargs
    assert options["label"] == "Tray icon and minimized reply alerts"
    assert options["variable"].get() is False


def test_desktop_menu_has_no_post_close_learning_toggle(window_hooks, tray_class):
    env = make_windows()
    env.menu.add_checkbutton.assert_called_once()
    assert env.menu.add_checkbutton.call_args.kwargs["label"] == "Tray icon and minimized reply alerts"


def test_live_center_learns_only_during_app_lifetime(monkeypatch, tmp_path):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setenv("KAIYOU_FL_HOME", str(tmp_path / "FL Companion"))
    root = MagicMock()
    board = MagicMock()
    service = SimpleNamespace(
        store=FakeStore(), brain=Mock(), cfg={"learn_after_close": True}, shutdown=Mock()
    )
    legacy_cleanup, post_close_launch = Mock(), Mock()
    idle_steps = Mock(return_value=[])
    model_adopt, model_start = Mock(), Mock()
    jobs, hub, placement = Mock(), Mock(), Mock()

    monkeypatch.setattr(live_center, "KaiYouService", Mock(return_value=service))
    monkeypatch.setattr(live_center, "GuideWorkers", Mock(return_value=jobs))
    monkeypatch.setattr(live_center, "Hub", Mock(return_value=hub))
    monkeypatch.setattr(live_center, "_HubPlacement", Mock(return_value=placement))
    monkeypatch.setattr(live_center, "tk", SimpleNamespace(Tk=Mock(return_value=root)))
    monkeypatch.setattr(live_center, "ttk", SimpleNamespace(Style=Mock()))
    monkeypatch.setattr(live_center.LearningDashboard, "show", Mock(return_value=board))
    monkeypatch.setattr(live_center.winplace, "dpi_aware", Mock())
    monkeypatch.setattr(live_center.learner, "ask_to_leave", legacy_cleanup)
    monkeypatch.setattr(live_center.learner, "idle_steps", idle_steps)
    monkeypatch.setattr(live_center.learner, "launch", post_close_launch)
    monkeypatch.setattr(owned, "adopt_ollama", model_adopt)
    monkeypatch.setattr(owned, "start_ollama", model_start)
    root.mainloop.side_effect = lambda: board.win.protocol.call_args.args[1]()

    live_center.main()

    legacy_cleanup.assert_called_once_with()
    idle_steps.assert_called_once_with(service)
    service.brain.start.assert_called_once_with()
    jobs.thread.start.assert_called_once_with()
    placement.save.assert_called_once_with()
    hub.close.assert_called_once_with()
    board.close.assert_called_once_with()
    root.destroy.assert_called_once_with()
    jobs.close.assert_called_once_with()
    service.shutdown.assert_called_once_with()
    post_close_launch.assert_not_called()
    model_adopt.assert_not_called()
    model_start.assert_not_called()


def test_turning_the_tray_on_adds_one_icon_and_remembers_it(window_hooks, tray_class):
    icon = Mock(name="icon")
    tray_class.return_value = icon
    env = make_windows()
    env.windows.enabled.set(True)
    env.windows.toggle()
    tray_class.assert_called_once_with(0x1234)
    assert env.windows.icon is icon
    assert env.store.values["tray_enabled"] == "1"


def test_turning_the_tray_off_removes_the_icon(window_hooks, tray_class):
    icon = Mock(name="icon")
    tray_class.return_value = icon
    env = make_windows()
    env.windows.enabled.set(True)
    env.windows.toggle()
    env.windows.enabled.set(False)
    env.windows.toggle()
    icon.close.assert_called_once()
    assert env.windows.icon is None
    assert env.store.values["tray_enabled"] == "0"


def test_tray_enabled_at_startup_is_restored(window_hooks, tray_class):
    tray_class.return_value = Mock(name="icon")
    env = make_windows({"tray_enabled": "1"})
    assert env.windows.enabled.get() is True
    tray_class.assert_called_once_with(0x1234)


def test_failed_tray_turns_the_option_back_off(window_hooks, tray_class):
    env = make_windows()
    env.windows._dnd = []  # drag-and-drop hook unavailable, so the tray cannot be built
    env.windows.enabled.set(True)
    env.windows.toggle()
    tray_class.assert_not_called()
    assert env.windows.enabled.get() is False
    env.hub.board.win.bell.assert_called_once()
    assert "Window events unavailable" in env.hub.menu_error
    assert env.store.values["tray_enabled"] == "0"


def test_closing_the_hub_removes_the_icon_and_stops_polling(window_hooks, tray_class):
    icon = Mock(name="icon")
    tray_class.return_value = icon
    env = make_windows()
    env.windows.enabled.set(True)
    env.windows.toggle()
    env.windows.close()
    icon.close.assert_called_once()
    env.root.after_cancel.assert_called_with("job-1")
    window_hooks.assert_called_once_with(env.windows)


def test_close_clears_the_icon_reference(window_hooks, tray_class):
    tray_class.return_value = Mock(name="icon")
    env = make_windows()
    env.windows.enabled.set(True)
    env.windows.toggle()
    env.windows.close()
    assert env.windows.icon is None


def test_poll_imports_dropped_files_and_restores_the_window(window_hooks, tray_class):
    env = make_windows()
    env.windows.q.put(("drop", ["a.txt"]))
    env.windows.q.put(("restore", None))
    env.windows.poll()
    env.hub.navigate.assert_called_with("chat")
    env.hub.navigate.return_value.import_files.assert_called_once_with(["a.txt"])
    env.root.deiconify.assert_called_once()
    env.root.lift.assert_called_once()
    env.root.after.assert_called_with(250, env.windows.poll)


@pytest.mark.parametrize("state, notified", [("iconic", True), ("normal", False)])
def test_reply_finished_alerts_only_while_minimized(window_hooks, tray_class, state, notified):
    icon = Mock(name="icon")
    tray_class.return_value = icon
    env = make_windows()
    env.windows.enabled.set(True)
    env.windows.toggle()
    env.hub.apps["chat"] = SimpleNamespace(streaming=True)
    env.windows.poll()  # reply is in progress
    env.hub.apps["chat"].streaming = False
    env.root.state.return_value = state
    env.windows.poll()  # reply just finished
    assert icon.notify.called is notified


@pytest.mark.skipif(sys.platform != "win32", reason="the tray talks to Windows through ctypes")
def test_tray_adds_notifies_and_removes_its_icon(monkeypatch):
    user = SimpleNamespace(LoadImageW=Mock(return_value=77), DestroyIcon=Mock())
    shell = SimpleNamespace(Shell_NotifyIconW=Mock(return_value=1))
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, use_last_error=False: {"user32": user, "shell32": shell}[name])
    tray = desk.Tray(1234)
    shell.Shell_NotifyIconW.assert_called_once()
    assert shell.Shell_NotifyIconW.call_args.args[0] == 0  # add
    assert tray.data.window == 1234
    tray.notify()
    assert shell.Shell_NotifyIconW.call_args.args[0] == 1  # modify, show balloon
    assert tray.data.flags == 16
    tray.close()
    assert shell.Shell_NotifyIconW.call_args.args[0] == 2  # delete
    user.DestroyIcon.assert_called_once_with(77)


@pytest.mark.skipif(sys.platform != "win32", reason="the tray talks to Windows through ctypes")
def test_tray_failure_frees_the_loaded_icon(monkeypatch):
    user = SimpleNamespace(LoadImageW=Mock(return_value=77), DestroyIcon=Mock())
    shell = SimpleNamespace(Shell_NotifyIconW=Mock(return_value=0))
    monkeypatch.setattr(ctypes, "WinDLL", lambda name, use_last_error=False: {"user32": user, "shell32": shell}[name])
    with pytest.raises(OSError, match="could not add"):
        desk.Tray(1234)
    user.DestroyIcon.assert_called_once_with(77)
