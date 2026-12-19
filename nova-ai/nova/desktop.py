"""Operating system integration: desktop notifications and a tray icon. Standard library only; nothing starts on
import. Both are meant to be wired into the Hub window by the caller.

notify(title, text) -> bool
---------------------------
Shows a desktop notification with what each system ships with:
  * Windows: a balloon (shown as a toast on Windows 10/11) from a tray icon. If a Tray is showing, that icon is used;
    otherwise a temporary icon is added for NOTIFY_LINGER_S seconds and removed again.
  * macOS: `osascript`. The message is passed as arguments (argv) to a fixed script, never built into script text.
  * Linux: `notify-send` when it is installed.
Never raises, never blocks the caller (the work runs on a short-lived daemon thread). The return value says whether
the notification was accepted for delivery: False when it is empty, rate limited (at most one every
MIN_INTERVAL_S seconds), or no backend exists. It is also silent, with the owner never told, while nova.polite
says the owner is gaming, in a fullscreen app or making music; that check runs on the worker thread (it may spawn a
process), so in that case notify() has already returned True. True does not prove the system displayed it.

Tray(tooltip, on_open, on_quit, menu=(), *, post)
-------------------------------------------------
Windows only. `Tray.available` is True only on Windows; on macOS and Linux it is False and every method is a harmless
no-op (show() returns False, notify() uses osascript / notify-send instead of a tray icon). The tray is meant to be
off by default; the caller decides when to call show().
  * `menu`: list of (label, callable) entries shown between "Open" and "Quit" in the right click menu.
  * `post(fn)`: REQUIRED keyword. The tray runs on its own thread and never calls your callbacks itself: it hands
    each one to `post`, which must run it on the UI thread (for Tk: `lambda fn: root.after(0, fn)` is NOT safe from
    another thread; use a queue the UI loop drains, as gui.py does with self.q). A ValueError is raised at
    construction if `post` is missing.
  * `.show()` starts the thread and adds the icon (assets/kaiyou.ico, nova/assets/kaiyou.ico); returns True when the
    icon is up, False otherwise (not Windows, or it failed). Calling it twice is harmless.
  * `.close()` always removes the icon and ends the thread, also when called twice or when the thread is stuck. It
    is also run at interpreter exit so no icon is left behind.
  * Left click calls on_open; right click shows the menu (Open, your entries, Quit; Quit calls on_quit). If
    Explorer restarts (TaskbarCreated), the icon is added again.
  * `.balloon(title, text)` shows a balloon on this tray's icon (used by notify()).

Decision logic (rate limit, message sanitizing, osascript / notify-send argument lists, tray click decoding and the
menu plan) is in plain functions that are tested without any window.
"""
from __future__ import annotations

import atexit
import os
import shutil
import subprocess
import sys
import threading
import time
import weakref

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"

APP_NAME = "KaiYou"
MIN_INTERVAL_S = 10.0
NOTIFY_LINGER_S = 6.0      # how long a temporary tray icon stays so the balloon can show
MAX_TITLE = 63             # NOTIFYICONDATAW.szInfoTitle holds 64 UTF-16 units including the terminator
MAX_TEXT = 255             # szInfo holds 256
MAX_TIP = 127              # szTip holds 128

# Windows messages
WM_DESTROY = 0x0002
WM_TIMER = 0x0113
WM_LBUTTONUP = 0x0202
WM_LBUTTONDBLCLK = 0x0203
WM_RBUTTONUP = 0x0205
WM_CONTEXTMENU = 0x007B
WM_APP = 0x8000
WM_TRAY = WM_APP + 1       # callback message of the icon
WM_CMD_QUIT = WM_APP + 2   # close request from another thread
WM_CMD_BALLOON = WM_APP + 3
WM_CMD_TIMER = 1


# --------------------------------------------------------------------------- #
# Pure functions
# --------------------------------------------------------------------------- #


def clean_text(value, limit, default=""):
    """Plain text for a notification: control characters become spaces, ends trimmed, cut to `limit` characters."""
    text = "" if value is None else str(value)
    text = "".join(" " if (ord(c) < 32 or ord(c) == 127) else c for c in text)
    text = " ".join(text.split())
    if len(text) > limit:
        text = text[:max(0, limit - 1)].rstrip() + "\u2026"
    return text or default


