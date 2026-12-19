"""One place for the look of KaiYou: colours (dark and light), the spacing scale and font choices.

Pure data and small pure functions, so they can be tested without a window. `gui.apply_theme()` copies the chosen
palette into its module-level names (BG, PANEL, TEXT...) before any widget is built; new UI code should take colours
from there (or from `palette()`), never write a hex value of its own.

Dark is the default and is exactly the original look. Light follows the same roles with colours checked against
WCAG contrast (normal text at least 4.5:1, see `contrast()` and tests/test_theme.py).
"""
from __future__ import annotations

import os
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


def active(gui_cfg=None) -> dict:
    """Palette every KaiYou window should use now: palette() plus "MODE" ("dark" or "light"), from the saved
    Settings (`gui` section: theme, accent). Pass `gui_cfg` when it is already at hand. Never raises."""
    if gui_cfg is None:
        try:
            from kaiyou import config
            gui_cfg = config.Config().get("gui")
        except Exception:
            gui_cfg = None
    gui_cfg = gui_cfg if isinstance(gui_cfg, dict) else {}
    choice = str(gui_cfg.get("theme") or "dark").lower()
    mode = resolve_mode(choice, system_prefers_dark() if choice == "system" else None)
    return dict(palette(mode, gui_cfg.get("accent") or "Orange"), MODE=mode)


def pick_font(families, names, fallback="TkDefaultFont") -> str:
    """First of `names` that is installed (`families` from tkinter.font.families())."""
    have = {f.lower() for f in families}
    return next((n for n in names if n.lower() in have), fallback)


# ---- spacing and fonts ------------------------------------------------------
SPACE = {"xs": 4, "sm": 8, "md": 12, "lg": 16, "xl": 24}  # the only paddings the main window uses (pixels at 100%)

UI_FONTS = ["Segoe UI Variable Text", "Segoe UI", "Inter", "Noto Sans", "DejaVu Sans", "Helvetica"]
DISPLAY_FONTS = ["Segoe UI Variable Display", "Segoe UI Semibold", "Inter"]  # then the UI font
MONO_FONTS = ["Cascadia Mono", "Consolas", "JetBrains Mono", "DejaVu Sans Mono", "Liberation Mono", "Courier New"]
# font name -> (family kind, size in points at 100%, bold, italic)
FONT_SPECS = {
    "body": ("ui", 11, 0, 0), "bold": ("ui", 11, 1, 0), "italic": ("ui", 11, 0, 1), "bold_i": ("ui", 11, 1, 1),
    "small": ("ui", 9, 0, 0), "small_b": ("ui", 9, 1, 0), "small_i": ("ui", 9, 0, 1), "tiny": ("ui", 5, 0, 0),
    "ui": ("ui", 10, 0, 0), "ui_b": ("ui", 10, 1, 0), "chip": ("ui", 9, 1, 0),
    "h1": ("disp", 16, 1, 0), "h2": ("disp", 13, 1, 0), "h3": ("disp", 11, 1, 0),
    "hero": ("disp", 30, 1, 0), "logo": ("disp", 19, 1, 0), "mono": ("mono", 10, 0, 0), "mono_b": ("mono", 10, 1, 0),
}
