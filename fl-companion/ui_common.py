"""Shared look and behaviour helpers for FL Companion.

FL Companion must run with only its own folder present, so it cannot import from nova-ai. This file is a small
copy of the parts of nova/theme.py (colours, accents, system theme), nova/uikit.py (Cmd/Ctrl, dialog button order)
and nova/winplace.py (window placement, DPI) that FL Companion needs. The copies are kept equal on purpose;
nova-ai/tests/test_fl_ui.py compares the colour tables and the key functions so they cannot drift apart.

Pure functions; nothing here imports tkinter.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

# ---- colours ---------------------------------------------------------------
DARK = {
    "BG": "#111215", "PANEL": "#1b1c20", "PANEL2": "#15161a", "HOVER": "#27292f", "BORDER": "#34363d",
    "TEXT": "#f4f3f5", "SOFT": "#d6d6dc", "MUTED": "#a1a3af",
    "CODEBG": "#0b0c0f", "CODEHDR": "#1c1d24", "ICBG": "#24262d",
    "GOOD": "#3ecf6e", "BAD": "#ff5d5d", "LINK": "#6cb6ff",
    "CODE_FG": "#e6e1cf", "IC_FG": "#ffcf9a",
    "SCROLL": "#3a3a48", "SCROLL_HI": "#4a4a5a",
    "DANGER_BG": "#4a1e22", "DANGER_FG": "#ffd7d7", "DANGER_HI": "#5e252b",
}
LIGHT = {
    "BG": "#f5f5f8", "PANEL": "#ffffff", "PANEL2": "#ebecf1", "HOVER": "#e2e3ea", "BORDER": "#c4c6d0",
    "TEXT": "#17181c", "SOFT": "#33353d", "MUTED": "#575a68",
    "CODEBG": "#eeeef3", "CODEHDR": "#e2e3ea", "ICBG": "#e6e7ee",
    "GOOD": "#14683a", "BAD": "#b3261e", "LINK": "#0a58a8",
    "CODE_FG": "#2b2a24", "IC_FG": "#7a3d00",
    "SCROLL": "#b9bbc6", "SCROLL_HI": "#9ea1b0",
    "DANGER_BG": "#fbe1e1", "DANGER_FG": "#8a1c1c", "DANGER_HI": "#f6cccc",
}

# Accent choices (Settings -> Appearance). Each: (accent, hover/bright, dark tint for selected chips). In the dark theme
# these are used as they are; the light theme derives readable versions with `accent_colors()`.
ACCENTS = {
    "Orange": ("#ff994d", "#ffb47c", "#38271d"),
    "Blue": ("#4c9dff", "#7ab6ff", "#14243a"),
    "Teal": ("#2ec4b6", "#5ad8cc", "#0f2b29"),
    "Green": ("#4cc76b", "#74d98d", "#132b1b"),
    "Purple": ("#a77bff", "#bf9dff", "#251b3a"),
    "Pink": ("#ff6fa8", "#ff93bf", "#3a1828"),
    "Red": ("#ff5a5a", "#ff8080", "#3a1616"),
}
DARK_ON_ACCENT = "#14100c"   # text on the accent button in the dark theme
DARK_LITE_FG = "#1a1006"     # text on the small LITE badge in the dark theme

THEMES = [("System", "system"), ("Dark", "dark"), ("Light", "light")]  # (label in Settings, saved value)


def _rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def luminance(color: str) -> float:
    """WCAG relative luminance of "#rrggbb"."""
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in _rgb(color))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two colours (1 to 21). Normal text needs 4.5 or more."""
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def mix(a: str, b: str, t: float) -> str:
    """Blend colour a toward b by t (0 = a, 1 = b)."""
    return _hex(tuple(x + (y - x) * t for x, y in zip(_rgb(a), _rgb(b))))


def _darken_until(color, against, ratio, black="#000000"):
    """Darken `color` toward black until it has `ratio` contrast against every colour in `against`."""
    against = [against] if isinstance(against, str) else list(against)
    for step in range(0, 101, 2):
        c = mix(color, black, step / 100)
        if all(contrast(c, a) >= ratio for a in against):
            return c
    return black


def accent_colors(name: str, mode: str) -> tuple[str, str, str, str]:
    """(accent, accent_hi, accent_bg, on_accent) for an accent name in "dark" or "light".

    Dark: the original values. Light: the accent is darkened until white text on it, and it as text on white and on
    the selected-chip tint, all reach 4.5:1; the hover colour is a little darker still."""
    acc, hi, bg = ACCENTS.get(name) or ACCENTS["Orange"]
    if mode != "light":
        return acc, hi, bg, DARK_ON_ACCENT
    tint = mix(acc, LIGHT["PANEL"], 0.86)
    surfaces = [LIGHT[k] for k in ("PANEL", "BG", "PANEL2", "HOVER")]
    accent = _darken_until(acc, surfaces + [tint, "#ffffff"], 4.5)
    hover = _darken_until(mix(accent, "#000000", 0.12), surfaces[:3] + [tint, "#ffffff"], 4.5)
    return accent, hover, tint, "#ffffff"


def palette(mode: str, accent: str = "Orange") -> dict:
    """Every colour role for "dark" or "light" with the chosen accent folded in."""
    mode = "light" if mode == "light" else "dark"
    out = dict(LIGHT if mode == "light" else DARK)
    acc, hi, bg, on = accent_colors(accent, mode)
    out.update(ACCENT=acc, ACCENT_HI=hi, ACCENT_BG=bg, ON_ACCENT=on,
               LITE_FG=on if mode == "light" else DARK_LITE_FG)
    return out