def utf16_safe(text, limit):
    """Cut `text` so it needs at most `limit` UTF-16 code units (Windows fixed-size buffers count those)."""
    out, units = [], 0
    for ch in text:
        n = 2 if ord(ch) > 0xFFFF else 1
        if units + n > limit:
            break
        out.append(ch)
        units += n
    return "".join(out)


def should_notify(now, last_sent, busy_reason, min_interval=MIN_INTERVAL_S):
    """(allowed, why). `last_sent` is the monotonic time of the last notification or None."""
    if last_sent is not None and now - last_sent < min_interval:
        return False, "rate limited"
    if busy_reason:
        return False, "owner is busy: " + str(busy_reason)
    return True, "ok"


def mac_notify_argv(title, text):
    """osascript command line. The script is fixed text; title and message travel as arguments (item 1 and 2 of
    argv), so no message content can ever become script code. A leading "-" is shielded so it is not read as an option."""
    t = clean_text(title, 120, APP_NAME)
    m = clean_text(text, 500)
    if t.startswith("-"):
        t = " " + t
    if m.startswith("-"):
        m = " " + m
    return ["osascript",
            "-e", "on run argv",
            "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
            "-e", "end run",
            t, m]


def linux_notify_argv(title, text, exe="notify-send"):
    """notify-send command line; `--` stops option parsing so a message starting with "-" stays a message."""
    return [exe, "--app-name=" + APP_NAME, "--", clean_text(title, 120, APP_NAME), clean_text(text, 500)]


def tray_action(lparam):
    """What a tray callback means: "open" (left click), "menu" (right click) or None. For the legacy (version 0)
    callback the mouse message is in the low word of lParam."""
    msg = int(lparam) & 0xFFFF
    if msg in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
        return "open"
    if msg in (WM_RBUTTONUP, WM_CONTEXTMENU):
        return "menu"
    return None


def build_menu_plan(entries, open_label="Open", quit_label="Quit"):
    """Right click menu as a list of (id, label, kind). kind is "open", "item", "quit" or "sep" (label None, id 0).
    Entries that are not (label, callable) pairs are dropped. ids start at 1 and are what TrackPopupMenu returns."""
    plan = [(1, open_label, "open")]
    custom = []
    for entry in entries or ():
        try:
            label, fn = entry
        except (TypeError, ValueError):
            continue
        if callable(fn) and isinstance(label, str) and label.strip():
            custom.append((clean_text(label, 80), fn))
    if custom:
        plan.append((0, None, "sep"))
    next_id = 2
    for label, _fn in custom:
        plan.append((next_id, label, "item"))
        next_id += 1
    plan.append((0, None, "sep"))
    plan.append((next_id, quit_label, "quit"))
    return plan


def find_icon(base=None):
    """Path of kaiyou.ico: <repo>/assets, then nova/assets; None when missing."""
    here = os.path.dirname(os.path.abspath(__file__))
    for folder in ([base] if base else []) + [os.path.join(os.path.dirname(here), "assets"),
                                               os.path.join(here, "assets")]:
        path = os.path.join(folder, "kaiyou.ico")
        if os.path.isfile(path):
            return path
    return None


# --------------------------------------------------------------------------- #
# Windows: tray host (one hidden window on one thread)
# --------------------------------------------------------------------------- #

_W = {}  # lazily built Win32 namespace


