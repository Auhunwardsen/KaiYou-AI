import sys
import types

import pytest

from nova import polite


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
