"""Tk helpers for tools that can run inside a hub page."""

import tkinter as tk


def mount_frame(parent: tk.Misc, background: str) -> tk.Frame:
    """Give a mounted tool a bind tag that reaches its current and future children."""
    frame = tk.Frame(parent, bg=background)
    owner = parent.winfo_toplevel()
    tag = str(frame)

    def add_bind_tag(event):
        widget = event.widget
        if not isinstance(widget, tk.Misc) or not str(widget).startswith(tag + "."):
            return
        tags = widget.bindtags()
        if tag not in tags:
            # Match Tk's order for a standalone tool: widget, class, tool, containing window, all.
            widget.bindtags((*tags[:2], tag, *tags[2:]))

    map_binding = owner.bind("<Map>", add_bind_tag, add="+")

    def unbind(event):
        if event.widget is frame:
            owner.unbind("<Map>", map_binding)

    frame.bind("<Destroy>", unbind, add="+")
    frame.pack(fill="both", expand=True)
    return frame
