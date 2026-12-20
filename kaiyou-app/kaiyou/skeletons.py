"""Small pieces of interface craft that the whole app shares, so every screen looks and behaves the same.

These are the conventions a person expects from a modern desktop application, written once here instead of
being re-invented (and got subtly wrong) in each window:

  * skeleton loading - a soft placeholder block while data is on its way, never a frozen empty panel;
  * an inline notice   - one line that says what happened, in the theme's own colours, that can be dismissed;
  * a toast            - a short message that fades out on its own, for things that do not need an answer;
  * empty state        - an icon-less, two-line explanation of what to do first, instead of a blank area;
  * focus ring         - a visible ring on the focused control (keyboard users need to see where they are);
  * hover state        - a quiet lift on rows and buttons so the pointer always has feedback;
  * reduced motion     - one place to ask whether animation should be kept still (respects the OS setting).

Everything here is plain tkinter and pure functions where possible, so the pieces can be tested without a
window: `SKELETON_WIDTHS`, `notice_colours`, `motion_ok`, `progress_text`.
"""
from __future__ import annotations

import sys
import time

# ---- motion ---------------------------------------------------------------
def motion_ok(platform: str | None = None, env: dict | None = None, read_registry=None) -> bool:
    """Should animation run? False when the operating system asks for reduced motion.

    Windows: the "Show animations in Windows" setting (SPI_GETCLIENTAREAANIMATION, read with ctypes, no window).
    macOS: the `reduceMotion` default. Linux: GTK's enable-animations setting. Any failure means True (animate),
    because a missing setting is not a request to stop.
    """
    platform = platform or sys.platform
    env = {} if env is None else env
    try:
        if platform == "win32":
            import ctypes
            SPI_GETCLIENTAREAANIMATION = 0x1042
            value = ctypes.c_int(1)
            ok = ctypes.windll.user32.SystemParametersInfoW(SPI_GETCLIENTAREAANIMATION, 0, ctypes.byref(value), 0)
            return bool(value.value) if ok else True
        if platform == "darwin":
            import subprocess
            out = subprocess.run(["defaults", "read", "-g", "reduceMotion"], capture_output=True, text=True, timeout=1)
            return out.stdout.strip() != "1"
        gtk = str(env.get("GTK_THEME") or "").lower()
        if "reduce" in gtk:
            return False
    except Exception:
        return True
    return True


def motion_delay(base_ms: int, ok: bool | None = None) -> int:
    """A delay for `after()`: the real one, or 0 when motion is off (the frame just jumps to its end state)."""
    return int(base_ms) if (motion_ok() if ok is None else ok) else 0


# ---- loading placeholders --------------------------------------------------
# Widths as a fraction of the available width: a title line, a full line, a short line.
# (width fraction, height fraction, fixed height in pixels) - the bar height is the fixed size, the width is
# the fraction of the space there is, so a narrow panel gets short bars rather than tall ones.
SKELETON_ROWS = ((0.42, 12), (1.0, 10), (0.86, 10), (0.94, 10), (0.55, 10))


def skeleton_widths(available: int, rows=SKELETON_ROWS) -> list[tuple[int, int]]:
    """(width, height) in pixels for each placeholder bar, from the space there is. Never zero-width."""
    available = max(80, int(available))
    return [(max(24, int(available * w)), max(6, int(h))) for w, h in rows]


def skeleton_colours(colors: dict) -> tuple[str, str]:
    """(base, highlight) for the placeholder blocks, taken from the theme so light and dark both work."""
    return colors.get("PANEL2", colors.get("PANEL", "#1b1c20")), colors.get("HOVER", colors.get("BORDER", "#27292f"))


def shimmer_step(phase: float) -> float:
    """A 0..1 position that sweeps back and forth, so the highlight moves without ever jumping."""
    import math
    return (math.sin(float(phase)) + 1.0) / 2.0