# ---- following the operating system ---------------------------------------
def system_prefers_dark(platform: str | None = None, run=None, env=None):
    """True or False from the operating system's light/dark setting, None when it cannot be read cheaply.

    Windows: one registry value. macOS: `defaults read -g AppleInterfaceStyle`. Linux: GTK_THEME, then the GNOME
    colour-scheme setting, then the GTK settings file. `run` and `env` are for tests."""
    platform = platform or sys.platform
    env = os.environ if env is None else env
    try:
        if platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        run = run or _run
        if platform == "darwin":
            out = run(["defaults", "read", "-g", "AppleInterfaceStyle"])
            return "dark" in (out or "").lower()  # the key does not exist in light mode, so no output means light
        gtk = (env.get("GTK_THEME") or "").lower()
        if gtk:
            return "dark" in gtk
        out = (run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"]) or "").lower()
        if "prefer-dark" in out:
            return True
        if "prefer-light" in out or "default" in out:
            return False
        ini = os.path.join(env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config"),
                           "gtk-3.0", "settings.ini")
        with open(ini, encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.strip().lower().startswith("gtk-application-prefer-dark-theme"):
                    return line.split("=", 1)[1].strip().lower() in ("1", "true")
    except Exception:
        return None
    return None


def _run(cmd):
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, timeout=1.5)
        return done.stdout if done.returncode == 0 else ""
    except Exception:
        return ""


def resolve_mode(choice, system_dark=None) -> str:
    """"dark" or "light" from the saved choice (system, dark, light). `system_dark` is what the OS says (True,
    False or None); an unreadable system setting falls back to dark."""
    choice = str(choice or "dark").lower()
    if choice == "light":
        return "light"
    if choice == "system":
        return "dark" if system_dark is None or system_dark else "light"
    return "dark"



def is_mac(platform: str | None = None) -> bool:
    return (platform or sys.platform) == "darwin"


def mod_name(platform: str | None = None) -> str:
    """Tk modifier name: Command on macOS, Control elsewhere."""
    return "Command" if is_mac(platform) else "Control"


def mod_label(platform: str | None = None) -> str:
    return "Cmd" if is_mac(platform) else "Ctrl"


def sequences(key: str, shift: bool = False, platform: str | None = None) -> list[str]:
    """Tk event sequences for one shortcut. Letters get both cases because Caps Lock or Shift changes the keysym."""
    mod = mod_name(platform)
    keys = [key.lower(), key.upper()] if len(key) == 1 and key.isalpha() else [key]
    shifted = "Shift-" if shift else ""
    return [f"<{mod}-{shifted}{k}>" for k in dict.fromkeys(keys)]


def accel(widget, key: str, command, shift: bool = False, add=None, platform: str | None = None) -> list[str]:
    """Bind a shortcut (Cmd or Ctrl plus `key`) on `widget`. Returns the sequences bound."""
    seqs = sequences(key, shift, platform)
    for seq in seqs:
        widget.bind(seq, command, add=add)
    return seqs


_NAMES = {"comma": ",", "period": ".", "slash": "/", "Return": "Enter", "Escape": "Esc"}


def label(key: str, shift: bool = False, platform: str | None = None) -> str:
    """Human text for a shortcut, e.g. "Ctrl+Shift+P" or "Cmd+,"."""
    k = _NAMES.get(key, key.upper() if len(key) == 1 else key)
    return "+".join([mod_label(platform)] + (["Shift"] if shift else []) + [k])


def tip(text: str, key: str | None = None, shift: bool = False, platform: str | None = None) -> str:
    """Tooltip text with its shortcut: tip("Search", "K") -> "Search (Ctrl+K)"."""
    return f"{text} ({label(key, shift, platform)})" if key else text



# ---- dialog buttons ---------------------------------------------------------
def button_order(platform: str | None = None) -> tuple[str, str]:
    """Left-to-right order of the two standard dialog buttons: ("cancel", "ok") or ("ok", "cancel")."""
    return ("ok", "cancel") if (platform or sys.platform) == "win32" else ("cancel", "ok")


def pack_buttons(ok, cancel, platform: str | None = None, gap: int = 6):
    """Place the two buttons at the right edge of their row in the platform's order (both already created in
    the same row frame)."""
    order = button_order(platform)
    for name in reversed(order):  # pack from the right edge inwards
        btn = ok if name == "ok" else cancel
        btn.pack(side="right", padx=(gap, 0) if name != order[-1] else 0)
    return order


# ---- window placement and DPI -----------------------------------------------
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


# ---- FL Companion only (not in the main app) --------------------------------
def env_theme(env=None):
    """("dark" or "light" or None, accent name or None) from KAIYOU_THEME and KAIYOU_ACCENT, set by the Hub when it
    embeds FL Companion. They win over the saved setting for that run and are never saved."""
    env = os.environ if env is None else env
    mode = str(env.get("KAIYOU_THEME") or "").strip().lower()
    accent = str(env.get("KAIYOU_ACCENT") or "").strip()
    accent = next((n for n in ACCENTS if n.lower() == accent.lower()), None) if accent else None
    return (mode if mode in ("dark", "light") else None), accent


def effective(choice, accent, env=None, system_dark=None):
    """(mode, accent name) to draw with: the Hub's environment first, then the saved choice and accent."""
    e_mode, e_accent = env_theme(env)
    if e_mode is None:
        if str(choice or "dark").lower() == "system" and system_dark is None:
            system_dark = system_prefers_dark()
        e_mode = resolve_mode(choice, system_dark)
    name = e_accent or (accent if accent in ACCENTS else "Orange")
    return e_mode, name
