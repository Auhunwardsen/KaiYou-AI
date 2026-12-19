"""Accept files dragged from the file manager onto a window.

Interface
---------
    drop = filedrop.enable(toplevel, on_files)
    ...
    drop.disable()

* `toplevel`: any Tk toplevel (or the root). It must already exist; call this after the window is created.
* `on_files(files)`: called with a non-empty list of path strings for every drop. On Windows it is called from the
  window procedure, which runs on the thread that owns the window. Do NOT touch Tk from it directly: put the list on
  a queue (gui.py does `lambda files: self.q.put(("drop", files))`) and handle it from the UI loop.
* The return value is a `Drop`: `.active` (bool), `.backend` ("win32", "tkdnd" or "none") and `.disable()`.
  `disable()` is safe to call twice, after the window is gone, and when drop was never active. Keep the `Drop`
  object for as long as the window lives (the Windows callback must stay referenced; this module also keeps it
  alive itself, so a lost reference cannot crash the app).

Backends
--------
* Windows: the window is subclassed (window procedure replaced) and registered with DragAcceptFiles. `disable()`
  restores the original procedure. If another subclass was installed on top of ours in the meantime, restoring
  would break that chain, so the subclass is left in place as a pass-through and only the drop is switched off.
  Windows blocks drops from a normal Explorer into a program running as administrator.
* Other systems: tkdnd is not bundled. If the tkdnd Tcl package happens to be installed (`package require tkdnd`
  works) it is used; otherwise `enable` returns an inactive Drop. The tkdnd path is UNTESTED (no tkdnd here); there
  `on_files` runs on the Tk thread.

Nothing happens on import.
"""
from __future__ import annotations

import sys
import threading

IS_WIN = sys.platform == "win32"

WM_NCDESTROY = 0x0082
WM_DROPFILES = 0x0233
GWLP_WNDPROC = -4

_LIVE_LOCK = threading.Lock()
_LIVE: list = []  # states whose callbacks Windows may still call: kept referenced until the subclass is gone


class Drop:
    """Handle returned by enable(). `active` is False when drag and drop is not available."""

    def __init__(self, backend="none", undo=None):
        self.backend = backend if undo else "none"
        self._undo = undo
        self._lock = threading.Lock()

    @property
    def active(self):
        return self._undo is not None

    def disable(self):
        with self._lock:
            undo, self._undo = self._undo, None
        if undo is not None:
            try:
                undo()
            except Exception:
                pass


# --------------------------------------------------------------------------- #
# Pure helpers
# --------------------------------------------------------------------------- #


def parse_handles(frame, wid):
    """Window handles to subclass from `wm_frame()` ('0x1a2b' or '') and `winfo_id()`: sorted, unique, non-zero ints.
    Bad values are ignored."""
    out = set()
    for v in (frame, wid):
        try:
            n = int(v, 16) if isinstance(v, str) and v.strip() else int(v)
        except (TypeError, ValueError):
            continue
        if n > 0:
            out.add(n)
    return sorted(out)


def read_drop(api, hdrop):
    """Paths in a drop handle, using api.query_count(h) and api.query_file(h, i). Entries that fail are skipped."""
    files = []
    count = api.query_count(hdrop)
    for i in range(max(0, int(count))):
        try:
            name = api.query_file(hdrop, i)
        except Exception:
            continue
        if name:
            files.append(name)
    return files


# --------------------------------------------------------------------------- #
# Windows
# --------------------------------------------------------------------------- #