def _win32():
    """Declare the Win32 structures and signatures once. Private DLL objects, so other modules' use of
    ctypes.windll is not affected. Only called on Windows."""
    if _W:
        return _W
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.WinDLL("user32")
    shell32 = ctypes.WinDLL("shell32")
    kernel32 = ctypes.WinDLL("kernel32")
    lresult = ctypes.c_ssize_t
    wndproc = ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

    class WNDCLASSW(ctypes.Structure):
        _fields_ = [("style", wintypes.UINT), ("lpfnWndProc", wndproc), ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int), ("hInstance", wintypes.HINSTANCE), ("hIcon", wintypes.HICON),
                    ("hCursor", wintypes.HANDLE), ("hbrBackground", wintypes.HBRUSH),
                    ("lpszMenuName", wintypes.LPCWSTR), ("lpszClassName", wintypes.LPCWSTR)]

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]

    class NOTIFYICONDATAW(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("hWnd", wintypes.HWND), ("uID", wintypes.UINT),
                    ("uFlags", wintypes.UINT), ("uCallbackMessage", wintypes.UINT), ("hIcon", wintypes.HICON),
                    ("szTip", ctypes.c_wchar * 128), ("dwState", wintypes.DWORD), ("dwStateMask", wintypes.DWORD),
                    ("szInfo", ctypes.c_wchar * 256), ("uTimeoutOrVersion", wintypes.UINT),
                    ("szInfoTitle", ctypes.c_wchar * 64), ("dwInfoFlags", wintypes.DWORD),
                    ("guidItem", GUID), ("hBalloonIcon", wintypes.HICON)]

    def sig(fn, res, *args):
        fn.restype = res
        fn.argtypes = list(args)
        return fn

    H, U, W, L = wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM
    ns = {
        "ctypes": ctypes, "wintypes": wintypes, "WNDPROC": wndproc, "WNDCLASSW": WNDCLASSW,
        "NOTIFYICONDATAW": NOTIFYICONDATAW,
        "Shell_NotifyIconW": sig(shell32.Shell_NotifyIconW, wintypes.BOOL, wintypes.DWORD,
                                 ctypes.POINTER(NOTIFYICONDATAW)),
        "DefWindowProcW": sig(user32.DefWindowProcW, lresult, H, U, W, L),
        "RegisterClassW": sig(user32.RegisterClassW, wintypes.ATOM, ctypes.POINTER(WNDCLASSW)),
        "UnregisterClassW": sig(user32.UnregisterClassW, wintypes.BOOL, wintypes.LPCWSTR, wintypes.HINSTANCE),
        "CreateWindowExW": sig(user32.CreateWindowExW, H, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                               wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, H,
                               wintypes.HMENU, wintypes.HINSTANCE, ctypes.c_void_p),
        "DestroyWindow": sig(user32.DestroyWindow, wintypes.BOOL, H),
        "PostMessageW": sig(user32.PostMessageW, wintypes.BOOL, H, U, W, L),
        "PostQuitMessage": sig(user32.PostQuitMessage, None, ctypes.c_int),
        "GetMessageW": sig(user32.GetMessageW, ctypes.c_int, ctypes.POINTER(wintypes.MSG), H, U, U),
        "TranslateMessage": sig(user32.TranslateMessage, wintypes.BOOL, ctypes.POINTER(wintypes.MSG)),
        "DispatchMessageW": sig(user32.DispatchMessageW, lresult, ctypes.POINTER(wintypes.MSG)),
        "RegisterWindowMessageW": sig(user32.RegisterWindowMessageW, wintypes.UINT, wintypes.LPCWSTR),
        "SetTimer": sig(user32.SetTimer, ctypes.c_size_t, H, ctypes.c_size_t, wintypes.UINT, ctypes.c_void_p),
        "KillTimer": sig(user32.KillTimer, wintypes.BOOL, H, ctypes.c_size_t),
        "LoadImageW": sig(user32.LoadImageW, wintypes.HANDLE, wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT,
                          ctypes.c_int, ctypes.c_int, wintypes.UINT),
        "LoadIconW": sig(user32.LoadIconW, wintypes.HICON, wintypes.HINSTANCE, ctypes.c_void_p),
        "DestroyIcon": sig(user32.DestroyIcon, wintypes.BOOL, wintypes.HICON),
        "GetSystemMetrics": sig(user32.GetSystemMetrics, ctypes.c_int, ctypes.c_int),
        "CreatePopupMenu": sig(user32.CreatePopupMenu, wintypes.HMENU),
        "AppendMenuW": sig(user32.AppendMenuW, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_size_t,
                           wintypes.LPCWSTR),
        "TrackPopupMenu": sig(user32.TrackPopupMenu, wintypes.BOOL, wintypes.HMENU, wintypes.UINT, ctypes.c_int,
                              ctypes.c_int, ctypes.c_int, H, ctypes.c_void_p),
        "DestroyMenu": sig(user32.DestroyMenu, wintypes.BOOL, wintypes.HMENU),
        "GetCursorPos": sig(user32.GetCursorPos, wintypes.BOOL, ctypes.POINTER(wintypes.POINT)),
        "SetForegroundWindow": sig(user32.SetForegroundWindow, wintypes.BOOL, H),
        "GetModuleHandleW": sig(kernel32.GetModuleHandleW, wintypes.HMODULE, wintypes.LPCWSTR),
    }
    _W.update(ns)
    return _W


