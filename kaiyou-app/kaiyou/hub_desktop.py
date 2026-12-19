"""Platform events for the shared Hub window. Native callbacks only enqueue work."""
import queue
import sys
import tkinter as tk
from pathlib import Path

TRAY_EVENT = 0x8000 + 73


def install(hub, menu):
    if sys.platform == "win32":
        hub.desktop = Windows(hub, menu)
    elif sys.platform == "darwin":
        hub.win.createcommand("::tk::mac::OpenDocument",
                              lambda *paths: hub.navigate("chat").import_files(paths))


class Windows:
    def __init__(self, hub, menu):
        from kaiyou.gui import KaiYouWindow
        self.root, self.hub = hub.win, hub
        self.q = queue.SimpleQueue()
        self._dnd, self._hk_tid = [], None
        self.tray_event = TRAY_EVENT
        self.icon = None
        self.streaming = False
        self.enabled = tk.BooleanVar(self.root, hub.svc.store.kv_get("tray_enabled", "0") == "1")
        menu.add_checkbutton(label="Tray icon and minimized reply alerts",
                             variable=self.enabled, command=self.toggle)
        self.after_close = tk.BooleanVar(self.root, bool(hub.svc.cfg.get("learn_after_close")))
        menu.add_checkbutton(label="Keep learning after closing (stays in the tray)", variable=self.after_close,
                             command=lambda: hub.svc.cfg.set("learn_after_close", bool(self.after_close.get())))
        KaiYouWindow._enable_dnd(self)
        if self.enabled.get():
            self.toggle()
        self.job = self.root.after(250, self.poll)

    def toggle(self):
        if self.icon:
            self.icon.close()
            self.icon = None
        if self.enabled.get():
            try:
                if not self._dnd:
                    raise OSError("Window events unavailable")
                self.icon = Tray(int(self.root.wm_frame(), 16))
            except OSError as exc:
                self.enabled.set(False)
                self.hub.board.win.bell()
                self.hub.menu_error = str(exc)
        self.hub.svc.store.kv_set("tray_enabled", "1" if self.enabled.get() else "0")

    def poll(self):
        try:
            while not self.q.empty():
                kind, paths = self.q.get_nowait()
                if kind == "drop":
                    self.hub.navigate("chat").import_files(paths)
                elif kind == "restore":
                    self.root.deiconify()
                    self.root.lift()
            busy = getattr(self.hub.apps.get("chat"), "streaming", False)
            if self.icon and self.streaming and not busy and self.root.state() == "iconic":
                self.icon.notify()
            self.streaming = busy
        finally:
            self.job = self.root.after(250, self.poll)

    def close(self):
        from kaiyou.gui import KaiYouWindow
        self.root.after_cancel(self.job)
        if self.icon:
            self.icon.close()
            self.icon = None
        KaiYouWindow._win_cleanup(self)


class Tray:
    def __init__(self, hwnd, tip="KaiYou Hub"):
        import ctypes as c
        from ctypes import wintypes as w

        class IconData(c.Structure):
            _fields_ = [("size", w.DWORD), ("window", w.HWND), ("id", w.UINT),
                        ("flags", w.UINT), ("message", w.UINT), ("icon", w.HICON),
                        ("tip", w.WCHAR * 128), ("state", w.DWORD), ("mask", w.DWORD),
                        ("info", w.WCHAR * 256), ("timeout", w.UINT),
                        ("title", w.WCHAR * 64), ("info_flags", w.DWORD),
                        ("guid", c.c_byte * 16), ("balloon", w.HICON)]

        user = c.WinDLL("user32", use_last_error=True)
        self.send = c.WinDLL("shell32", use_last_error=True).Shell_NotifyIconW
        self.send.argtypes = [w.DWORD, c.POINTER(IconData)]
        self.destroy = user.DestroyIcon
        self.destroy.argtypes = [w.HICON]
        load = user.LoadImageW
        load.argtypes = [w.HINSTANCE, w.LPCWSTR, w.UINT, c.c_int, c.c_int, w.UINT]
        load.restype = w.HICON
        icon = load(None, str(Path(__file__).parent / "assets" / "kaiyou.ico"), 1, 0, 0, 0x50)
        self.data = IconData(c.sizeof(IconData), hwnd, 1, 7, TRAY_EVENT, icon, tip)
        if not icon or not self.add():
            if icon:
                self.destroy(icon)
            raise OSError("Windows could not add the KaiYou icon")

    def add(self):
        self.data.flags = 7
        return bool(self.send(0, self.data))

    def set_tip(self, text):
        if text[:127] != self.data.tip:
            self.data.flags, self.data.tip = 4, text[:127]
            self.send(1, self.data)

    def notify(self, title="KaiYou Hub", text="Chat processing finished. Open KaiYou to review."):
        self.data.flags = 16
        self.data.title, self.data.info = title, text
        self.send(1, self.data)

    def close(self):
        self.send(2, self.data)
        self.destroy(self.data.icon)
