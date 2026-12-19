"""Tiny native window that shows what Claude Code is doing right now. Separate from KaiYou and from Claude.

It reads Claude's session log on this PC and costs no tokens. The bottom line shows the local model helper
(local_worker.py), which can be stopped from here. Closing the window stops nothing.
"""
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_log  # noqa: E402
import worker_status as ws  # noqa: E402

BG, PANEL, LINE, TEXT, DIM = "#16171a", "#1f2125", "#2c2e33", "#e8e8ea", "#9a9ca3"
GREEN, ORANGE, RED, YELLOW = "#5fbf7f", "#e8833a", "#d9635f", "#d0a850"
STATE = {"working": ("Working", ORANGE), "thinking": ("Thinking", ORANGE), "waiting": ("Waiting for you", GREEN),
         "quiet": ("Quiet", YELLOW)}
MARK = {"running": "Now", "done": "Done", "failed": "Error", "stopped": "Stopped"}
READ_EVERY, DRAW_MS = 1.5, 500


def clock(seconds):
    s = max(0, int(seconds or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def count(n):
    return f"{n / 1000:.0f}k" if n >= 10_000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def helper_text(url="http://127.0.0.1:11434/api/ps"):
    """The local helper's run, else which model holds graphics memory."""
    run = ws.current()
    if run.get("state") == "running":
        return f"Local helper: {run.get('step')}, {clock(time.time() - run.get('started', 0))}"
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            models = json.load(r).get("models") or []
    except (OSError, ValueError):
        return "Local helper: off"
    if not models:
        return "Local helper: idle, no model loaded"
    return "Local model loaded: " + ", ".join(
        f"{str(m.get('name', '?')).removesuffix(':latest')} ({(m.get('size_vram') or 0) / 1e9:.1f} GB graphics memory)"
        for m in models)


def snapshot(session, now=None):
    """Everything the window shows, as plain values (made on the reader thread)."""
    state, doing, since = session.status(now)
    return {"state": state, "doing": doing, "since": since, "title": session.title, "request": session.request,
            "active": session.active, "started": session.started, "ended": session.ended,
            "tokens": sum(session.tokens.values()), "context": session.context,
            "steps": [dict(s) for s in session.steps], "background": [dict(b) for b in session.background.values()]}


class Monitor:
    def __init__(self, root, base=None, helper=helper_text):
        self.root, self.base, self.helper = root, base, helper
        self.news, self.closing, self.job = queue.Queue(), threading.Event(), None
        self.snap, self.helper_line, self.shown = None, "", None
        root.title("Claude | Live monitor")
        root.configure(bg=BG)
        root.minsize(380, 280)
        saved = ws.read("monitor.json", {})
        root.geometry(self._on_screen(str(saved.get("geometry", ""))) or "460x380")
        self.on_top = tk.BooleanVar(root, value=bool(saved.get("on_top")))
        self._pin()
        self._build()
        self._dark_title_bar()
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        threading.Thread(target=self._read_loop, daemon=True).start()
        self.draw()

    # ---- layout
    def _build(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("M.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, borderwidth=0,
                        rowheight=23, bordercolor=LINE, lightcolor=PANEL, darkcolor=PANEL)
        style.map("M.Treeview", background=[("selected", "#3a3026")], foreground=[("selected", TEXT)])
        body = tk.Frame(self.root, bg=BG, padx=14, pady=12)
        body.pack(fill="both", expand=True)

        def label(parent, color=TEXT, **kw):
            return tk.Label(parent, bg=BG, fg=color, anchor="w", justify="left", padx=0, **kw)

        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.state = label(head, DIM, text="Looking for Claude", font=("TkDefaultFont", 14, "bold"))
        self.state.pack(side="left")
        self.turn = label(head, DIM)
        self.turn.pack(side="right")
        self.doing = label(body)
        self.doing.pack(fill="x", pady=(3, 0))
        self.request = label(body, DIM)
        self.request.pack(fill="x", pady=(3, 8))
        foot = tk.Frame(body, bg=BG)
        foot.pack(side="bottom", fill="x", pady=(8, 0))
        self.stop = tk.Button(foot, text="Stop helper", command=self.stop_helper, bg=PANEL, fg=TEXT, relief="flat",
                              activebackground="#3a3026", activeforeground=TEXT, padx=8)
        tk.Checkbutton(foot, text="Keep on top", variable=self.on_top, command=self._pin, bg=BG, fg=DIM,
                       selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, bd=0,
                       highlightthickness=0).pack(side="right")
        self.foot = label(foot, DIM)
        self.foot.pack(side="left", fill="x", expand=True)
        self.background = label(body, YELLOW)
        self.tree = ttk.Treeview(body, columns=("state", "step", "time"), show="", height=5, style="M.Treeview",
                                 selectmode="browse")
        for col, width in (("state", 62), ("step", 280), ("time", 56)):
            self.tree.column(col, width=width, minwidth=45, stretch=col == "step", anchor="e" if col == "time" else "w")
        for tag, color in (("failed", RED), ("running", ORANGE), ("done", TEXT), ("stopped", DIM)):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.pack(fill="both", expand=True)

    def _on_screen(self, geometry):
        """The saved position, or "" when it would open outside every monitor."""
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", geometry)
        if not m:
            return ""
        w, _h, x, y = map(int, m.groups())
        left, top = self.root.winfo_vrootx(), self.root.winfo_vrooty()
        right, bottom = left + self.root.winfo_vrootwidth(), top + self.root.winfo_vrootheight()
        return geometry if x + w > left + 60 and x < right - 60 and top <= y < bottom - 60 else ""

    def _dark_title_bar(self):
        if sys.platform != "win32":
            return
        try:
            import ctypes
            self.root.update_idletasks()
            parent = ctypes.windll.user32.GetParent
            parent.restype = ctypes.c_void_p
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(parent(ctypes.c_void_p(self.root.winfo_id()))), 20, ctypes.byref(on), 4)
        except Exception:
            pass

    def _pin(self):
        self.root.attributes("-topmost", self.on_top.get())

    # ---- reading, off the window thread
    def _read_loop(self):
        session = None
        while not self.closing.is_set():
            try:
                path = claude_log.newest_log(self.base)
                if path and (session is None or session.path != path):
                    session = claude_log.Session(path)
                if session is not None:
                    session.read()
                self.news.put((snapshot(session) if session else None, self.helper()))
            except OSError:
                pass  # the log was moved or is locked for a moment: try again
            self.closing.wait(READ_EVERY)

    # ---- drawing
    def draw(self):
        while not self.news.empty():
            self.snap, self.helper_line = self.news.get()
        now, s = time.time(), self.snap
        self.foot.configure(text=short(self.helper_line, 58))
        if self.helper_line.startswith("Local helper: ") and "," in self.helper_line and "idle" not in self.helper_line:
            self.stop.pack(side="right", padx=(0, 8))
        else:
            self.stop.pack_forget()
        if s:
            name, color = STATE[s["state"]]
            self.state.configure(text=name, fg=color)
            end = now if s["active"] else s["ended"] or now
            self.turn.configure(text=f"{clock(end - (s['started'] or end))}   {count(s['tokens'])} tokens written   "
                                     f"{count(s['context'])} in memory")
            since = f"  ({clock(now - s['since'])})" if s["since"] and s["active"] else ""
            wrap = max(220, self.root.winfo_width() - 32)
            self.doing.configure(text=short(s["doing"], 120) + since, wraplength=wrap)
            self.request.configure(text="You asked: " + short(s["request"], 130) if s["request"] else s["title"],
                                   wraplength=wrap)
            jobs = [f"{short(b['text'], 60)} ({clock(now - (b['started'] or now))})" for b in s["background"]]
            if jobs:
                self.background.configure(text="In the background: " + "; ".join(jobs[-2:]), wraplength=wrap)
                self.background.pack(fill="x", pady=(0, 6), before=self.tree)
            else:
                self.background.pack_forget()
            self._draw_steps(s["steps"], now)
        elif self.helper_line:
            self.state.configure(text="No Claude session found", fg=DIM)
        self.job = self.root.after(DRAW_MS, self.draw)

    def _draw_steps(self, steps, now):
        rows = [(x["state"], (MARK[x["state"]], x["text"], clock((x["ended"] or now) - x["started"])
                              if x["started"] and x["state"] != "stopped" else "")) for x in reversed(steps)]
        if rows == self.shown:
            return
        old = self.shown or []
        self.shown = rows
        if len(old) == len(rows) and [r[1][1] for r in old] == [r[1][1] for r in rows]:  # only times or marks changed
            for item, row, before in zip(self.tree.get_children(), rows, old):
                if row != before:
                    self.tree.item(item, values=row[1], tags=(row[0],))
            return
        self.tree.delete(*self.tree.get_children())
        for state, values in rows:
            self.tree.insert("", "end", values=values, tags=(state,))

    def stop_helper(self):
        ws.request_stop()

    def close(self):
        self.closing.set()
        if self.job is not None:
            self.root.after_cancel(self.job)
        ws.write("monitor.json", {"geometry": self.root.geometry(), "on_top": self.on_top.get()})
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Monitor(window)
    window.mainloop()
