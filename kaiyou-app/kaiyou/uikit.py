"""Small shared UI helpers: keyboard shortcuts, dialog button order, window placement.

Pure functions where possible so they test without opening a window. Nothing here imports tkinter at load time.

* Shortcuts: one modifier for the whole app (Cmd on macOS, Ctrl elsewhere). Use `accel()` to bind, `label()` and
  `tip()` to show the same shortcut in tooltips, so the binding and the text can never disagree.
* Dialog buttons: macOS and Linux put Cancel to the left of the main button; Windows puts the main button first and
  Cancel last. `button_order()` is the single place that knows.
* Right click: `bind_context()` opens a context menu the way each system expects.
"""
from __future__ import annotations

import sys

# --------------------------------------------------------------------------- #
# Shortcuts
# --------------------------------------------------------------------------- #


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


# --------------------------------------------------------------------------- #
# Dialog buttons
# --------------------------------------------------------------------------- #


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


# --------------------------------------------------------------------------- #
# Right click
# --------------------------------------------------------------------------- #


def context_sequences(platform: str | None = None) -> list[str]:
    """Events that open a context menu. macOS reports the right button as button 2 and also uses Ctrl+click."""
    return ["<Button-2>", "<Button-3>", "<Control-Button-1>"] if is_mac(platform) else ["<Button-3>"]


def bind_context(widget, handler, platform: str | None = None) -> list[str]:
    """Call `handler(event)` for a right click on `widget`."""
    seqs = context_sequences(platform)
    for seq in seqs:
        widget.bind(seq, handler, add="+")
    return seqs
