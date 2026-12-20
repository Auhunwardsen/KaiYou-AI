import os
import sys
import types

import pytest

from kaiyou import polite


def test_user_busy_reports_fullscreen_and_audio(monkeypatch):
    monkeypatch.setattr(polite, "_notification_state", lambda: 5)
    monkeypatch.setattr(polite, "fullscreen_app", lambda: "game.exe")
    assert "game.exe is fullscreen" == polite.user_busy()
    monkeypatch.setattr(polite, "fullscreen_app", lambda: None)
    monkeypatch.setattr(polite, "running_audio_app", lambda: "fl64.exe")
    assert "fl64.exe" in polite.user_busy() and "audio" in polite.user_busy()
    monkeypatch.setattr(polite, "running_audio_app", lambda: None)
    assert polite.user_busy() is None
    monkeypatch.setattr(polite, "_notification_state", lambda: 3)
    assert "game" in polite.user_busy()


def test_ok_to_work_waits_for_borderless_game(monkeypatch):
    monkeypatch.setattr(polite, "_notification_state", lambda: 5)
    monkeypatch.setattr(polite, "fullscreen_app", lambda: "game.exe")
    polite._cache["t"] = 0
    ok, why = polite.ok_to_work(cache_seconds=0)
    assert not ok and "game.exe is fullscreen" in why
    polite._cache["t"] = 0


def test_fullscreen_app_is_safe_to_call():
    assert polite.fullscreen_app() is None or isinstance(polite.fullscreen_app(), str)


class _Call:
    """Like a ctypes function: callable, with a settable restype."""
    def __call__(self, *args):
        return 1


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
@pytest.mark.parametrize("name, want", [("explorer.exe", None), ("game.exe", "game.exe")])
def test_windows_overlays_are_not_a_fullscreen_app(monkeypatch, name, want):
    psutil = pytest.importorskip("psutil")

    class User32:
        """A borderless foreground window that covers a 1920x1080 screen."""
        GetForegroundWindow = MonitorFromWindow = _Call()
        GetWindowLongW = staticmethod(lambda h, index: 0)
        GetClassNameW = GetWindowThreadProcessId = staticmethod(lambda *a: 1)

        def GetWindowRect(self, h, ref):
            ref._obj.r, ref._obj.b = 1920, 1080
            return 1

        def GetMonitorInfoW(self, mon, ref):
            ref._obj.rcMonitor.r, ref._obj.rcMonitor.b = 1920, 1080
            return 1

    monkeypatch.setattr(polite.ctypes, "windll", types.SimpleNamespace(user32=User32()))
    monkeypatch.setattr(psutil, "Process", lambda pid: types.SimpleNamespace(name=lambda: name))
    assert polite.fullscreen_app() == want


def test_x11_state_is_fullscreen():
    assert polite.x11_state_is_fullscreen("_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN")
    assert polite.x11_state_is_fullscreen("_NET_WM_STATE(ATOM) = _NET_WM_STATE_ABOVE, _NET_WM_STATE_FULLSCREEN")
    assert not polite.x11_state_is_fullscreen("_NET_WM_STATE(ATOM) = _NET_WM_STATE_MAXIMIZED_VERT")
    assert not polite.x11_state_is_fullscreen("_NET_WM_STATE:  not found.")
    assert not polite.x11_state_is_fullscreen(None)


def _fake_xprop(active, info):
    def run(args):
        if args[0] == "-root":
            return active
        return info
    return run


def test_x11_fullscreen_app_names_the_game(monkeypatch):
    import psutil
    monkeypatch.setattr(psutil, "Process", lambda pid: types.SimpleNamespace(name=lambda: "game"))
    info = ('_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN\n_NET_WM_PID(CARDINAL) = 4242\n'
            'WM_CLASS(STRING) = "game", "Game"\n')
    run = _fake_xprop("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x3a00007\n", info)
    assert polite.x11_fullscreen_app(run=run) == "game"


def test_x11_fullscreen_app_is_none_when_unsure(monkeypatch):
    info = '_NET_WM_STATE(ATOM) = _NET_WM_STATE_FULLSCREEN\n_NET_WM_PID(CARDINAL) = %d\n' % os.getpid()
    ok = "_NET_ACTIVE_WINDOW(WINDOW): window id # 0x3a00007\n"
    assert polite.x11_fullscreen_app(run=_fake_xprop(ok, info)) is None  # our own window
    assert polite.x11_fullscreen_app(run=_fake_xprop("_NET_ACTIVE_WINDOW(WINDOW): window id # 0x0\n", info)) is None
    assert polite.x11_fullscreen_app(run=_fake_xprop("garbage", info)) is None
    assert polite.x11_fullscreen_app(run=_fake_xprop(ok, "_NET_WM_STATE(ATOM) = _NET_WM_STATE_ABOVE\n")) is None

    def boom(args):
        raise OSError("no xprop")
    assert polite.x11_fullscreen_app(run=boom) is None
    monkeypatch.delenv("DISPLAY", raising=False)
    polite._x11_cache.update(t=None, val=None)
    assert polite.x11_fullscreen_app() is None


def test_fullscreen_app_uses_x11_on_linux_and_none_on_mac(monkeypatch):
    monkeypatch.setattr(polite, "x11_fullscreen_app", lambda *a, **k: "game")
    monkeypatch.setattr(polite.sys, "platform", "linux")
    assert polite.fullscreen_app() == "game"
    monkeypatch.setattr(polite.sys, "platform", "darwin")
    monkeypatch.setattr(polite, "IS_WIN", False)
    assert polite.fullscreen_app() is None
