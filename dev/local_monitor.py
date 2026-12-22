"""Small native window for the local open-source team only. Separate from KaiYou and from the Claude monitor.

Shows the current task, every local agent with its steps, and all assignments with their results. Type a task and
press Start to put the team to work without Claude: tested changes are kept on the branch `local-model`. It reads
run_assignments.py's status and OpenCode's own records on this PC (read-only). OpenCode's format is internal
(checked with 2.6.4); if an update changes it, only the list of agents goes missing.
"""
import json
import ntpath
import os
import pathlib
import sqlite3
import subprocess
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import claude_monitor as cm  # noqa: E402
import handoff  # noqa: E402
import work_log  # noqa: E402
import worker_status as ws  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STORE = os.path.join(os.path.expanduser("~"), ".local", "share", "opencode", "opencode.db")
TREE = "KaiYou-AI-local"
FOLDER = os.path.join(os.path.dirname(os.path.dirname(HERE)), TREE)
SYNC_EVERY = 120  # seconds between updates of the live handoff
HINT = "What should the local team do? One small change works best."
DOING = {"read": "Reading", "edit": "Editing", "write": "Writing", "grep": "Searching for", "glob": "Looking for",
         "subagent": "Starting"}
RESULT = {"ready": "done", "failed": "failed", "stopped": "stopped"}


def load(text):
    try:
        data = json.loads(text)
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def step(kind, data, start, end):
    """One stored part of a session as a step for the window, or None."""
    start, end = start / 1000, end / 1000
    if kind == "reasoning":
        return {"text": "Thinking", "state": "done", "started": start, "ended": end}
    if kind != "tool":
        return None
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    args = state.get("input") if isinstance(state.get("input"), dict) else {}
    target = args.get("agent") or args.get("pattern") or os.path.basename(str(args.get("path") or args.get("filePath") or ""))
    status = {"completed": "done", "error": "failed"}.get(state.get("status"), "running")
    return {"text": cm.short(f"{DOING.get(data.get('name'), data.get('name'))} {target}", 90), "state": status,
            "started": start, "ended": None if status == "running" else end}


def agents(since, running, store=None):
    """Every local agent session started since then, oldest first, as rows for the window."""
    store = store or STORE
    if not os.path.isfile(store):
        return []
    db = sqlite3.connect(pathlib.Path(store).as_uri() + "?mode=ro", uri=True, timeout=1)
    try:
        sessions = db.execute("select id, agent, title, directory, time_created, time_updated, time_idle, tokens_output, "
                              "idle_outcome from session_v2 where time_created >= ? order by time_created",
                              (int(since * 1000) - 1000,)).fetchall()
        rows = []
        for sid, agent, title, folder, made, updated, idle, tokens, outcome in sessions:
            if ntpath.basename((folder or "").rstrip("\\/")) != TREE:
                continue
            parts = [(k, load(d), a, b) for k, d, a, b in db.execute(
                "select type, data, time_created, time_updated from session_part where session_id = ? "
                "order by time_created", (sid,))]
            asked = db.execute("select data from session_message where session_id = ? and type = 'user' order by seq limit 1",
                               (sid,)).fetchone()
            steps = [s for s in (step(*p) for p in parts) if s]
            said = [d.get("text") for k, d, _a, _b in parts if k == "text" and d.get("text")]
            active = running and not idle
            files = [s["text"].split(" ", 1)[1] for s in steps if s["text"].startswith(("Editing ", "Writing "))
                     and s["state"] == "done"]
            last = steps[-1]["text"] if steps else "Reading its instructions"
            rows.append({
                "key": sid, "name": (agent or "agent").capitalize() + (f": {title}" if title else ""), "model": "",
                "state": "working" if active else "finished", "doing": last if active else "Finished its work"
                if outcome in (None, "succeeded") else f"Ended: {outcome}", "since": None, "started": made / 1000,
                "ended": None if active else (idle or updated) / 1000, "tokens": tokens or 0, "context": 0,
                "task": str(load(asked[0] if asked else "").get("text") or ""), "said": said[-1] if said else "",
                "count": len(steps), "errors": sum(s["state"] == "failed" for s in steps),
                "files": list(dict.fromkeys(files)), "steps": steps[-60:], "background": []})
        return rows
    finally:
        db.close()


def task_row(run, done, todo):
    """The current run; its steps are all assignments with their results."""
    steps = []
    for t in todo:
        d = done.get(t["id"], {})
        now = run.get("state") == "running" and run.get("task") == t["title"]
        state = "running" if now else RESULT.get(d.get("state"), "waiting")
        ended = None if now else d.get("time")
        steps.append({"text": t["title"] + (f"  ({d['review']})" if d.get("review") and not now else ""), "state": state,
                      "started": run.get("started") if now else ended - d.get("seconds", 0) if ended else None, "ended": ended})
    used = f"{run['helpers']} of {run['limit']} helpers used" + (f" ({run['load']})" if run.get("load") else "") if run.get(
        "limit") else ""
    passed = sum(d.get("state") == "ready" for d in done.values())
    state = {"running": "working", "lost": "quiet"}.get(run.get("state"), "finished")
    return {"key": "main", "name": "All assignments", "model": "", "state": state,
            "doing": run.get("step", "") if state == "working" else str(run.get("result") or "Nothing is running"),
            "since": None, "started": run.get("started"), "ended": None if state == "working" else run.get("ended"),
            "tokens": 0, "context": 0, "task": run.get("task", ""), "said": f"{passed} of {len(todo)} assignments passed their tests" + (f". {used}" if used else ""),
            "count": 0, "errors": 0, "files": [], "steps": steps[::-1], "background": []}