class _WinHost:
    """A hidden (never shown) top-level window plus its notification icon. A hidden top-level window is used on
    purpose: message-only windows do not receive the TaskbarCreated broadcast. Everything here must be called
    on the thread that created it, except request_close() and request_balloon(), which only post a message."""

    NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
    NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
    NIIF_INFO = 1
    ICON_ID = 1

    def __init__(self, owner, tooltip, icon_path):
        self.owner = owner            # object with handle_message(host, msg, wparam, lparam) -> result or None
        self.tooltip = utf16_safe(clean_text(tooltip, MAX_TIP, APP_NAME), MAX_TIP)
        self.icon_path = icon_path
        self.hwnd = None
        self.hicon = None
        self.own_icon = False
        self.added = False
        self.taskbar_msg = 0
        self._cls = "KaiYouTrayHost_%d_%d" % (os.getpid(), id(self))
        self._hinst = None
        self._proc = None             # keeps the callback alive
        self._registered = False
        self.w = _win32()

    # -- setup / teardown (host thread) ---------------------------------------------------------------------
    def create(self):
        w, ct = self.w, self.w["ctypes"]
        self._hinst = w["GetModuleHandleW"](None)

        def proc(hwnd, msg, wparam, lparam):
            try:
                res = self.owner.handle_message(self, msg, wparam, lparam)
            except Exception:
                res = None
            if msg == WM_DESTROY:
                w["PostQuitMessage"](0)
                return 0
            if res is not None:
                return res
            return w["DefWindowProcW"](hwnd, msg, wparam, lparam)

        self._proc = w["WNDPROC"](proc)
        wc = w["WNDCLASSW"]()
        wc.lpfnWndProc = self._proc
        wc.hInstance = self._hinst
        wc.lpszClassName = self._cls
        if not w["RegisterClassW"](ct.byref(wc)):
            raise OSError("RegisterClassW failed")
        self._registered = True
        self.hwnd = w["CreateWindowExW"](0, self._cls, APP_NAME, 0, 0, 0, 0, 0, None, None, self._hinst, None)
        if not self.hwnd:
            raise OSError("CreateWindowExW failed")
        self.taskbar_msg = w["RegisterWindowMessageW"]("TaskbarCreated")
        self._load_icon()

    def _load_icon(self):
        w = self.w
        size = w["GetSystemMetrics"](49) or 16  # SM_CXSMICON
        icon = None
        if self.icon_path:
            icon = w["LoadImageW"](None, self.icon_path, 1, size, size, 0x10)  # IMAGE_ICON, LR_LOADFROMFILE
            self.own_icon = bool(icon)
        if not icon:
            icon = w["LoadIconW"](None, 32512)  # IDI_APPLICATION: shared, never destroyed
            self.own_icon = False
        self.hicon = icon

    def _data(self, flags):
        w = self.w
        nid = w["NOTIFYICONDATAW"]()
        nid.cbSize = w["ctypes"].sizeof(w["NOTIFYICONDATAW"])
        nid.hWnd = self.hwnd
        nid.uID = self.ICON_ID
        nid.uFlags = flags
        return nid

    def add(self):
        nid = self._data(self.NIF_MESSAGE | self.NIF_ICON | self.NIF_TIP)
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.hicon
        nid.szTip = self.tooltip
        ok = bool(self.w["Shell_NotifyIconW"](self.NIM_ADD, self.w["ctypes"].byref(nid)))
        self.added = self.added or ok
        return ok

    def readd(self):
        """After Explorer restarted: its icon list is empty, so add again."""
        self.added = False
        return self.add()

    def balloon(self, title, text):
        if not self.added:
            return False
        nid = self._data(self.NIF_INFO)
        nid.szInfoTitle = utf16_safe(clean_text(title, MAX_TITLE, APP_NAME), MAX_TITLE)
        nid.szInfo = utf16_safe(clean_text(text, MAX_TEXT), MAX_TEXT)
        nid.dwInfoFlags = self.NIIF_INFO
        return bool(self.w["Shell_NotifyIconW"](self.NIM_MODIFY, self.w["ctypes"].byref(nid)))

    def delete(self):
        """Remove the icon. Safe from any thread (the shell identifies the icon by window handle and id)."""
        if not self.added or not self.hwnd:
            return
        try:
            nid = self._data(0)
            self.w["Shell_NotifyIconW"](self.NIM_DELETE, self.w["ctypes"].byref(nid))
        finally:
            self.added = False

    def set_timer(self, ms):
        self.w["SetTimer"](self.hwnd, WM_CMD_TIMER, int(ms), None)

    def show_menu(self, plan):
        """Show the popup menu at the cursor; returns the chosen id or 0."""
        w, ct = self.w, self.w["ctypes"]
        menu = w["CreatePopupMenu"]()
        if not menu:
            return 0
        try:
            for mid, label, kind in plan:
                if kind == "sep":
                    w["AppendMenuW"](menu, 0x800, 0, None)       # MF_SEPARATOR
                else:
                    w["AppendMenuW"](menu, 0, mid, label)        # MF_STRING
            pt = w["wintypes"].POINT()
            w["GetCursorPos"](ct.byref(pt))
            w["SetForegroundWindow"](self.hwnd)                  # required so the menu closes when clicking away
            # TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY
            chosen = w["TrackPopupMenu"](menu, 0x0002 | 0x0100 | 0x0080, pt.x, pt.y, 0, self.hwnd, None)
            w["PostMessageW"](self.hwnd, 0, 0, 0)                # WM_NULL: finish the menu cleanly
            return int(chosen or 0)
        finally:
            w["DestroyMenu"](menu)

    def pump(self):
        """Message loop until WM_QUIT."""
        w, ct = self.w, self.w["ctypes"]
        msg = w["wintypes"].MSG()
        while True:
            r = w["GetMessageW"](ct.byref(msg), None, 0, 0)
            if r <= 0:  # 0 = WM_QUIT, -1 = error
                break
            w["TranslateMessage"](ct.byref(msg))
            w["DispatchMessageW"](ct.byref(msg))

    def destroy_window(self):
        if self.hwnd:
            self.w["DestroyWindow"](self.hwnd)

    def cleanup(self):
        """Last step on the host thread: icon, handle, class."""
        try:
            self.delete()
        except Exception:
            pass
        try:
            if self.hicon and self.own_icon:
                self.w["DestroyIcon"](self.hicon)
        except Exception:
            pass
        self.hicon = None
        try:
            if self._registered:
                self.w["UnregisterClassW"](self._cls, self._hinst)
                self._registered = False
        except Exception:
            pass

    # -- from other threads ----------------------------------------------------------------------------------
    def request_close(self):
        if self.hwnd:
            return bool(self.w["PostMessageW"](self.hwnd, WM_CMD_QUIT, 0, 0))
        return False

    def request_balloon(self):
        if self.hwnd:
            return bool(self.w["PostMessageW"](self.hwnd, WM_CMD_BALLOON, 0, 0))
        return False


