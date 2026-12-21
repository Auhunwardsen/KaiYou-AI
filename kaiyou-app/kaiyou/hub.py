"""A single native shell. Load creative tools on demand and preserve each open workspace."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tkinter as tk
from tkinter import ttk

from kaiyou import learn, owned, theme, uikit
from kaiyou.hub_icons import symbol
from kaiyou.guide_index import MAX_JOBS

ACCENTS = {"Amber": "Orange", "Mint": "Teal", "Blue": "Blue", "Lilac": "Purple"}
NAV_SHORTCUTS = {"center": "d", "settings": "comma"}
OPTIONS = {
    "Readability": ("Standard", "Larger text", "High contrast", "Larger text and high contrast"),
    "Accent": ("Match workspace", *ACCENTS), "Row spacing": ("Standard", "Compact", "Roomy"),
    "Live refresh": ("4 seconds", "2 seconds", "10 seconds", "30 seconds", "Manual"),
    "Worker filter": ("All", "In progress", "Needs attention", "Completed"),
    "Sort workers": ("Priority", "Name", "Most recent"),
    "Overview cards": ("Show", "Hide"), "Navigation": ("Auto", "Compact", "Expanded"),
    "Local learners": tuple(f"{n} slots" for n in (4, 1, 2, 3, *range(5, MAX_JOBS + 1))) + ("Paused",),
    "Start page": ("Command Center", "Project progress", "Workspace", "Knowledge", "Learning controls", "Activity"),
    "Compact labels": ("Icons", "Icons and abbreviations"),
}
DEFAULTS = {k: choices[0] for k, choices in OPTIONS.items()}


class Hub:
    def __init__(self, board, outer):
        self.board, self.win, self.svc = board, board.win, board.svc
        self.home = outer
        self.colors = board.colors
        self.font_family = board.font_family
        self.px = board.px
        self.alt = "Option" if uikit.is_mac() else "Alt"
        self.pages = {"center": outer}
        self.apps = {}
        self.buttons = {}
        self.current = "center"
        self.content = board.center
        self.fl = None
        self.prefs = DEFAULTS.copy()
        try:
            saved = json.loads(self.svc.store.kv_get("hub_layout", "{}"))
            old_limit = str(saved.get("Local learners", "")).split(" ")[0]
            if old_limit.isdecimal() and int(old_limit) > MAX_JOBS:
                saved["Local learners"] = f"{MAX_JOBS} slots"
                self.svc.store.kv_set("hub_layout", json.dumps(saved))
            self.prefs.update({k: v for k, v in saved.items() if k in OPTIONS and v in OPTIONS[k]})
        except (AttributeError, TypeError, ValueError):
            pass
        self.rail = tk.Frame(self.win, bg=self.colors["PANEL2"], width=self.px(205))
        self.rail.pack(side="left", fill="y", before=outer)
        self.rail.pack_propagate(False)
        tk.Frame(self.rail, bg=self.colors["BORDER"], width=1).pack(side="right", fill="y")
        self.brand = tk.Label(self.rail, text="KaiYou", bg=self.colors["PANEL2"], fg=self.colors["TEXT"],
                              anchor="w", font=(self.font_family, 19, "bold"))
        self.brand.pack(fill="x", padx=self.px(16), pady=(self.px(16), self.px(10)))
        self.brand_rule = tk.Frame(self.rail, bg=self.colors["BORDER"], height=1)
        self.brand_rule.pack(fill="x", padx=self.px(12))
        self.groups = []
        for title, items in (("WORKSPACE", [("center","Command Center","CC"),("project","Project progress","PR"),("chat","Workspace","AI")]),
                             ("CREATE", [("fl","FL Companion","FL"),("editor","Quick Editor","ED"),("skins","Skin Studio","3D")]),
                             ("LEARNING", [("library","Knowledge","KB"),("controls","Learning controls","LC"),("activity","Activity","AC")]),
                             ("STUDIO", [("studio","Studio","ST"),("tree","World Tree","WT")]),
                             ("PERSONALIZE", [("settings","Hub settings","UI")])):
            name = tk.Label(self.rail, text=title, bg=self.colors["PANEL2"], fg=self.colors["MUTED"], font=(self.font_family, 8, "bold"), anchor="w")
            name.pack(fill="x", padx=19, pady=(11, 6))
            self.groups.append((name, title))
            for key, label, short in items:
                btn = tk.Button(self.rail, text=label, anchor="w", bg=self.colors["PANEL2"], fg=self.colors["MUTED"], command=lambda k=key: self.navigate(k),
                                font=(self.font_family, 10, "bold"), bd=0, relief="flat", cursor="hand2",
                                activebackground=self.colors["HOVER"], activeforeground=self.colors["TEXT"], padx=11, pady=8)
                btn.pack(fill="x", padx=self.px(8), pady=1)
                self.buttons[key] = (btn, label, short)
        self.tip = None
        self.symbols = {}
        for i, (key, (btn, label, _)) in enumerate(self.buttons.items(), 1):
            btn.configure(compound="left", takefocus=True, highlightthickness=1, highlightbackground=self.colors["PANEL2"],
                          highlightcolor=self.colors["TEXT"], padx=8, pady=6)
            btn.bind("<Return>", lambda e, k=key: (self.navigate(k), "break")[1])
            self.win.bind(f"<{self.alt}-Key-{i % 10}>", lambda e, k=key: self.open_from_keyboard(k))
            btn.bind("<Up>", lambda e, index=i-2: self.focus_navigation(index))
            btn.bind("<Down>", lambda e, index=i: self.focus_navigation(index))
            btn.bind("<Home>", lambda e: self.focus_navigation(0))
            btn.bind("<End>", lambda e: self.focus_navigation(-1))
            for sequence in ("<Enter>", "<FocusIn>"):
                btn.bind(sequence, lambda e, k=key, name=label, n=i: self.hint(e.widget, k, name, n%10))
            for sequence in ("<Leave>", "<FocusOut>", "<Button-1>"):
                btn.bind(sequence, lambda e: self.hide_hint())
        self.last_compact = None
        self.win.bind("<Configure>", self.resize, add="+")
        for key, shortcut in NAV_SHORTCUTS.items():
            uikit.accel(self.win, shortcut, lambda e, k=key: self.open_from_keyboard(k))
        self.win.bind("<F6>", self.switch_focus)
        self.apply()
        start = next((key for key, (_, label, _) in self.buttons.items() if label == self.prefs["Start page"]), "center")
        self.win.after_idle(lambda: self.navigate(start))
        from kaiyou.hub_menu import install
        install(self)

    def focus_navigation(self, index):
        buttons = tuple(self.buttons.values())
        buttons[index % len(buttons)][0].focus_set()
        return "break"

    def open_from_keyboard(self, key):
        self.navigate(key)
        self.buttons[key][0].focus_set()
        return "break"

    def switch_focus(self, event):
        rail_buttons = {button for button, _, _ in self.buttons.values()}
        if event.widget in rail_buttons:
            page = self.content
            first = page.tk_focusNext()
            if str(first).startswith(f"{page}."):
                first.focus_set()
                self.hide_hint()
        else:
            self.buttons[self.current][0].focus_set()
        return "break"

    def hide_hint(self):
        if self.tip:
            self.tip.destroy()
            self.tip = None

    def hint(self, button, key, label, number):
        self.hide_hint()
        if not self.last_compact:
            return
        self.tip = tk.Toplevel(self.win)
        self.tip.overrideredirect(True)
        x = button.winfo_rootx() + button.winfo_width() + self.px(6)
        y = button.winfo_rooty()
        self.tip.geometry(f"+{x}+{y}")
        shortcut = NAV_SHORTCUTS.get(key)
        alternate = uikit.label(shortcut) if shortcut else f"{self.alt}+{number}"
        tk.Label(self.tip, text=f"{label} ({alternate})", fg=self.colors["TEXT"], bg=self.colors["HOVER"],
                 padx=self.px(theme.SPACE["md"]), pady=self.px(theme.SPACE["sm"]),
                 font=(self.font_family,10,"bold")).pack()

    def resize(self, event=None):
        if event is not None and event.widget is not self.win:
            return
        mode = self.prefs["Navigation"]
        width = self.win.winfo_width()
        compact = mode == "Compact" or width < self.px(935) or (mode == "Auto" and width < self.px(1170))
        dense = self.win.winfo_height() < self.px(740)
        if compact == self.last_compact and dense == self._dense_rail:
            return
        self.hide_hint()
        self.last_compact = compact
        self._dense_rail = dense
        abbreviations = self.prefs["Compact labels"] == "Icons and abbreviations"
        self.rail.configure(width=self.px((83 if abbreviations else 71) if compact else
                                         (239 if self.font_size == 12 else 205)))
        self.brand.configure(text="K" if compact else "KaiYou", anchor="center" if compact else "w")
        self.brand.pack_configure(pady=(self.px(9 if dense else 16), self.px(7 if dense else 10)))
        for label, title in self.groups:
            label.configure(text="" if compact else title, fg=self.ink if self.high_contrast else self.colors["MUTED"],
                            font=(self.font_family, 2 if compact else 8, "bold"))
            label.pack_configure(padx=self.px(16), pady=(self.px(4 if dense else 7), 2))
        for btn, label, short in self.buttons.values():
            btn.configure(pady=self.px(3 if dense else 6))
            if compact and btn.cget("image") and not abbreviations:
                btn.configure(text=label, compound="none", anchor="center")
            elif compact:
                btn.configure(text=short, compound="left", anchor="center")
            else:
                btn.configure(text="  " + label, compound="left", anchor="w")

    def paint(self):
        c = self.colors
        for key, (btn, _, _) in self.buttons.items():
            selected = key == self.current
            fg = self.color if selected else self.ink
            if (key, fg) not in self.symbols:
                self.symbols[key, fg] = symbol(self.win, key, fg, size=self.px(21))
            icon = self.symbols[key, fg]
            background = self.selected_bg if selected else c["PANEL2"]
            btn.configure(fg=fg, bg=background, image=icon or "", highlightbackground=background,
                          activeforeground=self.color if selected else c["TEXT"],
                          highlightcolor=c["TEXT"] if self.high_contrast else self.color,
                          font=(self.font_family, self.font_size, "bold" if selected else "normal"))

    def apply(self):
        b, p = self.board, self.prefs
        c = self.colors
        accent = ACCENTS.get(p["Accent"])
        if accent:
            self.color, self.active_color, self.selected_bg, self.on_accent = theme.accent_colors(accent, c["MODE"])
        else:
            self.color, self.active_color, self.selected_bg, self.on_accent = (
                c["ACCENT"], c["ACCENT_HI"], c["ACCENT_BG"], c["ON_ACCENT"])
        self.high_contrast = "high contrast" in p["Readability"].lower()
        self.ink = c["TEXT"] if self.high_contrast else c["SOFT"]
        self.font_size = 12 if p["Readability"].startswith("Larger text") else 10
        self.last_compact = None
        for widget in (b.result, b.act, b.query, b.topic, b.worker_detail):
            widget.configure(font=(self.font_family, self.font_size), fg=self.ink)
        b.act.tag_configure("muted", foreground=self.ink if self.high_contrast else self.colors["MUTED"])
        for value, detail in b.metrics:
            detail.configure(fg=self.ink, font=(self.font_family, self.font_size))
        style = ttk.Style(self.win)
        style.configure("Dash.Treeview", font=(self.font_family, self.font_size), foreground=self.ink)
        style.configure("Dash.Treeview.Heading", font=(self.font_family, self.font_size,"bold"), foreground=self.ink)
        style.map("Dash.Treeview", background=[("selected", c["HOVER"] if self.high_contrast else self.selected_bg)],
                  foreground=[("selected", self.ink)])
        style.configure("Dash.Horizontal.TProgressbar", background=self.color)
        self.paint()
        self.brand.configure(fg=self.color)
        self.resize()
        b.refresh_ms = 0 if p["Live refresh"] == "Manual" else int(p["Live refresh"].split()[0])*1000
        b.worker_filter = p["Worker filter"]
        b.sort_order = p["Sort workers"]
        style.configure("Dash.Treeview", rowheight=self.px({"Compact": 29, "Standard": 39, "Roomy": 48}[p["Row spacing"]]))
        if p["Overview cards"] == "Hide":
            b.stats.pack_forget()
        elif not b.stats.winfo_manager():
            b.stats.pack(fill="x", pady=(0,14), before=b.worker_panel)
        for state in ("running", "busy"):
            b.workers.tag_configure(state, foreground=self.color)
        for obj in b.accent_widgets:
            self.paint_accent(obj)
        for item in b.logo.find_all():
            b.logo.itemconfigure(item, fill=self.color)
        b.result.tag_configure("title", foreground=self.color, font=(self.font_family, self.font_size+1, "bold"))
        if hasattr(self, "fields"):
            for obj in self.fields.values():
                obj.configure(font=(self.font_family, self.font_size))
            for label in self.settings_labels:
                label.configure(font=(self.font_family, self.font_size, "bold"), fg=self.ink)
            self.keys_help.configure(font=(self.font_family, self.font_size), fg=self.ink)
            self.paint_accent(self.save_button)
        if hasattr(self, "tasks"):
            self.tasks.tag_configure("running", foreground=self.color)
            self.project_detail.configure(font=(self.font_family, self.font_size), fg=self.ink)
        jobs = getattr(self.svc, "guide_workers", None)
        if jobs:
            jobs.limit = 0 if p["Local learners"] == "Paused" else int(p["Local learners"].split()[0])
            jobs.wake.set()

    def paint_accent(self, button):
        button.configure(bg=self.color, fg=self.on_accent, activebackground=self.active_color,
                         activeforeground=self.on_accent)

    def settings(self, page):
        title = tk.Label(page, text="Hub settings", bg=self.colors["BG"], fg=self.colors["TEXT"], font=(self.font_family, 20, "bold"))
        title.pack(anchor="w", padx=26, pady=(22, 2))
        self.feedback = tk.Label(page, bg=self.colors["BG"], fg=self.colors["MUTED"], text=f"Up to {MAX_JOBS} local jobs. A maximum of four work at once.", font=(self.font_family, 10))
        self.feedback.pack(anchor="w", padx=28, pady=(0, 14))
        panel = tk.Frame(page, bg=self.colors["PANEL2"], padx=20, pady=14)
        panel.pack(fill="x", padx=26)
        self.fields = {}
        self.settings_labels = []
        for i, (name, options) in enumerate(OPTIONS.items()):
            row, col = divmod(i, 2)
            panel.columnconfigure(col, weight=1, uniform="options")
            label = tk.Label(panel, text=name, bg=self.colors["PANEL2"], fg=self.ink, font=(self.font_family,self.font_size,"bold"))
            label.grid(row=row*2, column=col, sticky="w", padx=9, pady=(4,2))
            self.settings_labels.append(label)
            box = ttk.Combobox(panel, style="Dash.TCombobox", values=options, state="readonly", font=(self.font_family,self.font_size))
            box.set(self.prefs[name])
            box.grid(row=row*2+1, column=col, sticky="ew", padx=9, pady=(0,5))
            self.fields[name] = box
        row = tk.Frame(page, bg=self.colors["BG"])
        row.pack(fill="x", padx=26, pady=(12, 8))
        self.save_button = self.board._btn(row, "Apply changes", self.save, True)
        self.paint_accent(self.save_button)
        self.save_button.pack(side="left")
        restore = self.board._btn(row, "Restore defaults", lambda: self.save(True))
        restore.pack(side="left", padx=12)
        workspace = self.board._btn(row, "Workspace settings", self.workspace_settings)
        workspace.pack(side="right")
        for button in (self.save_button, restore, workspace):
            button.configure(takefocus=True, highlightthickness=1, highlightbackground=self.colors["BG"], highlightcolor=self.colors["TEXT"])
            button.bind("<Return>", lambda e: (e.widget.invoke(), "break")[1])
        self.keys_help = tk.Label(page, text="F6 switches between navigation and content. Use arrow keys in navigation.",
                                  bg=self.colors["BG"], fg=self.ink, font=(self.font_family, self.font_size))
        self.keys_help.pack(anchor="w", padx=28)

    def workspace_settings(self):
        self.navigate("chat")
        self.apps["chat"].open_settings()

    def save(self, reset=False):
        self.prefs = DEFAULTS.copy() if reset else {name: obj.get() for name, obj in self.fields.items()}
        self.svc.store.kv_set("hub_layout", json.dumps(self.prefs))
        for name, obj in self.fields.items():
            obj.set(self.prefs[name])
        self.apply()
        self.feedback.configure(text="Preferences saved. Changes are active.", fg=self.color)
        self.board.refresh(True)

    def navigate(self, key, path=None):
        b = self.board
        tabs = {"center":b.center, "library":b._library, "controls":b.controls, "activity":b.history,
                "tree": b.tree_page, "studio": b.studio_page}
        target = "center" if key in tabs else key
        for frame in self.pages.values():
            frame.pack_forget()
        self.hide_hint()
        self.current = key
        self.paint()
        page = self.pages.get(target)
        if page is None:
            page = self.pages[target] = tk.Frame(self.win, bg=self.colors["BG"])
        self.content = tabs.get(key, page)
        page.pack(fill="both", expand=True, padx=20 if target=="center" else 0, pady=16 if target=="center" else 0)
        if key in tabs:
            b.tabs.select(tabs[key])
            if key == "library":
                b.refresh(True)
            if key == "tree" and hasattr(b, "_tree_visible"):
                b._tree_visible()          # start or stop the sway when the tab is chosen by name
            if key == "studio" and hasattr(b, "refresh_studio"):
                b.refresh_studio()         # the Studio page reads the store and the tool probe, never starts a job
            b.heading.configure(text=self.buttons[key][1] if key in self.buttons else b.heading.cget("text"))
            return b
        learn.note("ui", "open", tool=key)
        if key == "project":
            if not page.winfo_children():
                self.projects(page)
            return
        if key == "settings":
            if not page.winfo_children():
                self.settings(page)
            return
        if key == "fl":
            if self.fl is None or self.fl.poll() is not None:
                self.launch_fl(page)
            return
        app = self.apps.get(key)
        if app is None or (key == "chat" and app._closed) or (key != "chat" and not app.win.winfo_exists()):
            if key == "chat":
                from kaiyou.gui import mount_workspace
                self.ribbon_row = tk.Frame(page, bg=self.colors["PANEL2"], padx=14, pady=5)
                self.ribbon = b._label(self.ribbon_row, "", fg=self.color, bold=True)
                self.ribbon.pack(side="left")
                b._btn(self.ribbon_row, "Project progress", lambda: self.navigate("project")).pack(side="right")
                app = mount_workspace(page, self.svc, self.navigate)
            elif key == "editor":
                from kaiyou.editor import QuickEditor
                app = QuickEditor.mount(page, path)
            elif key == "skins":
                from kaiyou.skinstudio import SkinStudio
                app = SkinStudio.mount(page, path)
                self.remember_panes(app)
            self.apps[key] = app
        elif path:
            (app.load if key == "editor" else app.open_path)(path)
        return app

    def remember_panes(self, app):
        body, left, right = app.side_panes
        store = self.svc.store
        try:
            widths = json.loads(store.kv_get("studio_widths", "[]"))
            if isinstance(widths, list) and len(widths) == 2 and all(type(n) is int for n in widths):
                for pane, width in zip((left, right), widths):
                    body.paneconfigure(pane, width=app.S(max(100, min(width, 800))))
        except ValueError:
            pass

        def save(event):
            scale = app.S(100) / 100
            sizes = [round(pane.winfo_width() / scale) for pane in (left, right)]
            store.kv_set("studio_widths", json.dumps(sizes))
        body.bind("<ButtonRelease-1>", save, add="+")

    def show_jobs(self):
        from kaiyou.job_panel import JobPanel
        panel = getattr(self, "job_panel", None)
        if not panel or not panel.win.winfo_exists():
            self.job_panel = panel = JobPanel(self)
        panel.win.deiconify()
        panel.win.lift()
        return panel

    def projects(self, page):
        header = tk.Frame(page, bg=self.colors["BG"])
        header.pack(fill="x", padx=22, pady=(20,12))
        self.board._label(header, "Project progress", 18, self.colors["TEXT"], True).pack(side="left")
        self.board._btn(header, "Monitor in chat", self.monitor, True).pack(side="right")
        self.board._btn(header, "Generation jobs", self.show_jobs).pack(side="right", padx=8)
        self.project_summary = self.board._label(page, "Checking progress...", 11, self.colors["MUTED"])
        self.project_summary.pack(fill="x", padx=24, pady=(0, 12))
        self.progress = ttk.Progressbar(page, style="Dash.Horizontal.TProgressbar", maximum=100)
        self.progress.pack(fill="x", padx=24, pady=(0, 18))
        card, body = self.board._card(page, "Shared task list")
        card.pack(fill="both", expand=True, padx=22, pady=(0, 20))
        self.project_detail = self.board._label(body, "Select a task for its evidence.", self.font_size, self.ink,
                                                wraplength=620, justify="left")
        self.project_detail.pack(side="bottom", fill="x", pady=12)
        self.tasks = self.board._table(body, [("state","Status",105), ("task","Task",310),
                                              ("owner","Owner",150), ("when","Updated (UTC)",165)])
        self.tasks.tag_configure("running", foreground=self.color)
        self.tasks.tag_configure("blocked", foreground=self.colors["BAD"])
        self.tasks.bind("<<TreeviewSelect>>", self.task_detail)
        self.task_map = {}
        self.sync_project()

    def task_detail(self, event=None):
        selected = self.tasks.selection()
        if selected and selected[0] in self.task_map:
            task = self.task_map[selected[0]]
            self.project_detail.configure(text=task["title"]+"   /   "+task["detail"],
                                          wraplength=max(460,self.tasks.winfo_width()-24))

    def sync_project(self):
        from kaiyou import project
        try:
            stamp = project.BOARD.stat().st_mtime_ns
            if stamp == getattr(self, "_project_stamp", None):
                return
            tasks = project.read_tasks()
            text = project.summary(tasks)
            self.project_summary.configure(text=text)
            if hasattr(self, "ribbon"):
                self.ribbon.configure(text=text)
            self.progress["value"] = 100*sum(t["status"]=="done" for t in tasks)/max(1,len(tasks))
            chosen = self.tasks.selection()
            self.tasks.delete(*self.tasks.get_children())
            self.task_map = {}
            order = {"blocked":0,"running":1,"queued":2,"done":3}
            for item in sorted(tasks,key=lambda t:order[t["status"]]):
                key = "task-" + item["id"]
                self.task_map[key] = item
                self.tasks.insert("", "end", iid=key, tags=(item["status"],),
                                  values=(item["status"], item["title"], item["owner"], item["updated"][:16].replace("T"," ")))
            if self.task_map:
                self.tasks.selection_set(chosen[0] if chosen and chosen[0] in self.task_map else next(iter(self.task_map)))
            self._project_stamp = stamp
        except (OSError, ValueError, AttributeError, TypeError, KeyError, tk.TclError):
            self.project_summary.configure(text="Progress file unavailable. Retrying on refresh.")
        finally:
            self.project_job = self.win.after(4000, self.sync_project)

    def monitor(self):
        if not hasattr(self, "project_summary"):
            self.navigate("project")
        app = self.navigate("chat")
        store = self.svc.store
        cid = int(store.kv_get("monitor_chat", "0"))
        if not store.get_conv(cid):
            cid = store.create_conv("KaiYou project monitor")
            store.add_message(cid, "assistant", "The project counts above update from the shared board. "
                              "Select Project progress for individual tasks and evidence. "
                              "Use /knowledge or /search to check local guides, even with Ollama offline.")
            store.kv_set("monitor_chat", cid)
        self.ribbon.configure(text=self.project_summary.cget("text"))
        self.ribbon_row.pack(fill="x", before=app.root)
        app.refresh_convs()
        app.load_conversation(cid)
        return cid


    def launch_fl(self, page):
        exe = Path(__file__).resolve().parents[2] / "fl-companion" / "companion.pyw"
        if not exe.exists():
            from tkinter import messagebox
            messagebox.showerror("FL Companion", "Keep the fl-companion folder beside kaiyou-app.", parent=self.win)
            return
        for child in page.winfo_children():
            child.destroy()
        self.container = tk.Frame(page, container=True, bg=self.colors["BG"])
        self.container.pack(fill="both", expand=True)
        self.win.update_idletasks()
        runtime = Path(sys.executable)
        if runtime.name.lower() == "pythonw.exe":
            runtime = runtime.with_name("python.exe")
        self.fl = subprocess.Popen([str(runtime), "-B", str(exe)], cwd=exe.parent,
                                   env=dict(os.environ, KAIYOU_HUB_PIPE="1", KAIYOU_EMBED=hex(self.container.winfo_id())),
                                   stdin=subprocess.PIPE, creationflags=0x08000000 if sys.platform=="win32" else 0)

    def close(self):
        if getattr(self, "job_panel", None) and self.job_panel.win.winfo_exists():
            self.job_panel.close()
        if hasattr(self, "desktop"):
            self.desktop.close()
        if hasattr(self, "project_job"):
            self.win.after_cancel(self.project_job)
        if self.fl and self.fl.poll() is None:
            self.fl.stdin.close()
            try:
                self.fl.wait(timeout=5)  # it saves its work first
            except subprocess.TimeoutExpired:
                owned.kill_tree(self.fl)
        for app in self.apps.values():
            if app is not None and getattr(app, "win", app.root).winfo_exists():
                app.close()
