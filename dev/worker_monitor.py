"""Tiny native window that shows what the development worker is doing. Separate from KaiYou.

It only reads the files in dev/.worker and asks the local Ollama which model is loaded. Closing it does not
stop a run; the Stop button does.
"""
import json
import os
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import urllib.request
from tkinter import ttk

import worker_status as ws

BG, PANEL, TEXT, DIM, ACCENT = "#16171a", "#1f2125", "#e8e8ea", "#9a9ca3", "#e8833a"
STATE = {"running": ("Working", ACCENT), "ready": ("Ready for review", "#5fbf7f"), "failed": ("Not ready", "#d9635f"),
         "stopped": ("Stopped", "#d0a850"), "lost": ("No longer reporting", "#d0a850")}
EVERY_MS = 2000


def clock(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    return f"{m}:{s:02d}"


def loaded_models(url="http://127.0.0.1:11434/api/ps"):
    """What Ollama holds right now, in plain words."""
    try:
        with urllib.request.urlopen(url, timeout=1.5) as r:
            models = json.load(r).get("models") or []
    except (OSError, ValueError):
        return "Ollama is not running"
    if not models:
        return "No model loaded, graphics memory is free"
    return "Loaded: " + ", ".join(f"{m.get('name', '?').removesuffix(':latest')} "
                                  f"({m.get('size_vram', 0) / 1e9:.1f} GB graphics memory)" for m in models)


def open_file(path):
    if sys.platform == "win32":
        os.startfile(path)
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


def dark_title_bar(root):
    """Windows 10/11 only; a light title bar elsewhere is harmless."""
    if sys.platform == "win32":
        try:
            import ctypes
            root.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetParent.restype = ctypes.c_void_p
            on = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(user32.GetParent(ctypes.c_void_p(root.winfo_id()))),
                                                       20, ctypes.byref(on), ctypes.sizeof(on))
        except Exception:
            pass