# --------------------------------------------------------------------------- #
# Tray
# --------------------------------------------------------------------------- #

_TRAYS = weakref.WeakSet()
_TRAYS_LOCK = threading.Lock()


class Tray:
    """Tray icon for Windows; a no-op elsewhere. See the module docstring."""

    available = IS_WIN
    DOUBLE_CLICK_S = 0.4

    def __init__(self, tooltip, on_open, on_quit, menu=(), *, post=None, icon_path=None, _host_factory=None):
        if not callable(post):
            raise ValueError("Tray needs post=<function that runs a callable on the UI thread>")
        self.tooltip = tooltip
        self._on_open = on_open
        self._on_quit = on_quit
        self._menu = list(menu or ())
        self._post = post
        self._icon_path = icon_path
        self._factory = _host_factory
        self._lock = threading.RLock()
        self._thread = None
        self._host = None
        self._ready = threading.Event()
        self._ready_ok = False
        self._closed = False
        self._pending_balloon = None
        self._last_open = 0.0

    # -- public ------------------------------------------------------------------------------------------------
    @property
    def running(self):
        t = self._thread
        return bool(t and t.is_alive() and self._ready_ok and not self._closed)

    def show(self):
        """Add the icon. True when it is showing."""
        if not (IS_WIN or self._factory):
            return False
        with self._lock:
            if self._closed:
                return False
            if self._thread is not None:
                return self.running
            self._thread = threading.Thread(target=self._run, name="kaiyou-tray", daemon=True)
            self._thread.start()
            with _TRAYS_LOCK:
                _TRAYS.add(self)
        self._ready.wait(5.0)
        if not self._ready_ok:
            self.close()
        return self.running

    def close(self):
        """Remove the icon and end the thread. Always safe, also repeatedly."""
        with self._lock:
            self._closed = True
            thread, host = self._thread, self._host
        if host is not None:
            try:
                host.request_close()
            except Exception:
                pass
        if thread is not None and thread is not threading.current_thread():
            thread.join(3.0)
            if thread.is_alive() and host is not None:
                try:
                    host.delete()  # the thread is stuck: still never leave the icon behind
                except Exception:
                    pass
        with _TRAYS_LOCK:
            _TRAYS.discard(self)

    def balloon(self, title, text):
        """Balloon on this tray's icon; False when the tray is not showing."""
        with self._lock:
            host = self._host
            if not self.running or host is None:
                return False
            self._pending_balloon = (title, text)
        try:
            return bool(host.request_balloon())
        except Exception:
            return False

    # -- host thread ---------------------------------------------------------------------------------------------
    def _run(self):
        host = None
        try:
            if self._factory:
                host = self._factory(self)
            else:
                host = _WinHost(self, self.tooltip, self._icon_path or find_icon())
            host.create()
            with self._lock:
                self._host = host
            self._ready_ok = bool(host.add())
        except Exception:
            self._ready_ok = False
        finally:
            self._ready.set()
        try:
            if self._ready_ok:
                host.pump()
        except Exception:
            pass
        finally:
            self._ready_ok = False
            if host is not None:
                try:
                    host.destroy_window()
                except Exception:
                    pass
                try:
                    host.cleanup()
                except Exception:
                    pass

    def handle_message(self, host, msg, wparam, lparam):
        """Called by the host's window procedure on the tray thread. Returns a result, or None for the default."""
        if msg == WM_TRAY:
            action = tray_action(lparam)
            if action == "open":
                now = time.monotonic()
                if now - self._last_open >= self.DOUBLE_CLICK_S:
                    self._last_open = now
                    self._deliver(self._on_open)
            elif action == "menu":
                self._show_menu(host)
            return 0
        if host.taskbar_msg and msg == host.taskbar_msg:
            host.readd()
            return 0
        if msg == WM_CMD_BALLOON:
            with self._lock:
                pending, self._pending_balloon = self._pending_balloon, None
            if pending:
                host.balloon(*pending)
            return 0
        if msg == WM_CMD_QUIT:
            host.delete()
            host.destroy_window()
            return 0
        return None

    def _show_menu(self, host):
        plan = build_menu_plan(self._menu)
        chosen = host.show_menu(plan)
        custom = [fn for _l, fn in self._valid_entries()]
        for mid, _label, kind in plan:
            if mid == chosen and kind == "open":
                self._deliver(self._on_open)
            elif mid == chosen and kind == "quit":
                self._deliver(self._on_quit)
            elif mid == chosen and kind == "item":
                index = mid - 2
                if 0 <= index < len(custom):
                    self._deliver(custom[index])

    def _valid_entries(self):
        out = []
        for entry in self._menu:
            try:
                label, fn = entry
            except (TypeError, ValueError):
                continue
            if callable(fn) and isinstance(label, str) and label.strip():
                out.append((label, fn))
        return out

    def _deliver(self, fn):
        """Hand a callback to the UI thread; the tray thread never runs it."""
        if not callable(fn):
            return

        def run():
            try:
                fn()
            except Exception:
                pass
        try:
            self._post(run)
        except Exception:
            pass


