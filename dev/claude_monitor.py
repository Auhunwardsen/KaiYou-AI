"""Tiny native window that shows what Claude Code is doing right now. Separate from KaiYou and from Claude.

Lists Claude, the helper agents it started and the local model. Click one to see its task, its latest words, the
files it changed and its steps. It reads Claude's logs on this PC and costs no tokens. The local model can be stopped
from here; closing the window stops nothing.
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
         "quiet": ("Quiet", YELLOW), "finished": ("Finished", GREEN)}
MARK = {"waiting": "Next", "running": "Now", "done": "Done", "failed": "Error", "stopped": "Stopped"}
READ_EVERY, DRAW_MS = 1.5, 500


def clock(seconds):
    s = max(0, int(seconds or 0))
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def count(n):
    return f"{n / 1000:.0f}k" if n >= 10_000 else f"{n / 1000:.1f}k" if n >= 1000 else str(n)


def loaded_text(url="http://127.0.0.1:11434/api/ps"):
    """Which local model holds graphics memory right now."""
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            models = json.load(r).get("models") or []
    except (OSError, ValueError):
        return "Ollama is not running"
    if not models:
        return "No local model loaded"
    return "Loaded: " + ", ".join(f"{claude_log.friendly_model(m.get('name'))} "
                                  f"({(m.get('size_vram') or 0) / 1e9:.1f} GB graphics memory)" for m in models)


def agent_row(key, s, now=None):
    """One agent as plain values for the window."""
    state, doing, since = s.status(now)
    if s.agent and state == "waiting":
        state, doing = "finished", "Finished its work"
    return {"key": key, "name": s.name, "model": claude_log.friendly_model(s.model) or ("Agent" if s.agent else ""), "state": state, "doing": doing,
            "since": since if s.active else None, "started": s.started, "ended": None if s.active else s.ended,
            "tokens": sum(s.tokens.values()), "context": s.context, "task": s.request, "said": s.said,
            "count": s.count, "errors": s.errors, "files": list(s.files), "steps": [dict(x) for x in s.steps],
            "background": [dict(b) for b in s.background.values()]}


def local_row(run, now=None):
    """The local model's latest job, or None when it has not worked lately."""
    now = now or time.time()
    if not run or now - run.get("beat", 0) > claude_log.SHOW_FINISHED:
        return None
    state = {"running": "working", "lost": "quiet"}.get(run.get("state"), "finished")
    doing = run.get("step", "") if state != "finished" else str(run.get("result", ""))
    return {"key": "local", "name": "Local model", "model": claude_log.friendly_model(run.get("model")), "state": state,
            "doing": doing, "since": None, "started": run.get("started"), "ended": run.get("ended"), "tokens": 0,
            "context": 0, "task": run.get("task", ""), "said": "", "count": len(run.get("steps") or []), "errors": run.get("state") == "failed",
            "files": [], "steps": list(run.get("steps") or []), "background": []}