class Win32Api:
    """The few Win32 calls needed, with explicit 64-bit-safe signatures. Uses private DLL objects so it never
    changes signatures other modules set on ctypes.windll."""

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ctypes = ctypes
        user32 = ctypes.WinDLL("user32")
        shell32 = ctypes.WinDLL("shell32")
        lresult = ctypes.c_ssize_t
        self.WNDPROC = ctypes.WINFUNCTYPE(lresult, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        self._call = user32.CallWindowProcW
        self._call.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        self._call.restype = lresult
        # 64-bit Windows has the ...Ptr functions; 32-bit only has the plain ones (same size there)
        self._get = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
        self._get.argtypes = [wintypes.HWND, ctypes.c_int]
        self._get.restype = ctypes.c_void_p
        self._set = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
        self._set.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
        self._set.restype = ctypes.c_void_p
        self._is_window = user32.IsWindow
        self._is_window.argtypes = [wintypes.HWND]
        self._is_window.restype = wintypes.BOOL
        self._accept = shell32.DragAcceptFiles
        self._accept.argtypes = [wintypes.HWND, wintypes.BOOL]
        self._accept.restype = None
        self._query = shell32.DragQueryFileW
        self._query.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
        self._query.restype = wintypes.UINT
        self._finish = shell32.DragFinish
        self._finish.argtypes = [ctypes.c_void_p]
        self._finish.restype = None

    def make_callback(self, func):
        """(callback object that must stay referenced, its address)."""
        cb = self.WNDPROC(func)
        return cb, self.ctypes.cast(cb, self.ctypes.c_void_p).value

    def call_proc(self, old, hwnd, msg, wparam, lparam):
        return self._call(old, hwnd, msg, wparam, lparam)

    def get_proc(self, hwnd):
        return self._get(hwnd, GWLP_WNDPROC)

    def set_proc(self, hwnd, address):
        return self._set(hwnd, GWLP_WNDPROC, address)

    def is_window(self, hwnd):
        return bool(self._is_window(hwnd))

    def accept_files(self, hwnd, on):
        self._accept(hwnd, bool(on))

    def query_count(self, hdrop):
        return self._query(hdrop, 0xFFFFFFFF, None, 0)

    def query_file(self, hdrop, index):
        n = self._query(hdrop, index, None, 0)
        buf = self.ctypes.create_unicode_buffer(n + 1)
        self._query(hdrop, index, buf, n + 1)
        return buf.value

    def finish(self, hdrop):
        self._finish(hdrop)


class _Sub:
    """One subclassed window handle."""

    def __init__(self, hwnd):
        self.hwnd = hwnd
        self.old = None
        self.cb = None
        self.addr = None
        self.passive = False  # drop switched off but still in the window procedure chain
        self.gone = False     # procedure restored, or the window destroyed


class _WinDrop:
    def __init__(self, api, on_files):
        self.api = api
        self.on_files = on_files
        self.subs = []

    def attach(self, hwnd):
        api = self.api
        sub = _Sub(hwnd)

        def proc(h, msg, wp, lp):
            return self._proc(sub, h, msg, wp, lp)

        sub.cb, sub.addr = api.make_callback(proc)
        old = api.set_proc(hwnd, sub.addr)
        if not old:
            return False
        sub.old = old
        self.subs.append(sub)
        with _LIVE_LOCK:
            _LIVE.append(sub)
        api.accept_files(hwnd, True)
        return True

    def _proc(self, sub, hwnd, msg, wparam, lparam):
        api = self.api
        if msg == WM_DROPFILES and not sub.passive and not sub.gone:
            try:
                files = []
                try:
                    files = read_drop(api, wparam)
                finally:
                    api.finish(wparam)
                if files:
                    self.on_files(files)
            except Exception:
                pass
            return 0
        if msg == WM_NCDESTROY:
            sub.gone = True  # the window is going away; nothing to restore (the thunk is freed later, not here)
        try:
            return api.call_proc(sub.old, hwnd, msg, wparam, lparam)
        except Exception:
            return 0

    def detach(self):
        api = self.api
        for sub in reversed(self.subs):
            if sub.gone:
                self._release(sub)
                continue
            try:
                if not api.is_window(sub.hwnd):
                    sub.gone = True
                    self._release(sub)
                    continue
                api.accept_files(sub.hwnd, False)
                if api.get_proc(sub.hwnd) == sub.addr:
                    api.set_proc(sub.hwnd, sub.old)
                    sub.gone = True
                    self._release(sub)
                else:
                    sub.passive = True  # someone subclassed on top of us: stay in the chain, keep the thunk alive
            except Exception:
                sub.passive = True

    @staticmethod
    def _release(sub):
        with _LIVE_LOCK:
            if sub in _LIVE:
                _LIVE.remove(sub)


def _enable_win(toplevel, on_files, api):
    toplevel.update_idletasks()
    handles = parse_handles(toplevel.wm_frame(), toplevel.winfo_id())
    state = _WinDrop(api, on_files)
    for hwnd in handles:
        try:
            state.attach(hwnd)
        except Exception:
            pass
    if not state.subs:
        return Drop()
    return Drop("win32", state.detach)


# --------------------------------------------------------------------------- #
# tkdnd (other systems, only when installed)
# --------------------------------------------------------------------------- #


def _enable_tkdnd(toplevel, on_files):
    tk = toplevel.tk
    tk.call("package", "require", "tkdnd")
    path = str(toplevel)

    def dropped(data):
        try:
            files = [str(f) for f in tk.splitlist(data)]
            if files:
                on_files(files)
        except Exception:
            pass
        return "copy"

    name = toplevel.register(dropped)
    try:
        tk.call("tkdnd::drop_target", "register", path, "DND_Files")
        tk.call("bind", path, "<<Drop:DND_Files>>", name + " [list %D]")
    except Exception:
        try:
            toplevel.deletecommand(name)
        except Exception:
            pass
        raise

    def undo():
        try:
            tk.call("bind", path, "<<Drop:DND_Files>>", "")
            tk.call("tkdnd::drop_target", "unregister", path)
        except Exception:
            pass
        try:
            toplevel.deletecommand(name)
        except Exception:
            pass

    return Drop("tkdnd", undo)


# --------------------------------------------------------------------------- #
# Public entry point
# --------------------------------------------------------------------------- #


def enable(toplevel, on_files, api=None):
    """Start accepting dropped files on `toplevel`. Returns a Drop; inactive when unavailable. Never raises.
    `api` replaces the Win32 calls in tests."""
    if not callable(on_files):
        return Drop()
    try:
        if api is not None:
            return _enable_win(toplevel, on_files, api)
        if IS_WIN:
            return _enable_win(toplevel, on_files, Win32Api())
        return _enable_tkdnd(toplevel, on_files)
    except Exception:
        return Drop()
