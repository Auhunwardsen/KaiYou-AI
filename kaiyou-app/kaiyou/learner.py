"""Learning while idle, and the small learner that can stay after the Hub closes (Windows, off by default).

The Hub closes completely. If the user switched it on, one separate process then runs the same idle steps with a tray
icon that shows what it is doing and offers Open, Pause and Quit. It never starts Ollama, it waits for games, audio
work, battery and a busy PC like the Hub does, and it leaves when a Hub opens. Without its icon it does not run.
"""
import os
from pathlib import Path
import subprocess
import sys
import time

from kaiyou import config, owned

SETTING = "learn_after_close"
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def idle_steps(svc):
    """What KaiYou learns by itself when the PC is free: the same list in the Hub and after closing."""
    from kaiyou import absorb, explorer, study, web_index, webmind

    def blackhole():
        news = absorb.on_idle(svc)
        if news:
            svc.brain.log_activity("blackhole", news)

    return [lambda: study.refresh_watched(svc),
            blackhole,
            lambda: webmind.on_idle(svc) if config.Config().get("web_learning") else None,
            lambda: explorer.on_idle(svc),
            lambda: web_index.refresh(svc)]


def _file(name):
    return config.path("data", name)


def _lease():
    return owned.lease(_file("learner.lock"))


def launch():
    """Start the learner after the Hub has closed, if the user switched it on. True if started."""
    if sys.platform != "win32" or not config.Config().get(SETTING):
        return False
    try:  # not tracked on purpose: it outlives the Hub, and its own icon is how the user stops it
        subprocess.Popen([sys.executable, "-B", "-m", "kaiyou.learner", str(os.getpid())],
                         cwd=str(Path(__file__).resolve().parents[1]), stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        return True
    except OSError:
        return False


def ask_to_leave(timeout=10.0):
    """Called by an opening Hub: let the learner save and end first. True if none is left."""
    end, asked = time.monotonic() + timeout, False
    while True:
        with _lease() as free:
            if free:
                break
        if not asked:
            Path(_file("learner.stop")).touch()
            asked = True
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    if asked:
        Path(_file("learner.stop")).unlink(missing_ok=True)
    return True


def hub_open(ignore_pid=0):
    """True if a Hub on this profile reported itself in the last 20 seconds and still exists."""
    try:
        status = Path(_file("center.status"))
        pid = int(status.read_text(encoding="ascii").split()[0])
        if pid == ignore_pid or time.time() - status.stat().st_mtime > 20:
            return False
        import psutil
        return psutil.pid_exists(pid)
    except (OSError, ValueError, IndexError, ImportError):
        return False


def state_text(brain):
    if brain.paused:
        return "Paused"
    return brain.working_on or brain.waiting_for or "Waiting for the PC to be free"


class TrayWindow:
    """A hidden window that owns the icon, its menu and a one-second tick."""

    def __init__(self, brain, tick, open_hub):
        import ctypes as c
        from ctypes import wintypes as w
        from kaiyou.hub_desktop import TRAY_EVENT, Tray
        self.brain = brain
        user, kernel = c.WinDLL("user32", use_last_error=True), c.WinDLL("kernel32", use_last_error=True)
        self.user, self.c, self.w = user, c, w
        handle, result = w.HANDLE, c.c_ssize_t
        proc_type = c.WINFUNCTYPE(result, w.HWND, w.UINT, w.WPARAM, w.LPARAM)

        class WindowClass(c.Structure):
            _fields_ = [("style", w.UINT), ("proc", proc_type), ("extra", c.c_int), ("window_extra", c.c_int),
                        ("instance", handle), ("icon", handle), ("cursor", handle), ("brush", handle),
                        ("menu", w.LPCWSTR), ("name", w.LPCWSTR)]

        kernel.GetModuleHandleW.argtypes, kernel.GetModuleHandleW.restype = [w.LPCWSTR], handle
        user.RegisterClassW.argtypes = [c.POINTER(WindowClass)]
        user.DefWindowProcW.argtypes, user.DefWindowProcW.restype = [w.HWND, w.UINT, w.WPARAM, w.LPARAM], result
        user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int, c.c_int, c.c_int,
                                         w.HWND, handle, handle, c.c_void_p]
        user.CreateWindowExW.restype = w.HWND
        user.SetTimer.argtypes = [w.HWND, c.c_size_t, w.UINT, c.c_void_p]
        user.DestroyWindow.argtypes = user.SetForegroundWindow.argtypes = [w.HWND]
        user.CreatePopupMenu.restype = handle
        user.AppendMenuW.argtypes = [handle, w.UINT, c.c_size_t, w.LPCWSTR]
        user.TrackPopupMenu.argtypes = [handle, w.UINT, c.c_int, c.c_int, c.c_int, w.HWND, c.c_void_p]
        user.DestroyMenu.argtypes = [handle]
        user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
        taskbar_created = user.RegisterWindowMessageW("TaskbarCreated")

        def proc(hwnd, msg, wp, lp):
            try:
                if msg == TRAY_EVENT:
                    if lp == 0x0202:  # left click
                        open_hub()
                    elif lp == 0x0205:  # right click
                        self.menu(open_hub)
                    return 0
                if msg == 0x0113:  # timer
                    self.tray.set_tip(f"KaiYou is learning\n{state_text(brain)}")
                    if not tick():
                        user.PostQuitMessage(0)
                    return 0
                if msg == taskbar_created:  # Explorer restarted and lost every icon
                    if not self.tray.add():
                        user.PostQuitMessage(0)
                    return 0
                if msg == 0x0002:
                    user.PostQuitMessage(0)
                    return 0
            except Exception:
                user.PostQuitMessage(0)  # never keep running without a working icon
                return 0
            return user.DefWindowProcW(hwnd, msg, wp, lp)

        self._proc = proc_type(proc)  # Windows keeps the pointer, so this must stay referenced
        module = kernel.GetModuleHandleW(None)
        self._class = WindowClass(0, self._proc, 0, 0, module, None, None, None, None, "KaiYouLearner")
        user.RegisterClassW(c.byref(self._class))
        self.hwnd = user.CreateWindowExW(0, "KaiYouLearner", "KaiYou learner", 0, 0, 0, 0, 0, None, None, module, None)
        if not self.hwnd:
            raise OSError("Windows could not create the learner window")
        try:
            self.tray = Tray(self.hwnd, "KaiYou is learning")
        except OSError:
            user.DestroyWindow(self.hwnd)
            raise
        user.SetTimer(self.hwnd, 1, 1000, None)

    def menu(self, open_hub):
        user = self.user
        point = self.w.POINT()
        user.GetCursorPos(self.c.byref(point))
        menu = user.CreatePopupMenu()
        try:
            user.AppendMenuW(menu, 2, 0, state_text(self.brain).replace("&", "&&"))  # greyed status line
            user.AppendMenuW(menu, 0x800, 0, None)
            user.AppendMenuW(menu, 0, 1, "Open KaiYou")
            user.AppendMenuW(menu, 0, 2, "Resume learning" if self.brain.paused else "Pause learning")
            user.AppendMenuW(menu, 0, 3, "Quit")
            user.SetForegroundWindow(self.hwnd)  # so a click elsewhere closes the menu
            choice = user.TrackPopupMenu(menu, 0x0182, point.x, point.y, 0, self.hwnd, None)
            user.PostMessageW(self.hwnd, 0, 0, 0)
        finally:
            user.DestroyMenu(menu)
        self.choose(choice, open_hub)

    def choose(self, choice, open_hub):
        if choice == 1:
            open_hub()
        elif choice == 2:
            self.brain.paused = not self.brain.paused
        elif choice == 3:
            self.user.PostQuitMessage(0)

    def run(self):
        msg = self.w.MSG()
        while self.user.GetMessageW(self.c.byref(msg), None, 0, 0) > 0:
            self.user.DispatchMessageW(self.c.byref(msg))

    def close(self):
        self.tray.close()
        self.user.DestroyWindow(self.hwnd)


def open_hub():
    subprocess.Popen([sys.executable, "-B", "-m", "kaiyou.live_center"],
                     cwd=str(Path(__file__).resolve().parents[1]), creationflags=NO_WINDOW)


def main(hub_pid=0):
    if sys.platform != "win32":
        return 1
    config.ensure_dirs()
    with _lease() as mine:
        if not mine or hub_open(hub_pid):
            return 0
        stop = Path(_file("learner.stop"))
        stop.unlink(missing_ok=True)
        from kaiyou.service import KaiYouService
        svc = KaiYouService(start_workers=False)
        try:
            svc.brain.unattended = True
            svc.brain.idle_hooks = idle_steps(svc)
            window = TrayWindow(svc.brain, lambda: not stop.exists() and not hub_open(hub_pid), open_hub)
            try:
                if svc.store.kv_get("learner_explained") != "yes":
                    svc.store.kv_set("learner_explained", "yes")
                    window.tray.notify("KaiYou is still learning", "Right-click this icon to pause or quit.")
                svc.brain.start()
                window.run()
            finally:
                window.close()
        finally:
            svc.shutdown()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 0))