def _close_all_trays():
    with _TRAYS_LOCK:
        trays = list(_TRAYS)
    for t in trays:
        try:
            t.close()
        except Exception:
            pass


atexit.register(_close_all_trays)


def _live_tray():
    with _TRAYS_LOCK:
        trays = list(_TRAYS)
    for t in trays:
        if t.running:
            return t
    return None


# --------------------------------------------------------------------------- #
# Notifications
# --------------------------------------------------------------------------- #

_state = {"last": None, "thread": None}
_state_lock = threading.Lock()


def _busy_reason():
    """Reason the owner should not be disturbed (gaming, fullscreen, audio work), else None. Any failure of the
    check means "not busy" is NOT assumed lightly: an unreadable state is treated as not busy, like polite does."""
    try:
        from nova import polite
        return polite.user_busy()
    except Exception:
        return None


def _backend_name():
    if IS_WIN:
        return "windows"
    if IS_MAC:
        return "mac" if shutil.which("osascript") else None
    if sys.platform.startswith("linux"):
        return "linux" if shutil.which("notify-send") else None
    return None


def _run_quiet(argv):
    try:
        r = subprocess.run(argv, capture_output=True, timeout=10, stdin=subprocess.DEVNULL)
        return r.returncode == 0
    except Exception:
        return False