# ---- notices, toasts, empty states ----------------------------------------
def notice_colours(colors: dict, kind: str = "info") -> tuple[str, str]:
    """(background, foreground) for a notice of this kind: info, good, warn, bad."""
    kind = (kind or "info").lower()
    if kind == "bad":
        return colors.get("DANGER_BG", colors.get("PANEL2", "#4a1e22")), colors.get("DANGER_FG", colors.get("TEXT", "#ffd7d7"))
    if kind == "good":
        return colors.get("ACCENT_BG", colors.get("PANEL2", "#132b1b")), colors.get("GOOD", colors.get("TEXT", "#3ecf6e"))
    if kind == "warn":
        return colors.get("ACCENT_BG", colors.get("PANEL2", "#38271d")), colors.get("ACCENT", colors.get("TEXT", "#ff994d"))
    return colors.get("ICBG", colors.get("PANEL2", "#24262d")), colors.get("SOFT", colors.get("TEXT", "#d6d6dc"))


def progress_text(done: int, total: int) -> str:
    """A short, honest progress line: "3 of 12" or "working" when the total is not known."""
    done = max(0, int(done))
    total = int(total)
    if total <= 0:
        return f"{done} done" if done else "working"
    return f"{min(done, total)} of {total}"


def toast_seconds(text: str, base: float = 2.4) -> float:
    """How long a toast should stay: longer for longer text, bounded so it never lingers."""
    return max(1.6, min(6.0, base + 0.018 * len(str(text))))


# ---- widgets (need a window) ----------------------------------------------
def _tk():
    import tkinter as tk
    return tk


class Skeleton:
    """A placeholder block that pulses until `stop()` is called, then removes itself.

    Use it where data is being fetched: pack it in the empty panel, call `stop()` when the data arrives.
    With reduced motion on, it draws still bars (no `after` loop at all).
    """

    def __init__(self, parent, colors, rows=None, animate=True, bg=None):
        tk = _tk()
        self.parent, self.colors = parent, colors
        self.bg = bg or parent["bg"]
        self.frame = tk.Frame(parent, bg=self.bg)
        self.canvas = tk.Canvas(self.frame, bg=self.bg, highlightthickness=0, bd=0)
        self.canvas.pack(fill="both", expand=True)
        self.rows = rows or SKELETON_ROWS
        self.animate = bool(animate) and motion_ok()
        self._phase = 0.0
        self._after = None
        self._alive = True
        self.frame.bind("<Configure>", lambda e: self._draw())
        self._draw()
        if self.animate:
            self._tick()

    def _draw(self):
        if not self._alive:
            return
        c = self.canvas
        c.delete("all")
        width = max(1, c.winfo_width() or self.frame.winfo_width() or 320)
        base, hi = skeleton_colours(self.colors)
        colour = hi if (self.animate and shimmer_step(self._phase) > 0.5) else base
        y = 4
        for w, h in skeleton_widths(width, self.rows):
            c.create_rectangle(0, y, w, y + h, fill=colour, outline="", width=0)
            y += h + 10
        c.configure(height=max(40, y))

    def _tick(self):
        if not self._alive:
            return
        self._phase += 0.35
        self._draw()
        try:
            self._after = self.frame.after(140, self._tick)
        except Exception:
            self._after = None

    def stop(self):
        """Remove the placeholder (idempotent)."""
        self._alive = False
        if self._after is not None:
            try:
                self.frame.after_cancel(self._after)
            except Exception:
                pass
            self._after = None
        try:
            self.frame.destroy()
        except Exception:
            pass