class Monitor:
    def __init__(self, root, folder=None, models=loaded_models):
        self.root, self.folder, self.models = root, folder, models
        self.runs, self.job, self.asking = [], None, False
        self.answers = queue.Queue()
        root.title("KaiYou | Dev worker")
        root.configure(bg=BG)
        root.minsize(380, 260)
        saved = ws.read("monitor.json", {}, folder)
        root.geometry(self._on_screen(saved.get("geometry", "")) or "430x310")
        self.on_top = tk.BooleanVar(root, value=bool(saved.get("on_top")))
        self._pin()

        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("W.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, borderwidth=0, rowheight=24,
                        bordercolor="#2c2e33", lightcolor=PANEL, darkcolor=PANEL)
        style.configure("W.Treeview.Heading", background=BG, foreground=DIM, borderwidth=0, relief="flat")
        style.map("W.Treeview", background=[("selected", "#3a3026")], foreground=[("selected", TEXT)])
        style.map("W.Treeview.Heading", background=[("active", BG)])

        body = tk.Frame(root, bg=BG, padx=14, pady=12)
        body.pack(fill="both", expand=True)
        head = tk.Frame(body, bg=BG)
        head.pack(fill="x")
        self.state = tk.Label(head, bg=BG, fg=DIM, text="Idle", font=("TkDefaultFont", 14, "bold"))
        self.state.pack(side="left")
        self.stop = tk.Button(head, text="Stop", command=self.stop_run, state="disabled", bg=PANEL, fg=TEXT,
                              activebackground="#3a3026", activeforeground=TEXT, disabledforeground="#5c5e64",
                              relief="flat", padx=12)
        self.stop.pack(side="right")
        self.info = tk.Label(body, bg=BG, fg=TEXT, anchor="w")
        self.info.pack(fill="x", pady=(4, 0))
        self.task = tk.Label(body, bg=BG, fg=DIM, anchor="w", justify="left")
        self.task.pack(fill="x", pady=(0, 8))
        foot = tk.Frame(body, bg=BG)
        foot.pack(side="bottom", fill="x", pady=(8, 0))
        tk.Checkbutton(foot, text="Keep on top", variable=self.on_top, command=self._pin, bg=BG, fg=DIM,
                       selectcolor=PANEL, activebackground=BG, activeforeground=TEXT, bd=0,
                       highlightthickness=0).pack(side="right")
        self.foot = tk.Label(foot, bg=BG, fg=DIM, anchor="w", text="")
        self.foot.pack(side="left", fill="x", expand=True)
        self.tree = ttk.Treeview(body, columns=("state", "task", "time"), show="headings", height=4,
                                 style="W.Treeview", selectmode="browse")
        for col, label, width in (("state", "Result", 110), ("task", "Recent runs", 210), ("time", "Time", 50)):
            self.tree.heading(col, text=label, anchor="w")
            self.tree.column(col, width=width, minwidth=45, stretch=col == "task")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", self.open_diff)
        self.tree.bind("<Return>", self.open_diff)
        root.bind("<Escape>", lambda e: self.close())
        root.protocol("WM_DELETE_WINDOW", self.close)
        dark_title_bar(root)
        self.refresh()

    def _on_screen(self, geometry):
        """The saved position, or "" when it would open outside every monitor."""
        m = re.fullmatch(r"(\d+)x(\d+)\+(-?\d+)\+(-?\d+)", geometry)
        if not m:
            return ""
        w, h, x, y = map(int, m.groups())
        left, top = self.root.winfo_vrootx(), self.root.winfo_vrooty()
        right, bottom = left + self.root.winfo_vrootwidth(), top + self.root.winfo_vrootheight()
        return geometry if x + w > left + 60 and x < right - 60 and top <= y < bottom - 60 else ""

    def _pin(self):
        self.root.attributes("-topmost", self.on_top.get())

    def refresh(self):
        run = ws.current(self.folder)
        state = run.get("state")
        label, color = STATE.get(state, ("Idle", DIM))
        self.state.configure(text=label, fg=color)
        if not run:
            self.info.configure(text="No runs yet")
            self.task.configure(text="Start one with dev/local_worker.py")
        else:
            took = run.get("ended", time.time() if state == "running" else run.get("beat", 0)) - run.get("started", 0)
            self.info.configure(text=f"{run.get('step')}  |  try {run.get('try')} of {run.get('tries')}  |  "
                                     f"{clock(took)}  |  {run.get('model')}" if state in ("running", "lost")
                                else f"{run.get('result')}  |  {clock(took)}")
            self.task.configure(text=run.get("task", ""))
        for label_widget in (self.info, self.task):
            label_widget.configure(wraplength=max(200, self.root.winfo_width() - 32))
        if len(self.task["text"]) > 160:
            self.task.configure(text=self.task["text"][:157] + "...")
        self.stop.configure(state="normal" if state == "running" else "disabled")

        runs = ws.read("history.json", [], self.folder)
        if runs != self.runs:
            self.runs = runs
            self.tree.delete(*self.tree.get_children())
            for i, r in enumerate(runs):
                self.tree.insert("", "end", iid=str(i), values=(
                    STATE.get(r.get("state"), ("?",))[0], r.get("task", ""), clock(r.get("ended", 0) - r.get("started", 0))))
        while not self.answers.empty():
            self.asking = False
            self.foot.configure(text=self.answers.get())
        if not self.asking:  # ask off the window thread, so a slow Ollama never freezes it
            self.asking = True
            threading.Thread(target=lambda: self.answers.put(self.models()), daemon=True).start()
        self.job = self.root.after(EVERY_MS, self.refresh)

    def stop_run(self):
        ws.request_stop(self.folder)
        self.stop.configure(state="disabled")
        self.info.configure(text="Stopping...")

    def open_diff(self, _event=None):
        picked = self.tree.selection()
        name = self.runs[int(picked[0])].get("diff") if picked else ""
        path = os.path.join(self.folder or ws.FOLDER, os.path.basename(name or ""))
        if name and os.path.isfile(path):
            open_file(path)
        elif picked:
            self.info.configure(text="That run has no code change to show")

    def close(self):
        if self.job is not None:
            self.root.after_cancel(self.job)
        ws.write("monitor.json", {"geometry": self.root.geometry(), "on_top": self.on_top.get()}, self.folder)
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    Monitor(window)
    window.mainloop()