class Monitor:
    TITLE, SAVED, NONE, HELPERS = "Claude | Live monitor", "monitor2.json", "No Claude session found", "No helpers right now"
    WORDS, AGENT_ROWS = STATE, 4

    def __init__(self, root, base=None, loaded=loaded_text):
        self.root, self.base, self.loaded = root, base, loaded
        self.news, self.closing, self.job = queue.Queue(), threading.Event(), None
        self.rows, self.loaded_line, self.picked = [], "", "main"
        self.shown = {}  # what each table shows now, so only real changes are drawn
        self.team = None
        root.title(self.TITLE)
        root.configure(bg=BG)
        root.minsize(460, 400)
        saved = ws.read(self.SAVED, {})
        root.geometry(self._on_screen(str(saved.get("geometry", ""))) or "600x560")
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
        head.pack(fill="x", pady=(0, 8))
        self.state = label(head, DIM, text="Looking", font=("TkDefaultFont", 14, "bold"))
        self.state.pack(side="left")
        self.summary = label(head, DIM)
        self.summary.pack(side="right")

        self.agents = self._table(body, self.AGENT_ROWS, (("who", 215), ("state", 92), ("doing", 220), ("time", 56)))
        self.agents.pack(fill="x")
        self.agents.bind("<<TreeviewSelect>>", self._pick)

        foot = tk.Frame(body, bg=BG)
        foot.pack(side="bottom", fill="x", pady=(8, 0))
        self.stop = tk.Button(foot, text="Stop local model", command=self.stop_local, bg=PANEL, fg=TEXT, relief="flat",
                              activebackground="#3a3026", activeforeground=TEXT, padx=8)
        tk.Checkbutton(foot, text="Keep on top", variable=self.on_top, command=self._pin, bg=BG, fg=DIM,
                       selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, bd=0,
                       highlightthickness=0).pack(side="right")
        self.foot = label(foot, DIM)
        self.foot.pack(side="left", fill="x", expand=True)

        self.title = label(body, font=("TkDefaultFont", 11, "bold"))
        self.title.pack(fill="x", pady=(10, 0))
        self.stats = label(body, DIM)
        self.stats.pack(fill="x")
        self.lines = {}
        for key, color in (("task", DIM), ("doing", TEXT), ("said", DIM), ("files", DIM), ("background", YELLOW)):
            self.lines[key] = label(body, color)
        self.steps = self._table(body, 6, (("state", 62), ("step", 430), ("time", 56)))
        self.steps.pack(side="bottom", fill="both", expand=True, pady=(8, 0))

    def _table(self, parent, height, columns):
        tree = ttk.Treeview(parent, columns=[c for c, _ in columns], show="", height=height, style="M.Treeview",
                            selectmode="browse")
        widest = max(columns, key=lambda c: c[1])[0]
        for col, width in columns:
            tree.column(col, width=width, minwidth=45, stretch=col == widest, anchor="e" if col == "time" else "w")
        for tag, color in (("failed", RED), ("running", ORANGE), ("working", ORANGE), ("thinking", ORANGE),
                           ("quiet", YELLOW), ("waiting", GREEN), ("finished", DIM), ("done", TEXT), ("stopped", DIM)):
            tree.tag_configure(tag, foreground=color)
        return tree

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
        while not self.closing.is_set():
            try:
                self.news.put((self.collect(), self.loaded()))
            except Exception as error:  # a file was half-written or moved: say so and try again
                self.news.put((self.rows, f"Could not read the status: {short(error, 80)}"))
            self.closing.wait(READ_EVERY)

    def collect(self):
        """The rows to show, the main one first. Runs on the reading thread."""
        path = claude_log.newest_log(self.base)
        if path and (self.team is None or self.team.main.path != path):
            self.team = claude_log.Team(path)
        rows = []
        if self.team is not None:
            self.team.read()
            rows = [agent_row("main", self.team.main)] + [agent_row(a.path, a) for a in self.team.listed()]
        local = local_row(ws.current())
        return rows + ([local] if local else [])

    def can_stop(self):
        return any(r["key"] == "local" and r["state"] == "working" for r in self.rows)

    # ---- drawing
    def draw(self):
        while not self.news.empty():
            self.rows, self.loaded_line = self.news.get()
        now, rows = time.time(), self.rows
        self.foot.configure(text=self.loaded_line)
        if self.can_stop():
            self.stop.pack(side="right", padx=(0, 8))
        else:
            self.stop.pack_forget()
        if rows and rows[0]["key"] == "main":
            name, color = self.WORDS[rows[0]["state"]]
            busy = sum(r["state"] in ("working", "thinking") for r in rows)
            self.state.configure(text=name, fg=color)
            self.summary.configure(text=f"{busy} of {len(rows)} working" if len(rows) > 1 else self.HELPERS)
        elif self.loaded_line:
            self.state.configure(text=self.NONE, fg=DIM)
        self._fill(self.agents, [(r["key"], r["state"], (
            r["name"] if r["key"] in ("main", "local") or not r["model"] else f"{r['model']}: {r['name']}", STATE[r["state"]][0],
            short(r["doing"], 90), clock(self._took(r, now)))) for r in rows])
        if rows:
            picked = next((r for r in rows if r["key"] == self.picked), rows[0])
            self.picked = picked["key"]
            if self.agents.selection() != (self.picked,):
                self.agents.selection_set(self.picked)
            self._details(picked, now)
        self.job = self.root.after(DRAW_MS, self.draw)

    @staticmethod
    def _took(row, now):
        return (row["ended"] or now) - (row["started"] or now)

    def _pick(self, _event=None):
        chosen = self.agents.selection()
        if chosen and chosen[0] != self.picked:
            self.picked = chosen[0]
            row = next((r for r in self.rows if r["key"] == self.picked), None)
            if row:
                self._details(row, time.time())

    def _details(self, r, now):
        self.title.configure(text=f"{r['name']}  -  {r['model']}" if r["model"] else r["name"])
        parts = [f"Time {clock(self._took(r, now))}"]
        if r["count"]:
            parts.append(f"{r['count']} steps")
        if r["errors"]:
            parts.append(f"{int(r['errors'])} with errors")
        if r["tokens"]:
            parts.append(f"{count(r['tokens'])} tokens written")
        if r["context"]:
            parts.append(f"{count(r['context'])} in memory")
        self.stats.configure(text="   ".join(parts))
        since = f"  ({clock(now - r['since'])})" if r["since"] else ""
        jobs = [f"{short(b['text'], 60)} ({clock(now - (b['started'] or now))})" for b in r["background"]]
        files = r["files"][-6:]
        text = {"task": r["task"] and "Task: " + short(r["task"], 220), "doing": "Now: " + short(r["doing"], 160) + since,
                "said": r["said"] and "Says: " + short(r["said"], 260),
                "files": files and f"Changed {len(r['files'])} file{'s' * (len(r['files']) != 1)}: " + ", ".join(files),
                "background": jobs and "In the background: " + "; ".join(jobs[-2:])}
        wrap, above = max(260, self.root.winfo_width() - 32), self.stats
        for key, widget in self.lines.items():
            if text[key]:
                widget.configure(text=text[key], wraplength=wrap)
                widget.pack(fill="x", pady=(4, 0), after=above)
                above = widget
            else:
                widget.pack_forget()
        self._fill(self.steps, [(str(i), x["state"], (MARK[x["state"]], x["text"], clock((x["ended"] or now) - x["started"])
                                if x["started"] and x["state"] != "stopped" else ""))
                                for i, x in reversed(list(enumerate(r["steps"])))], owner=self.picked)

    def _fill(self, tree, rows, owner=""):
        """Show rows of (id, tag, values). Unchanged rows are left alone, so nothing flickers."""
        key = str(tree)
        old_owner, old = self.shown.get(key, ("", []))
        if (owner, rows) == (old_owner, old):
            return
        self.shown[key] = (owner, rows)
        if owner == old_owner and [(r[0], r[2][1] if owner else "") for r in old] == [
                (r[0], r[2][1] if owner else "") for r in rows]:
            for row, before in zip(rows, old):
                if row != before:
                    tree.item(row[0], values=row[2], tags=(row[1],))
            return
        tree.delete(*tree.get_children())
        for iid, tag, values in rows:
            tree.insert("", "end", iid=iid, values=values, tags=(tag,))

    def stop_local(self):
        ws.request_stop()

    def close(self):
        self.closing.set()
        if self.job is not None:
            self.root.after_cancel(self.job)
        ws.write(self.SAVED, {"geometry": self.root.geometry(), "on_top": self.on_top.get()})
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Monitor(window)
    window.mainloop()
