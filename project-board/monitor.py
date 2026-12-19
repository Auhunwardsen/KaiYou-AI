"""Read-only native project dashboard. Runs without a KaiYou profile or AI service."""
from datetime import datetime, timezone
import tkinter as tk
from tkinter import ttk

from board import PROGRESS, STATUSES, read_board


ORDER = {status: i for i, status in enumerate(("blocked", "running", "queued", "done"))}


def summarize(snapshot, show_completed=False):
    tasks = snapshot["tasks"]
    counts = {status: sum(task["status"] == status for task in tasks) for status in STATUSES}
    visible = [task for task in tasks if show_completed or task["status"] != "done"]
    visible.sort(key=lambda task: task["updated"], reverse=True)
    visible.sort(key=lambda task: ORDER[task["status"]])
    return counts, visible


class Monitor:
    def __init__(self, root, path=PROGRESS):
        self.root = root
        self.path = path
        self.snapshot = None
        self.last_success = None
        self.failure = False
        self.poll_id = None
        self.show_completed = tk.BooleanVar(root, value=False)
        self.root.title("KaiYou | Project Monitor")
        self.root.geometry("760x460")
        self.root.minsize(520, 360)
        body = ttk.Frame(root, padding=18)
        body.pack(fill="both", expand=True)
        head = ttk.Frame(body)
        head.pack(fill="x")
        ttk.Label(head, text="Project monitor", font=("TkDefaultFont", 19, "bold")).pack(side="left")
        ttk.Button(head, text="Refresh", command=self.refresh).pack(side="right")
        self.summary = ttk.Label(body, text="Waiting for progress reports...", font=("TkDefaultFont", 12))
        self.summary.pack(anchor="w", pady=(12, 5))
        self.progress = ttk.Progressbar(body, mode="determinate", maximum=100)
        self.progress.pack(fill="x", pady=(0, 10))
        ttk.Checkbutton(body, text="Show completed tasks", variable=self.show_completed,
                        command=self.render).pack(anchor="w", pady=(0, 8))
        table = ttk.Frame(body)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("state", "task", "owner"), show="headings", selectmode="browse")
        for col, label, width in (("state", "Status", 85), ("task", "Task", 300), ("owner", "Owner", 145)):
            self.tree.heading(col, text=label)
            self.tree.column(col, width=width, minwidth=60, stretch=col == "task")
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.update_detail)
        self.detail = tk.Text(body, height=4, wrap="word", relief="flat", state="disabled",
                              font="TkDefaultFont", padx=7, pady=5)
        self.detail.pack(fill="x", pady=(9, 5))
        self.footer = ttk.Label(body, text="Waiting for the first read", anchor="w")
        self.footer.pack(fill="x")
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def refresh(self):
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
        try:
            latest = read_board(self.path)
            self.last_success = datetime.now(timezone.utc)
            self.failure = False
            if latest != self.snapshot:
                self.snapshot = latest
                self.render()
        except (OSError, ValueError):
            self.failure = True
        stamp = self.last_success.astimezone().strftime("%H:%M:%S") if self.last_success else None
        if self.failure:
            label = f"Read failed | Showing last good snapshot ({stamp})" if stamp else "Progress file unavailable | Retrying"
        else:
            label = f"Live file check: {stamp} | Refreshes every 3 seconds | Reported tasks only"
        self.footer.configure(text=label)
        self.poll_id = self.root.after(3000, self.refresh)

    def render(self):
        if self.snapshot is None:
            return
        counts, tasks = summarize(self.snapshot, self.show_completed.get())
        total = sum(counts.values())
        self.summary.configure(text=f"{counts['done']} / {total} done    |    {counts['running']} running    |    "
                                    f"{counts['blocked']} blocked    |    {counts['queued']} queued")
        self.progress["value"] = 100 * counts["done"] / total if total else 0
        selected = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for task in tasks:
            self.tree.insert("", "end", iid=task["id"], values=(task["status"].capitalize(), task["title"], task["owner"]))
        if selected and self.tree.exists(selected[0]):
            self.tree.selection_set(selected[0])
            self.tree.focus(selected[0])
        self.update_detail()

    def update_detail(self, _event=None):
        selection = self.tree.selection()
        tasks = self.snapshot["tasks"] if self.snapshot else []
        task = next((task for task in tasks if selection and task["id"] == selection[0]), None)
        if task:
            value = f"Updated {task['updated']}\n{task['detail'] or 'No details reported.'}"
        elif not self.tree.get_children():
            value = "No active tasks. Show completed tasks to see history."
        else:
            value = "Select a task to see its latest report."
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        self.detail.insert("1.0", value)
        self.detail.configure(state="disabled")

    def close(self):
        if self.poll_id is not None:
            self.root.after_cancel(self.poll_id)
            self.poll_id = None
        self.root.destroy()


def main():
    root = tk.Tk()
    Monitor(root)
    root.mainloop()


if __name__ == "__main__":
    main()