class Notice:
    """One dismissible line in the window: "Saved", "Couldn't reach the model", and so on."""

    def __init__(self, parent, colors, font_family="TkDefaultFont", kind="info", text="", on_close=None):
        tk = _tk()
        self.colors, self.font_family, self.on_close = colors, font_family, on_close
        bg, fg = notice_colours(colors, kind)
        self.frame = tk.Frame(parent, bg=bg, padx=12, pady=8)
        self.dot = tk.Label(self.frame, text="●", bg=bg, fg=fg, font=(font_family, 9))
        self.dot.pack(side="left", padx=(0, 8))
        self.label = tk.Label(self.frame, text=text, bg=bg, fg=fg, anchor="w", justify="left",
                              font=(font_family, 10), wraplength=520)
        self.label.pack(side="left", fill="x", expand=True)
        self.close = tk.Label(self.frame, text="✕", bg=bg, fg=fg, font=(font_family, 10), cursor="hand2")
        self.close.pack(side="right", padx=(8, 0))
        self.close.bind("<Button-1>", lambda e: self.dismiss())
        self.frame.bind("<Configure>", self._rewrap)

    def _rewrap(self, event):
        try:
            self.label.configure(wraplength=max(160, event.width - 70))
        except Exception:
            pass

    def set(self, text, kind=None):
        if kind:
            bg, fg = notice_colours(self.colors, kind)
            for widget in (self.frame, self.dot, self.label, self.close):
                widget.configure(bg=bg)
            self.dot.configure(fg=fg)
            self.label.configure(fg=fg)
            self.close.configure(fg=fg)
        self.label.configure(text=text)

    def dismiss(self):
        try:
            self.frame.destroy()
        except Exception:
            pass
        if self.on_close:
            self.on_close()

    def pack(self, **kw):
        self.frame.pack(**kw)
        return self


class Toast:
    """A short message that appears at the bottom of a window and removes itself."""

    def __init__(self, parent, colors, font_family="TkDefaultFont", text="", kind="info"):
        tk = _tk()
        bg, fg = notice_colours(colors, kind)
        self._after = None
        self.frame = tk.Frame(parent, bg=bg, padx=14, pady=8, highlightthickness=1,
                              highlightbackground=colors.get("BORDER", bg))
        self.label = tk.Label(self.frame, text=text, bg=bg, fg=fg, font=(font_family, 10))
        self.label.pack()
        self.frame.place(relx=0.5, rely=0.96, anchor="s")
        try:
            self._after = parent.after(int(toast_seconds(text) * 1000), self.dismiss)
        except Exception:
            self._after = None

    def dismiss(self):
        if self._after is not None:
            try:
                self.frame.after_cancel(self._after)
            except Exception:
                pass
            self._after = None
        try:
            self.frame.destroy()
        except Exception:
            pass


class EmptyState:
    """What a panel shows before there is anything in it: a heading and one line saying what to do."""

    def __init__(self, parent, colors, font_family="TkDefaultFont", title="Nothing here yet",
                 hint="", action=None, action_text="", bg=None):
        tk = _tk()
        self.bg = bg or parent["bg"]
        self.frame = tk.Frame(parent, bg=self.bg)
        tk.Label(self.frame, text=title, bg=self.bg, fg=colors.get("TEXT", "#f4f3f5"),
                 font=(font_family, 12, "bold")).pack(pady=(18, 4))
        if hint:
            tk.Label(self.frame, text=hint, bg=self.bg, fg=colors.get("MUTED", "#a1a3af"), font=(font_family, 10),
                     wraplength=420, justify="center").pack(pady=(0, 10))
        if action is not None and action_text:
            tk.Button(self.frame, text=action_text, command=action, bg=colors.get("ACCENT", "#ff994d"),
                      fg=colors.get("ON_ACCENT", "#14100c"), relief="flat", bd=0, cursor="hand2",
                      font=(font_family, 10, "bold"), padx=14, pady=6).pack(pady=(0, 18))

    def pack(self, **kw):
        self.frame.pack(**kw)
        return self


def focus_ring(widget, colors, font_family=None):
    """Give a control a visible focus ring, using the theme's text colour (never a hard-coded one)."""
    ring = colors.get("TEXT", "#f4f3f5")
    try:
        widget.configure(highlightthickness=2, highlightbackground=colors.get("BG", ring), highlightcolor=ring)
    except Exception:
        pass
    return widget


def hover(widget, colors, normal=None, active=None):
    """A quiet hover state: background moves to HOVER and back, foreground unchanged."""
    normal_bg = normal or widget.cget("bg")
    hover_bg = active or colors.get("HOVER", normal_bg)
    widget.bind("<Enter>", lambda e: widget.configure(bg=hover_bg), add="+")
    widget.bind("<Leave>", lambda e: widget.configure(bg=normal_bg), add="+")
    return widget