def _windows_temp_balloon(title, text, linger=None):
    """Temporary icon with a balloon; removed again after `linger` seconds. Runs on its own thread."""
    host = None
    try:
        class _Owner:
            def handle_message(self, h, msg, wparam, lparam):
                if h.taskbar_msg and msg == h.taskbar_msg:
                    h.readd()
                    return 0
                if msg == WM_TIMER:
                    h.delete()
                    h.destroy_window()
                    return 0
                return None
        host = _WinHost(_Owner(), APP_NAME, find_icon())
        host.create()
        if not host.add():
            return False
        host.balloon(title, text)
        host.set_timer(int((NOTIFY_LINGER_S if linger is None else linger) * 1000))
        host.pump()
        return True
    except Exception:
        return False
    finally:
        if host is not None:
            try:
                host.cleanup()
            except Exception:
                pass


def _deliver(title, text):
    """Show the notification on this system. Runs on the worker thread."""
    tray = _live_tray()
    if tray is not None and tray.balloon(title, text):
        return True
    name = _backend_name()
    if name == "windows":
        return _windows_temp_balloon(title, text)
    if name == "mac":
        return _run_quiet(mac_notify_argv(title, text))
    if name == "linux":
        return _run_quiet(linux_notify_argv(title, text, shutil.which("notify-send") or "notify-send"))
    return False


def _worker(title, text):
    try:
        with _state_lock:
            ok, _why = should_notify(time.monotonic(), _state["last"], _busy_reason())
            if not ok:
                return
            _state["last"] = time.monotonic()
        _deliver(title, text)
    except Exception:
        pass


def notify(title, text):
    """Show a desktop notification. See the module docstring. Never raises."""
    try:
        t = clean_text(title, 120, APP_NAME)
        m = clean_text(text, 500)
        if not m:
            return False
        if _backend_name() is None and _live_tray() is None:
            return False
        with _state_lock:
            if not should_notify(time.monotonic(), _state["last"], None)[0]:
                return False
        th = threading.Thread(target=_worker, args=(t, m), name="kaiyou-notify", daemon=True)
        _state["thread"] = th
        th.start()
        return True
    except Exception:
        return False
