"""Shared guard for tests that open a native Tk window.

Some CI Windows images ship a Python whose tcl/tk8.6 directory is incomplete (ttk/treeview.tcl missing), so
`import tkinter` succeeds and `tk.Tk()` then raises _tkinter.TclError. A GUI test should skip, not fail, on
such a host. A Linux box with no display has the same problem for `tk.Tk()`.
"""


def tk_available():
    """True only when tkinter imports and a Tk root can really be created and destroyed here."""
    try:
        import tkinter as tk
    except ImportError:
        return False
    try:
        root = tk.Tk()
    except Exception:
        return False
    try:
        root.destroy()
    except Exception:
        pass
    return True