class LocalMonitor(cm.Monitor):
    TITLE, SAVED, NONE, HELPERS = "Local team | Live monitor", "local_monitor.json", "No local run yet", "No agents yet"
    WORDS, AGENT_ROWS = dict(cm.STATE, finished=("Idle", cm.GREEN)), 7

    def _build(self):
        super()._build()
        self.runner, self.synced = None, 0
        box = tk.Frame(self.stop.master.master, bg=cm.BG)
        box.pack(side="bottom", fill="x", pady=(8, 0), before=self.agents)
        self.ask = tk.Entry(box, bg=cm.PANEL, fg=cm.DIM, insertbackground=cm.TEXT, relief="flat",
                            highlightthickness=1, highlightbackground=cm.LINE, highlightcolor=cm.ORANGE)
        self.ask.insert(0, HINT)
        self.ask.bind("<FocusIn>", self._clear_hint)
        self.ask.bind("<Return>", lambda e: self.start_task())
        self.ask.pack(fill="x", ipady=5)
        row = tk.Frame(box, bg=cm.BG)
        row.pack(fill="x", pady=(6, 0))
        self.buttons = {}
        for text, action in (("Start", self.start_task), ("Continue list", self.start), ("Take over", self.take_over),
                             ("Chat", self.chat),
                             ("Last change", self.show_change), ("Work log", self.open_log),
                             ("Handoff", self.open_handoff)):
            self.buttons[text] = tk.Button(row, text=text, command=action, bg=cm.PANEL, fg=cm.TEXT, relief="flat",
                                           activebackground="#3a3026", activeforeground=cm.TEXT, padx=8)
            self.buttons[text].pack(side="left", padx=(0, 6))
        self.note = tk.Label(box, bg=cm.BG, fg=cm.YELLOW, anchor="w", justify="left")
        self.note.pack(fill="x")

    # ---- putting the team to work
    def _clear_hint(self, _event=None):
        if self.ask.get() == HINT:
            self.ask.delete(0, "end")
            self.ask.configure(fg=cm.TEXT)

    def say(self, text):
        self.note.configure(text=text, wraplength=max(260, self.root.winfo_width() - 32))

    def busy(self):
        return (self.runner is not None and self.runner.poll() is None) or ws.current().get("state") == "running"

    def start_task(self):
        text = self.ask.get().strip()
        if not text or text == HINT:
            return self.say("Type what the team should do first.")
        if self.busy():
            return self.say("The team is still working. Wait for it, or stop it first.")
        if self.start("--only", work_log.add_task(text)):
            self.ask.delete(0, "end")

    def start(self, *extra):
        """Run the assignments in the background. Without extra, everything that has not passed yet."""
        if self.busy():
            return self.say("The team is still working. Wait for it, or stop it first.")
        if not os.path.isdir(FOLDER):
            return self.say(f"The folder {TREE} is missing. See docs/evidence/LOCAL_MODELS.md.")
        os.makedirs(ws.FOLDER, exist_ok=True)
        python = sys.executable.replace("pythonw.exe", "python.exe")
        with open(os.path.join(ws.FOLDER, "runner.txt"), "w", encoding="utf-8") as out:
            self.runner = subprocess.Popen(
                [python, "-B", os.path.join(HERE, "run_assignments.py"), FOLDER, *extra], stdin=subprocess.DEVNULL,
                stdout=out, stderr=subprocess.STDOUT, env=dict(os.environ, PYTHONUTF8="1"),
                creationflags=0x08000000 if sys.platform == "win32" else 0)
        self.say("Started. It pauses by itself when you open a game.")
        return True

    def take_over(self):
        """For when Claude is out of tokens: the handoff manager picks small TODO items and the team does them."""
        self.start("--take-over")

    def draw(self):
        super().draw()
        if self.runner is not None and self.runner.poll() is not None:
            with open(os.path.join(ws.FOLDER, "runner.txt"), encoding="utf-8", errors="replace") as f:
                lines = [x for x in f.read().splitlines() if x.strip()]
            self.say(cm.short(lines[-1], 200) if lines else "Finished.")
            self.runner = None

    def chat(self):
        if self.busy():
            return self.say("Chat uses the same files. Wait for the team, or stop it first.")
        if sys.platform != "win32":
            return self.say(f"Run 'opencode --standalone' in the folder {TREE}.")
        subprocess.Popen(["cmd", "/c", os.path.join(HERE, "OpenCode.bat")], creationflags=subprocess.CREATE_NEW_CONSOLE)

    def show_change(self):
        for run in ws.read("history.json", []):
            path = os.path.join(ws.FOLDER, os.path.basename(run.get("diff") or "-"))
            if run.get("diff") and os.path.isfile(path):
                return self._open(path)
        self.say("No change yet.")

    def collect(self):
        if time.time() - self.synced > SYNC_EVERY:
            self.synced = time.time()
            try:
                handoff.save()
            except (OSError, ValueError):
                pass  # tried again at the next turn
        run = ws.current()
        rows = [task_row(run, ws.read(work_log.RECORDS, {}), work_log.tasks())]
        try:
            rows += agents(run.get("started") or time.time(), run.get("state") == "running")
        except sqlite3.Error:
            pass  # busy for a moment, or a newer OpenCode: the assignments still show
        return rows

    def can_stop(self):
        return bool(self.rows) and self.rows[0]["state"] == "working"

    def open_log(self):
        if not os.path.isfile(work_log.PATH):
            return self.say("The team has not finished a task yet.")
        self._open(work_log.PATH)

    def open_handoff(self):
        handoff.save()
        self._open(handoff.PATH)

    @staticmethod
    def _open(path):
        if sys.platform == "win32":
            subprocess.Popen(["notepad.exe", path])
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", path])


if __name__ == "__main__":
    window = tk.Tk()
    LocalMonitor(window)
    window.mainloop()
