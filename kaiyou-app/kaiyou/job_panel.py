"""Native window onto the same local generation queue as /jobs."""
import tkinter as tk
from tkinter import messagebox

from kaiyou import jobs


def row(job):
    active = job.state in jobs.ACTIVE
    state = "stopping" if active and job.cancel else job.shown_state
    progress = job.progress if active else job.note
    if active and job.percent is not None:
        progress = f"{job.percent}%  {progress}"
    return job.id, state, job.kind, job.title, progress


class JobPanel:
    def __init__(self, hub):
        self.hub = hub
        self.queue = jobs.get_queue()
        board = hub.board
        win = self.win = tk.Toplevel(hub.win, bg=hub.colors["BG"])
        win.title("Generation jobs - KaiYou")
        win.transient(hub.win)
        win.minsize(board.px(560), board.px(300))
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.bind("<Escape>", lambda event: self.close())
        box = tk.Frame(win, bg=hub.colors["BG"], padx=board.px(16), pady=board.px(14))
        box.pack(fill="both", expand=True)
        self.heading = board._label(box, "Generation jobs", 15, hub.ink, bold=True)
        self.heading.pack(anchor="w", pady=(0, 10))
        actions = tk.Frame(box, bg=hub.colors["BG"])
        actions.pack(side="bottom", fill="x", pady=(12, 0))
        self.buttons = {}
        for key, text in (("pause","Pause"), ("resume","Resume"), ("cancel_job","Cancel job"),
                          ("draft","Copy to chat")):
            button = board._btn(actions, text, lambda op=key: self.action(op))
            button.pack(side="left", padx=(0, 6))
            self.buttons[key] = button
        self.detail = board._label(box, "", hub.font_size, hub.ink, justify="left", wraplength=board.px(525))
        self.detail.pack(side="bottom", fill="x", pady=(10,0))
        self.table = board._table(box, [("id","ID",55), ("state","Status",98), ("kind","Type",95),
                                       ("task","Job",240), ("p","Progress",190)], 8)
        self.table.bind("<<TreeviewSelect>>", self.select)
        self.tick = None
        self.refresh()
        self.table.focus_set()

    def selected(self):
        selection = self.table.selection()
        return self.queue.get(selection[0]) if selection else None

    def select(self, event=None):
        job = self.selected()
        active = job and job.state in jobs.ACTIVE and not job.cancel
        enabled = dict(pause=active and not job.paused, resume=active and job.paused,
                       cancel_job=active, draft=job and not active and job.cmd and job.state not in jobs.ACTIVE)
        for key, button in self.buttons.items():
            button.configure(state="normal" if enabled[key] else "disabled")
        detail = "No jobs yet. Start an image, video or 3D job in chat."
        if job:
            detail = f"{job.title}  ·  {row(job)[1]}\n{row(job)[-1] or job.cmd or job.kind}"
        self.detail.configure(text=detail[:320])

    def refresh(self):
        if self.tick is not None:
            self.win.after_cancel(self.tick)
        items = list(reversed(self.queue.listing()))
        self.heading.configure(text=f"Generation jobs   /   {sum(j.state in jobs.ACTIVE for j in items)} active")
        obsolete = set(self.table.get_children()) - {str(j.id) for j in items}
        if obsolete:
            self.table.delete(*obsolete)
        for pos, job in enumerate(items):
            key = str(job.id)
            if not self.table.exists(key):
                self.table.insert("", pos, iid=key, values=row(job))
            else:
                self.table.item(key, values=row(job))
        if items and not self.table.selection():
            key = str(items[0].id)
            self.table.selection_set(key)
            self.table.focus(key)
        self.select()
        self.tick = self.win.after(1500, self.refresh)

    def action(self, operation):
        job = self.selected()
        if not job:
            return
        if operation == "draft":
            if job.state in jobs.ACTIVE or not job.cmd:
                return
            chat = self.hub.navigate("chat")
            if chat._input_text().strip() and not messagebox.askyesno(
                    "Replace draft?", "Replace the unsent message with this command?", parent=self.win):
                return
            chat.fill_input(job.cmd)
            self.close()
            return
        if operation == "cancel_job" and not messagebox.askyesno(
                "Cancel job?", f"Stop job {job.id} at the next checkpoint?", parent=self.win):
            return
        actions = {"pause":self.queue.pause, "resume":self.queue.resume, "cancel_job":self.queue.cancel_job}
        actions[operation](job.id)
        self.refresh()

    def close(self):
        if self.tick is not None:
            self.win.after_cancel(self.tick)
            self.tick = None
        self.win.destroy()
