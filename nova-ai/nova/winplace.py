"""Window placement: pull a saved window back onto a monitor that still exists. Pure functions, testable headless.
"""
from __future__ import annotations

import re
import sys

# --------------------------------------------------------------------------- #
_GEO = re.compile(r"^\s*(\d+)x(\d+)(?:([+-])(-?\d+)([+-])(-?\d+))?\s*$")


def parse_geometry(geo):
    """"WxH+X+Y" (X and Y may be negative, written "+-1200" or "-1200") -> (w, h, x, y); x and y None when absent.
    Returns None for text that is not a geometry."""
    m = _GEO.match(geo or "")
    if not m:
        return None
    w, h = int(m.group(1)), int(m.group(2))
    if m.group(3) is None:
        return w, h, None, None
    x, y = int(m.group(4)), int(m.group(6))
    return w, h, -x if m.group(3) == "-" else x, -y if m.group(5) == "-" else y


def format_geometry(w, h, x=None, y=None) -> str:
    return f"{int(w)}x{int(h)}" if x is None or y is None else f"{int(w)}x{int(h)}+{int(x)}+{int(y)}"


def clamp_geometry(geo, monitors, min_size=(420, 400), grab=(120, 40)):
    """Return a geometry string that is on a monitor that exists.

    `monitors` is a list of (x, y, w, h) work areas (may have negative x or y for monitors to the left of or above
    the primary). A window is kept as saved when its title-bar strip (width x 32) shows at least `grab` pixels on
    some monitor, so the owner can always drag it. Otherwise it moves to the monitor nearest to where it was, is made
    to fit that monitor, and is placed fully inside it. Without monitor data the geometry is returned unchanged.
    """
    parsed = parse_geometry(geo)
    mons = [tuple(int(v) for v in m) for m in (monitors or []) if m and m[2] > 0 and m[3] > 0]
    if parsed is None or not mons:
        return geo
    w, h, x, y = parsed
    if x is None or y is None:
        return format_geometry(*_fit(w, h, None, None, mons[0], min_size))
    for m in mons:
        vis_w = min(x + w, m[0] + m[2]) - max(x, m[0])
        vis_h = min(y + 32, m[1] + m[3]) - max(y, m[1])
        if vis_w >= min(grab[0], w) and vis_h >= grab[1] // 2:
            return format_geometry(w, h, x, y)
    cx, cy = x + w / 2, y + h / 2

    def dist(m):
        dx = max(m[0] - cx, 0, cx - (m[0] + m[2]))
        dy = max(m[1] - cy, 0, cy - (m[1] + m[3]))
        return dx * dx + dy * dy
    return format_geometry(*_fit(w, h, x, y, min(mons, key=dist), min_size))


def _fit(w, h, x, y, mon, min_size):
    mx, my, mw, mh = mon
    w = max(min(min_size[0], mw), min(w, mw))
    h = max(min(min_size[1], mh), min(h, mh))
    if x is None or y is None:
        return w, h, None, None
    return w, h, min(max(x, mx), mx + mw - w), min(max(y, my), my + mh - h)


def monitor_work_areas(root=None):
    """Work areas of all monitors as (x, y, w, h). Windows asks the system; elsewhere (and on failure) the virtual
    screen Tk reports, or the one screen it knows."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT),
                            ("dwFlags", wintypes.DWORD)]
            out = []
            proto = ctypes.WINFUNCTYPE(ctypes.c_int, wintypes.HANDLE, wintypes.HDC, ctypes.POINTER(wintypes.RECT),
                                       wintypes.LPARAM)

            def cb(hmon, _hdc, _rect, _data):
                info = MONITORINFO()
                info.cbSize = ctypes.sizeof(MONITORINFO)
                if ctypes.windll.user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
                    r = info.rcWork
                    out.append((r.left, r.top, r.right - r.left, r.bottom - r.top))
                return 1
            ctypes.windll.user32.EnumDisplayMonitors(None, None, proto(cb), 0)
            if out:
                return out
        except Exception:
            pass
    try:
        if root is not None:
            x, y = root.winfo_vrootx(), root.winfo_vrooty()
            w, h = root.winfo_vrootwidth() or root.winfo_screenwidth(), root.winfo_vrootheight() or root.winfo_screenheight()
            return [(x, y, w, h)]
    except Exception:
        pass
    return []


def clamp_pane_width(want, window_w=None, scale=1.0, rail=56, lo=180, hi=520, main_min=360, default=None):
    """Width for a resizable side pane. `want` None means "never resized": return `default` untouched, so the
    layout is exactly what it was before splitters existed. Otherwise keep the pane between `lo` and `hi` (scaled)
    and leave at least `main_min` (scaled) for the pane beside it when the window width is known."""
    if want is None:
        return default
    try:
        want = int(want)
    except (TypeError, ValueError):
        return default
    lo_s, hi_s = round(lo * scale), round(hi * scale)
    if window_w:
        hi_s = min(hi_s, int(window_w) - rail - round(main_min * scale))
    hi_s = max(hi_s, lo_s)
    return max(lo_s, min(want, hi_s))


def dpi_aware():
    """Sharp text on scaled Windows screens. Call before the first Tk window; does nothing elsewhere."""
    if sys.platform != "win32":
        return
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def ui_scale(widget) -> float:
    """Pixels per design pixel on this screen: 1.0 at 100%, 1.5 at 150%. Fonts in points scale by themselves; use
    this for widths, heights and icon sizes."""
    try:
        return max(1.0, float(widget.winfo_fpixels("1i")) / 96.0)
    except Exception:
        return 1.0
