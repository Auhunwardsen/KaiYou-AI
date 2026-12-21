"""
KaiYou Learning Dashboard - a native window (tkinter) that shows what KaiYou is learning, live,
and lets you steer it: focus on a topic for a set time, learn/absorb now, pause, change the bandwidth share.

Open it with /dashboard in chat, the Dashboard icon, or Ctrl/Cmd+D.
Data is read in-process; anything slow runs on a background thread so the window never freezes.
Refreshes every 4 s only while the window is open and not minimized.
"""
import os
import queue
import subprocess
import sys
import threading
import time
import json
import tkinter as tk
from collections import Counter
from tkinter import filedialog, font, ttk

from kaiyou import absorb, polite, skeletons, webmind
from kaiyou import config, center, learn, theme, winplace, winstyle

DURATIONS = [("15 min", 15), ("30 min", 30), ("1 hour", 60), ("2 hours", 120), ("4 hours", 240), ("8 hours", 480)]
REFRESH_MS = 4000


def _read_worker_reports(service):
    jobs = getattr(service, "guide_workers", None)
    sources = {"Worker files": center.reports}
    if jobs is not None:
        sources["Guide workers"] = jobs.reports

    rows, unavailable = [], []
    for source, read in sources.items():
        try:
            rows.extend((f"{source}:{row[0]}", row) for row in read())
        except Exception:
            unavailable.append(source)
    return rows, unavailable


def _ago(ts):
    if not ts:
        return "-"
    d = time.time() - ts
    if d < 60:
        return "just now"
    if d < 3600:
        return f"{d / 60:.0f} min ago"
    if d < 86400:
        return f"{d / 3600:.0f} h ago"
    return time.strftime("%b %d", time.localtime(ts))


def _saved_web_pages(web):
    return [row for row in web.get("recent", [])
            if not (row[1] == "Focus" and (row[2] or "").startswith("search: "))]


def _web_status(web, ready):
    if "error" in web or not web:
        return "Web learning status unavailable. Refresh to try again.", "BAD"
    if problem := web.get("problem"):
        saved = _saved_web_pages(web)
        if saved and "rate limit" in problem.lower():
            return f"Last saved {_ago(saved[0][0])}. {problem}", "MUTED"
        return f"Web learning issue — {problem}", "BAD"
    if web.get("actual_mbps", 0) > 0:
        return "Web learning is receiving data.", "ACCENT"
    if not web["on"]:
        return "Automatic web learning is paused. Use Learn now to run a check.", "MUTED"
    if not ready:
        return "Web learning is waiting for the PC to be free.", "MUTED"
    if recent := _saved_web_pages(web):
        return f"Web learning last saved a page {_ago(recent[0][0])}.", "MUTED"
    return "Web learning is waiting for its first saved page. Use Learn now to check.", "MUTED"


class LearningDashboard:
    _open = None  # one window at a time

    @classmethod
    def show(cls, root, svc):
        if cls._open is not None and cls._open.win.winfo_exists():
            cls._open.win.deiconify()
            cls._open.win.lift()
            cls._open.win.focus_force()
            return cls._open
        cls._open = cls(root, svc)
        return cls._open

    def __init__(self, root, svc):
        self.root, self.svc = root, svc
        self.q = queue.Queue()
        self.busy = False
        self._studio_refreshing = False
        self._closed = False
        w = self.win = tk.Toplevel(root)
        self.colors = theme.active()
        self.font_family = theme.pick_font(font.families(w), theme.UI_FONTS)
        w.title("KaiYou - Learning Dashboard")
        w.configure(bg=self.colors["BG"])
        w.geometry(winplace.format_geometry(self.px(1050), self.px(730)))
        w.minsize(self.px(720), self.px(570))
        self._style()
        self._build()
        w.after(50, self._style_titlebar)
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.close())
        self.refresh(heavy=True)
        self._poll()

    def px(self, value):
        return round(value * winplace.ui_scale(self.win))

    def _style_titlebar(self):
        c = self.colors
        state = self.win.state()
        if winstyle.apply(self.win, c["BG"], c["BORDER"], c["TEXT"], dark=c["MODE"] == "dark"):
            if state in ("iconic", "zoomed", "withdrawn"):
                self.win.state(state)

    # ------------------------------------------------------------ layout
    def _style(self):
        st = ttk.Style(self.win)
        # Only style dashboard widgets. The app and editor share this Tk interpreter.
        for name, source in (("Dash.field", "Treeview.field"), ("Dash.cell", "Treeheading.cell")):
            if name not in st.element_names():
                st.element_create(name, "from", "clam", source)
        st.layout("Dash.Treeview", [("Dash.field", {"sticky": "nswe", "children": [
            ("Treeview.treearea", {"sticky": "nswe"})]})])
        st.layout("Dash.Treeview.Heading", [("Dash.cell", {"sticky": "nswe", "children": [
            ("Treeheading.padding", {"sticky": "nswe", "children": [
            ("Treeheading.text", {"sticky": "nswe"})]})]})])
        c = self.colors
        st.configure("Dash.Treeview", background=c["PANEL"], fieldbackground=c["PANEL"], foreground=c["TEXT"],
                     borderwidth=0, rowheight=self.px(39), bordercolor=c["PANEL"], lightcolor=c["PANEL"], darkcolor=c["PANEL"],
                     font=(self.font_family, 10))
        st.configure("Dash.Treeview.Heading", background=self.colors["ICBG"], foreground=self.colors["MUTED"], relief="flat",
                     borderwidth=0, padding=(self.px(2), self.px(8)), font=(self.font_family, 9, "bold"))
        st.map("Dash.Treeview", background=[("selected", self.colors["ACCENT_BG"])], foreground=[("selected", self.colors["TEXT"])])
        st.layout("Dash.TNotebook", [("Frame.border", {"sticky": "nswe"})])
        st.layout("Dash.TNotebook.Tab", [])
        st.configure("Dash.TNotebook", background=self.colors["BG"], borderwidth=0, tabmargins=0)
        for name in ("Dash.TCombobox", "Dash.TSpinbox"):
            st.configure(name, fieldbackground=c["PANEL2"], background=c["PANEL2"], foreground=c["TEXT"],
                         arrowcolor=c["TEXT"], bordercolor=c["BORDER"], padding=self.px(theme.SPACE["xs"]))
            st.map(name, fieldbackground=[("readonly", c["PANEL2"])], foreground=[("readonly", c["TEXT"])],
                   selectbackground=[("readonly", c["ACCENT_BG"])], selectforeground=[("readonly", c["TEXT"])])
        st.configure("Dash.Horizontal.TProgressbar", background=c["ACCENT"], troughcolor=c["PANEL2"])
        st.configure("Dash.Vertical.TScrollbar", background=c["SCROLL"], troughcolor=c["PANEL2"],
                     arrowcolor=c["TEXT"])

    def _label(self, parent, text, size=10, fg=None, bold=False, **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=fg or self.colors["TEXT"], anchor="w",
                        font=(self.font_family, size, "bold" if bold else "normal"), **kw)

    def _card(self, parent, title):
        f = tk.Frame(parent, bg=self.colors["PANEL"])
        self._label(f, title, 12, self.colors["TEXT"], True).pack(fill="x", padx=16, pady=(12, 8))
        body = tk.Frame(f, bg=self.colors["PANEL"])
        body.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return f, body

    def _btn(self, parent, text, cmd, accent=False):
        c = self.colors
        button = tk.Button(parent, text=text, bg=c["ACCENT"] if accent else c["ICBG"],
                           fg=c["ON_ACCENT"] if accent else c["TEXT"],
                           activebackground=c["ACCENT_HI"] if accent else c["HOVER"],
                           activeforeground=c["ON_ACCENT"] if accent else c["TEXT"], relief="flat", bd=0,
                           font=(self.font_family, 10, "bold"), padx=self.px(13), pady=self.px(6),
                           cursor="hand2", command=cmd, takefocus=True, highlightthickness=1,
                           highlightbackground=parent["bg"], highlightcolor=c["TEXT"])
        button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
        return button

    def _toast(self, text, kind="info"):
        """A short message that removes itself; never raises (a toast must not break a screen)."""
        try:
            self._last_toast = skeletons.Toast(self.win, self.colors, self.font_family, text, kind)
        except Exception:
            self._last_toast = None
        return self._last_toast

    def _table(self, parent, cols, height=4):
        table = ttk.Treeview(parent, style="Dash.Treeview", columns=[c[0] for c in cols],
                             show="headings", height=height, selectmode="browse")
        for key, name, width in cols:
            table.heading(key, text=name, anchor="w")
            table.column(key, width=self.px(width), minwidth=self.px(50), stretch=key in ("task", "what", "p"))
        bar = ttk.Scrollbar(parent, style="Dash.Vertical.TScrollbar", command=table.yview)
        def scroll(lo, hi):
            bar.set(lo, hi)
            if float(lo) <= 0 and float(hi) >= 1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right", fill="y", before=table)
        table.configure(yscrollcommand=scroll)
        table.pack(fill="both", expand=True)
        return table

    def _build(self):
        w = self.win
        self.refresh_ms, self.worker_filter, self.sort_order = REFRESH_MS, "All", "Priority"
        self.accent_widgets = []
        self.hub = None
        outer = self.outer = tk.Frame(w, bg=self.colors["BG"])
        outer.pack(fill="both", expand=True, padx=24, pady=18)
        head = tk.Frame(outer, bg=self.colors["BG"])
        head.pack(fill="x")
        logo = self.logo = tk.Canvas(head, width=self.px(40), height=self.px(40), bg=self.colors["BG"], highlightthickness=0)
        logo.pack(side="left", padx=(0, 12))
        for x, h in enumerate((12, 26, 38, 20, 30, 12)):
            x = self.px(5 + x * 6)
            logo.create_line(x, self.px(20 - h / 2), x, self.px(20 + h / 2), fill=self.colors["ACCENT"],
                             width=self.px(4), capstyle="round")
        self.heading = self._label(head, "Command Center", 19, self.colors["TEXT"], True)
        self.heading.pack(side="left")
        self.summary = self._label(head, "Checking status...", 10, self.colors["MUTED"], True)
        self.summary.pack(side="right")
        # a soft placeholder under the heading while the first data is on its way, so the window never
        # looks empty for the second it takes to read the status
        self.skeleton = None
        try:
            self.skeleton = skeletons.Skeleton(self.center, self.colors,
                                               rows=((0.30, 14), (0.92, 10), (0.78, 10)))
            self.skeleton.frame.pack(fill="x", pady=(0, 12))
        except Exception:
            self.skeleton = None
        nav = self.nav = tk.Frame(outer, bg=self.colors["BG"])
        nav.pack(fill="x", pady=(14, 0))
        self.tabs = ttk.Notebook(outer, style="Dash.TNotebook")
        self.tabs.pack(fill="both", expand=True, pady=(14, 0))
        self.center, library, self.controls, history = [tk.Frame(self.tabs, bg=self.colors["BG"]) for _ in range(4)]
        self.history = history
        self.tree_page = tk.Frame(self.tabs, bg=self.colors["BG"])
        self.studio_page = tk.Frame(self.tabs, bg=self.colors["BG"])
        self._nav = {}
        for page, title in ((self.center, "Overview"), (library, "Knowledge"), (self.controls, "Learning controls"),
                            (history, "Activity"), (self.studio_page, "Studio"), (self.tree_page, "World Tree")):
            self.tabs.add(page)
            block = tk.Frame(nav, bg=self.colors["BG"])
            block.pack(side="left", padx=(0, 20))
            button = self._btn(block, title, lambda p=page: self.tabs.select(p))
            button.configure(bg=self.colors["BG"], padx=4)
            button.pack()
            line = tk.Frame(block, height=3, bg=self.colors["BG"])
            line.pack(fill="x")
            self._nav[str(page)] = (button, line)
        def select(event=None):
            for name, (button, line) in self._nav.items():
                active = name == self.tabs.select()
                button.configure(fg=self.colors["ACCENT"] if active else self.colors["MUTED"])
                line.configure(bg=self.colors["ACCENT"] if active else self.colors["BG"])
            self._tree_visible()
            if str(self.studio_page) == self.tabs.select():
                self.refresh_studio()
        self.tabs.bind("<<NotebookTabChanged>>", select)
        self.tree_view = None
        self._build_tree()
        self._build_studio()
        select()
        stats = self.stats = tk.Frame(self.center, bg=self.colors["BG"])
        stats.pack(fill="x", pady=(0, 14))
        self.metrics = []
        for i, (title, color) in enumerate((("Workers", self.colors["ACCENT"]), ("Knowledge base", self.colors["LINK"]),
                                             ("Local model", self.colors["GOOD"]))):
            stats.columnconfigure(i, weight=1, uniform="metric")
            card = tk.Frame(stats, bg=self.colors["PANEL"])
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 2 else 6))
            tk.Frame(card, bg=color, width=3).pack(side="left", fill="y")
            self._label(card, title, 10, self.colors["MUTED"], True).pack(fill="x", padx=15, pady=(12, 0))
            value = self._label(card, "Loading", 17, self.colors["TEXT"], True)
            value.pack(fill="x", padx=15)
            detail = self._label(card, "", 9, self.colors["MUTED"])
            detail.pack(fill="x", padx=15, pady=(0, 12))
            self.metrics.append((value, detail))
        self.web_overview = self._label(self.center, "Checking web learning status…", justify="left",
                                        wraplength=self.px(530))
        self.web_overview.pack(fill="x", pady=(0, 12))
        block, body = self._card(self.center, "Worker status")
        self.worker_panel = block
        block.pack(fill="both", expand=True)
        self._worker_message = "Checking worker reports..."
        self.worker_detail = self._label(body, self._worker_message, 10, self.colors["MUTED"])
        self.worker_detail.pack(side="bottom", fill="x", pady=(10, 0))
        self.workers = self._table(body, [("source", "Worker", 120), ("state", "Status", 100),
                                          ("task", "Latest update", 290), ("age", "Updated", 100)])
        for state, color in (("running", self.colors["ACCENT"]), ("busy", self.colors["ACCENT"]), ("stale", self.colors["BAD"]), ("blocked", self.colors["BAD"]),
                             ("invalid", self.colors["BAD"]), ("queued", self.colors["MUTED"])):
            self.workers.tag_configure(state, foreground=color)
        self.workers.bind("<<TreeviewSelect>>", self._detail)
        foot = tk.Frame(self.center, bg=self.colors["BG"])
        foot.pack(fill="x", pady=(12, 0))
        self.pill_state = self._label(foot, "", 10, self.colors["MUTED"])
        self.pill_state.pack(side="left", fill="x", expand=True)
        self._btn(foot, "Refresh", lambda: self.refresh(True)).pack(side="right")
        search_button = self._btn(foot, "Search knowledge", lambda: self.hub.navigate("library") if self.hub else self.tabs.select(library), True)
        self.accent_widgets.append(search_button)
        search_button.pack(side="right", padx=10)

        search = tk.Frame(library, bg=self.colors["PANEL"], padx=14, pady=12)
        search.pack(fill="x")
        self.query = tk.Entry(search, bg=self.colors["BG"], fg=self.colors["TEXT"], insertbackground=self.colors["ACCENT"], relief="flat", font=(self.font_family, 11))
        self.query.pack(side="left", fill="x", expand=True, ipady=7)
        self.query.bind("<Return>", self._search)
        self._btn(search, "Search local files", self._search, True).pack(side="left", padx=(10, 0))
        self._btn(search, "Clear", self._clear_search).pack(side="left", padx=(8, 0))
        imports = tk.Frame(library, bg=self.colors["PANEL"], padx=14, pady=8)
        imports.pack(fill="x", pady=(0, 12))
        self.import_buttons = (
            self._btn(imports, "Import note files…", self._choose_markdown),
            self._btn(imports, "Import note folder…", lambda: self._choose_markdown(folder=True)),
        )
        for button in self.import_buttons:
            button.configure(takefocus=True, highlightthickness=1, highlightbackground=self.colors["PANEL"], highlightcolor=self.colors["TEXT"])
            button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
            button.pack(side="left", padx=(0, 8))
        self.result = tk.Text(library, bg=self.colors["PANEL"], fg=self.colors["TEXT"], padx=16, pady=12, relief="flat", height=5,
                              font=(self.font_family, 10), wrap="word", state="disabled", spacing3=5)
        self.result.pack(fill="both", expand=True)
        self.result.tag_configure("title", foreground=self.colors["ACCENT"], font=(self.font_family, 11, "bold"))
        self._search_id = 0
        self._searching = False
        self._knowledge_body = ""
        self._markdown_importing = False
        self._markdown_status = ""
        # Keep the original text-widget API for integrations.
        self.learned = self.result
        self._library = library
        lower = tk.Frame(library, bg=self.colors["BG"])
        lower.pack(fill="both", expand=True, pady=(12, 0))
        sc, sb = self._card(lower, "Web topics")
        sc.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.subs = self._table(sb, [("p", "Topic", 105), ("pages", "Pages", 68), ("last", "Last read", 89)], 2)
        rc, rb = self._card(lower, "Recently learned")
        rc.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.recent = self._table(rb, [("what", "Source", 195), ("when", "Updated", 98)], 2)
        focus, fb = self._card(self.controls, "Focus on a topic")
        focus.pack(fill="x")
        row = tk.Frame(fb, bg=self.colors["PANEL"])
        row.pack(fill="x")
        self.topic = tk.Entry(row, bg=self.colors["BG"], fg=self.colors["TEXT"], insertbackground=self.colors["ACCENT"], relief="flat", font=(self.font_family, 11))
        self.topic.pack(side="left", fill="x", expand=True, ipady=7)
        self.topic.insert(0, "e.g. vocal mixing")
        self.topic.bind("<FocusIn>", lambda e: self.topic.get().startswith("e.g.") and self.topic.delete(0, "end"))
        self.topic.bind("<Return>", lambda e: self.start_focus())
        self.dur = ttk.Combobox(row, style="Dash.TCombobox", values=[d[0] for d in DURATIONS], width=10, state="readonly")
        self.dur.set("2 hours")
        self.dur.pack(side="left", padx=10)
        self._btn(row, "Start", self.start_focus, True).pack(side="left")
        self._btn(row, "Stop", self.stop_focus).pack(side="left", padx=(6, 0))
        self.focus_lbl = self._label(fb, "", fg=self.colors["MUTED"])
        self.focus_lbl.pack(fill="x", pady=8)
        self.focus_bar = ttk.Progressbar(fb, style="Dash.Horizontal.TProgressbar", maximum=100)
        self.focus_bar.pack(fill="x")
        controls, cb = self._card(self.controls, "Web learning")
        controls.pack(fill="x", pady=12)
        self.web_control_status = self._label(cb, "Checking web learning status…", justify="left",
                                              wraplength=self.px(530))
        self.web_control_status.pack(fill="x", pady=(0, 8))
        self.pill_budget = self._label(cb, "", fg=self.colors["MUTED"])
        self.pill_budget.pack(fill="x", pady=(0, 8))
        row = tk.Frame(cb, bg=self.colors["PANEL"])
        row.pack(fill="x")
        self.pause_btn = self._btn(row, "Pause web learning", self.toggle_web)
        self.pause_btn.pack(side="left")
        self._btn(row, "Learn now", lambda: self._job("Learning", self._learn_now)).pack(side="left", padx=8)
        self._label(row, "Bandwidth %", fg=self.colors["MUTED"]).pack(side="left", padx=6)
        self.share = ttk.Spinbox(row, style="Dash.TSpinbox", from_=0.1, to=10, increment=0.1, width=5, command=self.set_share)
        self.share.pack(side="left")
        self._label(row, "Link Mbps", fg=self.colors["MUTED"]).pack(side="left", padx=5)
        self.link = ttk.Spinbox(row, style="Dash.TSpinbox", from_=1, to=100000, width=7, command=self.set_share)
        self.link.pack(side="left")
        for field in (self.link, self.share):
            field.bind("<Return>", lambda e: self.set_share())
            field.bind("<FocusOut>", lambda e: self.set_share())
        self.rate_label = self._label(cb, "", fg=self.colors["MUTED"])
        self.rate_label.pack(anchor="w", pady=4)
        local, row = self._card(self.controls, "Local inbox")
        local.pack(fill="x")
        self._btn(row, "Open folder", self.open_inbox).pack(side="left", padx=(0, 8))
        self._btn(row, "Absorb files", lambda: self._job("Absorbing", lambda: absorb.cycle(force=True)), True).pack(side="left")
        study_button = self._btn(row, "Study notes…", self._open_study)
        study_button.configure(takefocus=True, highlightthickness=1, highlightbackground=self.colors["PANEL"], highlightcolor=self.colors["TEXT"])
        study_button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
        study_button.pack(side="left", padx=(8, 0))
        self.ctrl_lbl = self._label(self.controls, "", fg=self.colors["MUTED"], wraplength=620, justify="left")
        self.ctrl_lbl.pack(fill="x", pady=10)
        self.act = tk.Text(history, bg=self.colors["PANEL"], fg=self.colors["TEXT"], relief="flat", font=(self.font_family, 10), height=6,
                           wrap="word", padx=16, pady=14, state="disabled", spacing3=8)
        self.act.tag_configure("src", foreground=self.colors["ACCENT"])
        self.act.tag_configure("muted", foreground=self.colors["MUTED"])
        self.act.pack(fill="both", expand=True)
        self._refreshing = False
        self._pending = False
        self._sources = None

    def _detail(self, event=None):
        selected = self.workers.selection()
        message = self._worker_message
        if selected:
            row = self.workers.item(selected[0], "values")
            message = row[0] + "  /  " + row[2]
        self.worker_detail.configure(text=message, wraplength=max(300, self.workers.winfo_width()))

    def _show_text(self, body):
        self._knowledge_body = body
        self.result.configure(state="normal")
        self.result.delete("1.0", "end")
        if self._markdown_status:
            self.result.insert("end", "Note import\n", "title")
            self.result.insert("end", self._markdown_status + "\n\n")
        for line in body.splitlines():
            self.result.insert("end", line + "\n", "title" if line.startswith(("What KaiYou", "Local results", "Indexed documents")) else ())
        self.result.configure(state="disabled")

    def _clear_search(self):
        self.query.delete(0, "end")
        self._search_id += 1
        self._searching = False
        self._show_text(getattr(self, "_insights", "Loading knowledge..."))

    def _search(self, event=None):
        term = self.query.get().strip()
        if not term:
            return self._clear_search()
        self._search_id += 1
        token = self._search_id
        self._searching = True
        self._show_text("Searching local documents...")
        def work():
            try:
                hits = self.svc.store.keyword_search_chunks(term[:160], k=15)
                lines = ["Local results  /  " + str(len(hits)) + " passages"]
                for hit in hits:
                    lines.extend([os.path.basename(hit["path"]), " ".join(hit["text"].split())[:350], ""])
                if not hits:
                    lines.append("No indexed documents matched. Try a different term.")
            except Exception as exc:
                lines = ["Search unavailable: " + type(exc).__name__]
            self.q.put(("search", token, "\n".join(lines)))
        threading.Thread(target=work, daemon=True).start()

    def _open_study(self):
        if not hasattr(self, "study_panel"):
            self.study_panel = MarkdownStudyPanel(self)
        self.study_panel.win.deiconify()
        self.study_panel.win.lift()
        self.study_panel.books.focus_set()

    def _choose_markdown(self, folder=False, parent=None):
        if self._markdown_importing:
            return
        parent = parent or self.win
        if folder:
            path = filedialog.askdirectory(parent=parent, title="Import Markdown and text folder", mustexist=True)
            paths = [path] if path else []
        else:
            paths = list(filedialog.askopenfilenames(parent=parent, title="Import learning notes",
                                                    filetypes=[("Markdown and text files", ("*.md", "*.markdown", "*.txt"))]))
        if not paths:
            return
        self._markdown_importing = True
        self._markdown_status = "Importing notes into local knowledge…"
        self._update_import_controls()

        def work():
            try:
                from kaiyou.markdown_import import import_notes
                report = import_notes(self.svc, paths)
            except Exception as exc:
                report = f"Import failed: {exc}"
            self.q.put(("markdown", report))

        threading.Thread(target=work, daemon=True).start()

    def _update_import_controls(self):
        state = "disabled" if self._markdown_importing else "normal"
        for button in self.import_buttons:
            button.configure(state=state)
        if hasattr(self, "study_panel"):
            self.study_panel.show_import_status()
        self._show_text(self._knowledge_body)

    # ------------------------------------------------------------ actions
    def _job(self, label, fn):
        if self.busy:
            return
        self.busy = True
        self.ctrl_lbl.configure(text=f"{label}...", fg=self.colors["ACCENT"])

        def work():
            try:
                res = fn()
            except Exception as e:
                res = f"{type(e).__name__}: {e}"
            self.q.put(("job", label, res))
        threading.Thread(target=work, daemon=True).start()

    def _learn_now(self):
        from kaiyou import web_index
        results = webmind.learn_cycle(force=True)
        if any(msg.startswith("found ") for _, msg in results):
            results = webmind.learn_cycle(force=True) + results
        web_index.refresh(self.svc)
        return results

    def start_focus(self):
        topic = self.topic.get().strip()
        if not topic or topic.startswith("e.g."):
            self.topic.focus_set()
            return
        minutes = dict(DURATIONS).get(self.dur.get(), 120)
        webmind.set_focus(topic, minutes)
        self._job("Starting focus", self._learn_now)

    def stop_focus(self):
        webmind.stop_focus()
        self.refresh(heavy=True)

    def toggle_web(self):
        cfg = getattr(self.svc, "cfg", None) or config.Config()
        cfg.set("web_learning", not cfg.get("web_learning"))
        self.refresh(heavy=True)

    def set_share(self):
        try:
            v = max(.1, min(10., float(self.share.get())))
            link = max(1., min(100000., float(self.link.get())))
        except ValueError:
            return
        cfg = getattr(self.svc, "cfg", None) or config.Config()
        if cfg.get("web_share_percent") == v and cfg.get("link_mbps") == link:
            return
        cfg.update({"web_share_percent": v, "link_mbps": link})
        self.refresh(heavy=True)

    def open_inbox(self):
        path = absorb.inbox()
        os.makedirs(path, exist_ok=True)
        try:
            if sys.platform == "win32":
                os.startfile(path)  # noqa
            else:
                subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass

    # ------------------------------------------------------------ data
    def refresh(self, heavy=False):
        if self._refreshing:
            self._pending |= heavy
            return
        self._refreshing = True
        def work():
            data = {}
            try:
                data["status"] = self.svc.status()
            except Exception:
                data["status"] = {}
            try:
                data["activity"] = self.svc.activity(60) if hasattr(self.svc, "activity") else []
            except Exception:
                data["activity"] = []
            try:
                data["web"] = webmind.snapshot()
            except Exception as e:
                data["web"] = {"error": str(e)}
            try:
                data["polite"] = polite.ok_to_work()
            except Exception:
                data["polite"] = (False, "Status unavailable")
            data["worker_reports"], data["worker_errors"] = _read_worker_reports(self.svc)
            if heavy:
                try:
                    data["learned"] = learn.run("learned")["text"]
                except Exception:
                    data["learned"] = "Learning history unavailable."
            if heavy:
                try:
                    data["memories"] = self.svc.items("memory")[:8]
                except Exception:
                    data["memories"] = []
                data["absorb"] = dict(absorb._state)
                try:
                    data["sources"] = self.svc.store.knowledge_sources()
                except Exception:
                    data["sources"] = None
            self.q.put(("data", heavy, data))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        if not self.win.winfo_exists():
            return
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "search":
                    if msg[1] == self._search_id:
                        self._show_text(msg[2])
                elif msg[0] == "data":
                    self._refreshing = False
                    if self._pending:
                        self._pending = False
                        self.refresh(True)
                    try:
                        self._render(msg[2], msg[1])
                        self.last_render = time.time()
                    except Exception as exc:
                        self.summary.configure(text=f"Refresh failed ({type(exc).__name__}). Retrying...", fg=self.colors["BAD"])
                        self._toast(f"Refresh failed ({type(exc).__name__}). Retrying...", "bad")
                        import logging
                        logging.getLogger("kaiyou").exception("Dashboard refresh failed")
                elif msg[0] == "studio":
                    self._studio_refreshing = False
                    try:
                        if msg[2] is not None:
                            raise msg[2]
                        self._fill_studio(*msg[1])
                    except Exception as exc:
                        self.studio_tools_message.configure(
                            text=f"Studio could not be read ({type(exc).__name__})."
                        )
                elif msg[0] == "markdown":
                    self._markdown_importing = False
                    self._markdown_status = msg[1]
                    self._update_import_controls()
                    self.refresh(heavy=True)
                    if self.query.get().strip():
                        self._search()
                elif msg[0] == "study":
                    msg[1].finish(msg[2])
                elif msg[0] == "job":
                    self.busy = False
                    res = msg[2]
                    if isinstance(res, list):
                        txt = "; ".join(m for _, m in res)[:200]
                    elif isinstance(res, dict):
                        txt = absorb._summarize(res).replace("\n", "  ")[:220]
                    else:
                        txt = str(res)[:200]
                    label = msg[1]
                    if isinstance(res, str):
                        result, color = f"{label} failed — {txt}", "BAD"
                    elif isinstance(res, list):
                        result, color = txt or "No web pages were processed.", "MUTED"
                    else:
                        result, color = f"{label} done: {txt}", "MUTED"
                    self.ctrl_lbl.configure(text=result, fg=self.colors[color])
                    self.refresh(heavy=True)
        except queue.Empty:
            pass
        self._tick = getattr(self, "_tick", 0) + 1
        if self.refresh_ms and self.win.state() != "iconic" and self._tick % max(1, self.refresh_ms // 250) == 0:
            self.refresh(heavy=self._tick % (max(10000, self.refresh_ms * 2) // 250) == 0)
        self.win.after(250, self._poll)

    # ------------------------------------------------------------ World Tree tab
    def _build_tree(self):
        """One canvas that grows with what KaiYou learned and changed; animated only while its tab is shown."""
        from kaiyou import worldtree
        page = self.tree_page
        head = tk.Frame(page, bg=self.colors["BG"])
        head.pack(fill="x", pady=(0, 10))
        self._label(head, "World Tree", 13, self.colors["TEXT"], True).pack(side="left")
        self.tree_caption = self._label(
            head, "Every leaf is something KaiYou learned, built, fixed or reverted. The tree grows as it works.",
            10, self.colors["MUTED"])
        self.tree_caption.pack(side="left", padx=(12, 0))
        self.tree_legend = self._label(head, "", 10, self.colors["MUTED"])
        self.tree_legend.pack(side="right")
        try:
            self.tree_view = worldtree.WorldTreeView(page, self.colors, self.font_family,
                                                     width=self.px(900), height=self.px(520))
        except Exception as exc:      # a canvas problem must never break the dashboard
            self.tree_view = None
            self._label(page, f"The World Tree could not be drawn here ({type(exc).__name__}).", 10,
                        self.colors["BAD"]).pack(anchor="w")
            return
        self.tree_view.canvas.configure(bg=self.colors["PANEL"])
        self.tree_legend.configure(text="Green: grew itself  ·  Blue: learned  ·  Accent: built  ·  Red: reverted")
        self.tree_view.start()

    # ------------------------------------------------------------ Studio tab
    def _build_studio(self):
        """One page for the whole job stack: the tools that are here, the slices leased, the plans and recipes.

        Everything on this page is a *reading* of the shared store and the tool probe: it never starts a job, and a
        missing piece shows an empty state instead of an error.
        """
        page = self.studio_page
        head = tk.Frame(page, bg=self.colors["BG"])
        head.pack(fill="x", pady=(0, 10))
        self._label(head, "Studio", 13, self.colors["TEXT"], True).pack(side="left")
        self.studio_caption = self._label(
            head, "Other software KaiYou can drive, the slices it has leased, the plans it is running, and what "
                  "it has learned to do again.", 10, self.colors["MUTED"])
        self.studio_caption.pack(side="left", padx=(12, 0))
        self._btn(head, "Refresh", self.refresh_studio, True).pack(side="right")

        row = tk.Frame(page, bg=self.colors["BG"])
        row.pack(fill="both", expand=True)

        tools_card, tools_body = self._card(row, "Tools (headless)")
        tools_card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        self.studio_tools = self._table(tools_body, [("tool", "Tool", 110), ("state", "Found", 60),
                                                     ("where", "Where", 230)], 6)
        self.studio_tools.tag_configure("found", foreground=self.colors["GOOD"])
        self.studio_tools.tag_configure("missing", foreground=self.colors["MUTED"])
        self.studio_tools_message = self._label(tools_body, "Checking tools...", 10, self.colors["MUTED"])
        self.studio_tools_message.pack(fill="x", pady=(8, 0))

        right = tk.Frame(row, bg=self.colors["BG"])
        right.pack(side="left", fill="both", expand=True)

        leases_card, leases_body = self._card(right, "Slices and plans")
        leases_card.pack(fill="both", expand=True, pady=(0, 10))
        self.studio_leases = self._table(leases_body, [("state", "State", 90), ("what", "What", 210),
                                                       ("when", "When", 90)], 5)
        for state, colour in (("held", self.colors["ACCENT"]), ("released", self.colors["MUTED"]),
                              ("refused", self.colors["BAD"]), ("deferred", self.colors["MUTED"]),
                              ("running", self.colors["ACCENT"]), ("done", self.colors["GOOD"]),
                              ("failed", self.colors["BAD"]), ("queued", self.colors["MUTED"])):
            self.studio_leases.tag_configure(state, foreground=colour)
        self.studio_leases_message = self._label(leases_body, "Nothing leased or planned yet.", 10,
                                                 self.colors["MUTED"])
        self.studio_leases_message.pack(fill="x", pady=(8, 0))

        recipes_card, recipes_body = self._card(right, "Recipes and remembered answers")
        recipes_card.pack(fill="both", expand=True)
        self.studio_recipes = self._table(recipes_body, [("what", "Recipe or answer", 220), ("uses", "Used", 70),
                                                         ("when", "Steps", 70)], 4)
        self.studio_recipes_message = self._label(recipes_body, "No recipes yet.", 10, self.colors["MUTED"])
        self.studio_recipes_message.pack(fill="x", pady=(8, 0))

    def refresh_studio(self):
        """Start one Studio refresh and return immediately to Tk."""
        if self._closed or self._studio_refreshing:
            return
        self._studio_refreshing = True
        self.studio_tools_message.configure(text="Checking tools...")

        def work():
            try:
                result = ("studio", self._read_studio(), None)
            except Exception as exc:
                result = ("studio", None, exc)
            if not self._closed:
                self.q.put(result)

        try:
            threading.Thread(target=work, daemon=True).start()
        except RuntimeError as exc:
            self._studio_refreshing = False
            self.studio_tools_message.configure(
                text=f"Studio could not be read ({type(exc).__name__})."
            )

    @staticmethod
    def _read_studio():
        from kaiyou import hardware_layer, hexstore, recipes, studio_bridge

        store = hexstore.shared_store()
        infos = studio_bridge.detect_all(probe=False)
        routes = hardware_layer.recent_routes(store=store, limit=8)
        plan_rows, memo = [], 0
        try:
            records = store.records_with_meta()
        except Exception:
            records = []
        for key, value, info in records:
            if key.startswith("vc:"):
                memo += 1
            elif key.startswith("plan:"):
                try:
                    data = json.loads(value)
                except (ValueError, TypeError):
                    continue
                if isinstance(data, dict):
                    plan_rows.append((data, info))
        plan_rows.sort(key=lambda pair: (pair[1] or {}).get("at") or 0, reverse=True)
        try:
            rows = recipes.all_recipes(store)
        except Exception:
            rows = []
        return infos, routes, plan_rows, rows, memo

    def _fill_studio(self, infos, routes, plan_rows, rows, memo):
        table = self.studio_tools
        table.delete(*table.get_children())
        found = 0
        for info in infos:
            found += 1 if info.found else 0
            table.insert("", "end", values=(info.title, "yes" if info.found else "no",
                                            info.path or f"{len(info.looked_in)} place(s) looked in"),
                         tags=("found" if info.found else "missing",))
        self.studio_tools_message.configure(
            text=f"{found} of {len(infos)} tools found. A missing tool is reported with where it was looked for.")

        # --- leases and plans
        leases = self.studio_leases
        leases.delete(*leases.get_children())
        for route in routes:
            state = str(route.get("status") or route.get("state") or "?")
            device = route.get("device") or {}
            what = route.get("what") or route.get("label") or route.get("tool") or "-"
            if isinstance(device, dict):
                what = f"{what} · {device.get('cores', '?')}c/{device.get('ram_mb', '?')}MB"
            leases.insert("", "end", values=(state, what, _ago(route.get("at") or 0)), tags=(state,))
        for data, info in plan_rows[:6]:
            steps = data.get("steps") or []
            leases.insert("", "end", values=(data.get("status") or "?",
                                             data.get("title") or "plan",
                                             f"{sum(1 for s in steps if s.get('status') == 'done')}/{len(steps)}"),
                         tags=(data.get("status") or "",))
        held = sum(1 for r in routes if str(r.get("state") or r.get("status")) == "held")
        self.studio_leases_message.configure(
            text="Nothing leased or planned yet." if not routes and not plan_rows else
                 f"{held} slice(s) held now · {len(plan_rows)} plan(s) remembered.")

        # --- recipes and remembered answers
        rec_table = self.studio_recipes
        rec_table.delete(*rec_table.get_children())
        for recipe in rows[:8]:
            rec_table.insert("", "end", values=(recipe.name, f"{recipe.uses}x", f"{len(recipe.steps)} step(s)"))
        self.studio_recipes_message.configure(
            text=("No recipes yet: finish a plan and KaiYou saves the sequence that worked." if not rows
                  else f"{len(rows)} recipe(s) · {memo} remembered answer(s)."))

    def _tree_visible(self):
        view = getattr(self, "tree_view", None)
        if view is None:
            return
        try:
            shown = self.tabs.select() == str(self.tree_page)
        except Exception:
            shown = False
        if shown:
            view.start()
        else:
            view.stop()

    def _render(self, d, heavy):
        if getattr(self, "skeleton", None) is not None:
            self.skeleton.stop()
            self.skeleton = None
        st, web, (ok, why) = d.get("status", {}), d.get("web", {}), d.get("polite", (True, ""))
        working = st.get("working_on")
        if working:
            self.pill_state.configure(text=working, fg=self.colors["ACCENT"])
        elif st and ok:
            self.pill_state.configure(text="Ready to learn (PC is free)", fg=self.colors["GOOD"])
        else:
            self.pill_state.configure(text=why if st else "KaiYou status unavailable", fg=self.colors["MUTED"])
        if "sources" in d:
            sources = d["sources"]
            self._sources = None if sources is None else sorted(sources, key=lambda row: -row[2])
        reports = d.get("worker_reports")
        if reports is None:
            reports = [(f"Worker files:{row[0]}", row) for row in d.get("reports", [])]
        worker_errors = d.get("worker_errors", [])
        counts = Counter(row[1] for _, row in reports)
        issues = sum(counts[state] for state in ("blocked", "invalid", "stale"))
        worker_status = f"{counts['running']} active"
        worker_detail = f"{counts['queued']} queued / {counts['done']} done / {issues} need attention"
        if worker_errors:
            worker_status = "Partial status" if reports else "Unavailable"
            worker_detail = f"{counts['running']} active reported" if reports else "Check worker reports"
        chunks = st.get("counts", {}).get("chunks")
        files = "Unavailable" if self._sources is None else f"{len(self._sources)} files"
        passages = "Index count unavailable" if chunks is None else f"{chunks:,} indexed passages"
        model_status = {True: "Online", False: "Offline"}.get(st.get("ollama"), "Unavailable")
        metrics = [(worker_status, worker_detail), (files, passages), (model_status, st.get("model") or "Ollama")]
        for (value, detail), (title, subtitle) in zip(self.metrics, metrics):
            value.configure(text=title)
            detail.configure(text=subtitle)
        web_text, web_color = _web_status(web, ok)
        for label in (self.web_overview, self.web_control_status):
            label.configure(text=web_text, fg=self.colors[web_color])
        if web and "error" not in web:
            self.pill_budget.configure(text=f"Web budget {web['today_mb']:.0f}/{web['cap_mb']} MB reserved today · {web['mbps']:.2f} Mbps")
            self.pause_btn.configure(text="Pause web learning" if web["on"] else "Resume web learning")
            # Tk's native combobox popup has no matching Python widget.
            if str(self.win.tk.call("focus", "-displayof", self.win)) != str(self.share):
                self.share.set(f"{web['share']:g}")
            if str(self.win.tk.call("focus", "-displayof", self.win)) != str(self.link):
                self.link.set(f"{web['link']:g}")
            self.rate_label.configure(text=f"{'Gaming' if web['gaming'] else 'Normal'}   ·   {web['effective']:g}% cap ({web['mbps']:.2f} Mbps)   ·   {web['actual_mbps']:.2f} Mbps received (4s average)")
            f = web.get("focus")
            subs = web.get("subyous", {})
            if f:
                left = max(0, f["until"] - time.time())
                fs = subs.get("Focus", {"learned": 0, "total": 1})
                pct = 100 * (1 - left / max(1, f["minutes"] * 60))
                self.focus_lbl.configure(text=f"Focused on {f['topic']}: {left / 60:.0f} min left · "
                                              f"{fs['learned']}/{max(1, fs['total'])} pages learned", fg=self.colors["ACCENT"])
                self.focus_bar["value"] = pct
            else:
                self.focus_lbl.configure(text="No active focus. Start a topic to request a web learning session.", fg=self.colors["MUTED"])
                self.focus_bar["value"] = 0
            self.subs.delete(*self.subs.get_children())
            for name in ["Focus", "Music", "PC", "You", "Sources"]:
                if name in subs:
                    s = subs[name]
                    self.subs.insert("", "end", values=(name, f"{s['learned']}/{s['total']}", _ago(s["last"])))
            self.recent.delete(*self.recent.get_children())
            rows = [(t, f"Web - {sub}: {label} ({b / 1000:.1f} KB)") for t, sub, label, b in _saved_web_pages(web)]
            if heavy:
                rows += [(stamp, os.path.basename(path)) for path, _, stamp in (self._sources or [])[:12]]
                rows += [(m.get("created", 0), f"Memory: {m.get('text', '')[:80]}") for m in d.get("memories", [])]
                a = d.get("absorb") or {}
                if a.get("last"):
                    rows.append((a["last"], "Absorbed inbox: " + absorb._summarize(a.get("last_result")).split("\n")[0][2:]))
                self._rows_cache = rows
            else:
                rows += [r for r in getattr(self, "_rows_cache", []) if not r[1].startswith("Web - ")]
            for t, what in sorted(rows, key=lambda r: -(r[0] or 0))[:30]:
                self.recent.insert("", "end", values=(what.replace("**", "").replace("`", ""), _ago(t)))
        acts = d.get("activity", [])
        log = [(e.get("t"), e.get("sub"), e.get("msg")) for e in web.get("log", [])] if "error" not in web else []
        view = getattr(self, "tree_view", None)
        if view is not None:
            try:
                view.set_activity(acts)
            except Exception:
                pass
        merged = [(a.get("time"), a.get("source"), a.get("text")) for a in acts] + log
        merged = sorted((m for m in merged if m[0]), key=lambda m: -m[0])[:80]
        checked = time.strftime("%H:%M:%S")
        mode = "Manual" if not self.refresh_ms else "Live"
        if worker_errors or not st:
            mode = "Partial status" if st or reports else "Status unavailable"
        self.summary.configure(fg=self.colors["GOOD"] if st and not worker_errors else self.colors["BAD"], text=f"{mode} / {checked}")
        self._worker_message = (
            "Could not read " + ", ".join(worker_errors).lower() + "." if worker_errors else
            "Select a worker for its latest update." if reports else "No worker updates reported."
        )
        service_state = "busy" if working else "ready" if st else "unknown"
        entries = [("service", ("KaiYou", service_state, self.pill_state.cget("text"), "now" if st else "-"))]
        priority = {"blocked": 0, "invalid": 0, "stale": 1, "running": 2, "queued": 3, "done": 4}
        filters = {"In progress": {"running", "queued"}, "Needs attention": {"stale", "blocked", "invalid"}, "Completed": {"done"}}
        if self.worker_filter in filters:
            reports = [(key, row) for key, row in reports if row[1] in filters[self.worker_filter]]
        order = {"Priority": lambda row: priority.get(row[1], 5), "Name": lambda row: row[0].lower(),
                 "Most recent": lambda row: row[3] if row[3] is not None else float("inf")}
        sort_key = order[self.sort_order]
        for key, (name, state, task, age) in sorted(reports, key=lambda report: sort_key(report[1])):
            elapsed = "-" if age is None else f"{age}s ago" if age < 60 else f"{age//60}m ago" if age < 3600 else f"{age//3600}h ago"
            entries.append((key, (name, state, task, elapsed)))
        existing = set(self.workers.get_children())
        for i, (key, row) in enumerate(entries):
            if " · " in row[0]:
                domain, guide = row[0].split(" · ", 1)
                row = (domain, row[1], guide.replace("_", " ").title() + "  /  " + row[2], row[3])
            if key in existing:
                existing.remove(key)
                if self.workers.item(key, "values") != row:
                    self.workers.item(key, values=row, tags=(row[1],))
                if self.workers.index(key) != i:
                    self.workers.move(key, "", i)
            else:
                self.workers.insert("", i, iid=key, values=row, tags=(row[1],))
        if existing:
            self.workers.delete(*existing)
        self._detail()
        body = d.get("learned", getattr(self, "_insights", "")).replace("**", "").replace(chr(96), "").replace("## ", "")
        if getattr(self, "_insights", None) != body:
            self._insights = body
            if not self._searching:
                self._show_text(body)
        if merged == getattr(self, "_last_activity", None):
            return
        self._last_activity = merged
        self.act.configure(state="normal")
        self.act.delete("1.0", "end")
        for t, src, text in merged:
            self.act.insert("end", time.strftime("%H:%M:%S ", time.localtime(t)), "muted")
            self.act.insert("end", f"{src:<10} ", "src")
            self.act.insert("end", f"{str(text).replace('**', '').replace('`', '')}\n")
        if not merged:
            self.act.insert("end", "No activity yet. Open Learning controls and select Learn now to check web sources.", "muted")
        self.act.configure(state="disabled")

    def close(self):
        self._closed = True
        view = getattr(self, "tree_view", None)
        if view is not None:
            try:
                view.stop()
            except Exception:
                pass
        for name in ("skeleton", "_last_toast"):
            piece = getattr(self, name, None)
            if piece is not None:
                try:
                    piece.stop() if hasattr(piece, "stop") else piece.dismiss()
                except Exception:
                    pass
        LearningDashboard._open = None
        self.win.destroy()


class MarkdownStudyPanel:
    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.colors = dashboard.colors
        self.busy = False
        self.actions = []
        self.win = tk.Toplevel(dashboard.win, bg=self.colors["BG"])
        self.win.title("Study notes")
        self.win.geometry(winplace.format_geometry(dashboard.px(680), dashboard.px(480)))
        self.win.minsize(dashboard.px(555), dashboard.px(375))
        self.win.protocol("WM_DELETE_WINDOW", self.win.withdraw)
        self.win.bind("<Escape>", lambda event: (self.win.withdraw(), "break")[1])

        imports = tk.Frame(self.win, bg=self.colors["BG"])
        imports.pack(fill="x", padx=14, pady=(12, 0))
        self.import_buttons = tuple(
            self.button(imports, label, lambda f=folder: dashboard._choose_markdown(folder=f, parent=self.win))
            for label, folder in (("Import files…", False), ("Import folder…", True))
        )
        self.actions.append(self.button(imports, "Run team", lambda: self.submit("team")))
        self.actions.append(self.button(imports, "Shared notes", lambda: self.submit("shared")))
        self.import_status = dashboard._label(self.win, "", fg=self.colors["MUTED"], justify="left", wraplength=510)
        self.show_import_status()

        browser = tk.Frame(self.win, bg=self.colors["BG"])
        browser.pack(fill="x", padx=14, pady=(8, 0))
        self.books = self.button(browser, "Books", lambda: self.submit_page("books"))
        self.actions.append(self.books)
        self.actions.append(self.button(browser, "Topics", lambda: self.submit_page("topics")))
        dashboard._label(browser, "Number").pack(side="left", padx=(4, 4))
        self.number = self.entry(browser, width=5)
        self.number.pack(side="left", padx=(0, 8), ipady=3)
        self.actions.append(self.button(browser, "Open book", lambda: self.submit_number("book")))
        self.actions.append(self.button(browser, "Study topic", lambda: self.submit_number("topic")))

        review = tk.Frame(self.win, bg=self.colors["BG"])
        review.pack(fill="x", padx=14, pady=(6, 8))
        self.actions.append(self.button(review, "Review", lambda: self.submit_page("review")))
        for label, command in (("Check", "check"), ("Watch edits", "watch"), ("Stop watching", "unwatch")):
            self.actions.append(self.button(review, label, lambda arg=command: self.submit(arg)))
        dashboard._label(review, "List page").pack(side="left", padx=(4, 4))
        self.page = self.entry(review, width=4)
        self.page.pack(side="left", ipady=3)

        answer = tk.Frame(self.win, bg=self.colors["BG"])
        answer.pack(fill="x", side="bottom", padx=14, pady=(8, 12))
        dashboard._label(answer, "Your answer").pack(side="left", padx=(0, 8))
        self.answer = self.entry(answer)
        self.answer.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.answer.bind("<Return>", lambda event: (self.submit_answer(), "break")[1])
        self.actions.append(self.button(answer, "Answer", self.submit_answer))

        output = tk.Frame(self.win, bg=self.colors["PANEL"])
        output.pack(fill="both", expand=True, padx=14)
        scroll = ttk.Scrollbar(output, style="Dash.Vertical.TScrollbar")
        scroll.pack(side="right", fill="y")
        self.output = tk.Text(output, bg=self.colors["PANEL"], fg=self.colors["TEXT"], padx=12, pady=10, wrap="word", relief="flat",
                              font=(self.dashboard.font_family, 11), yscrollcommand=scroll.set, takefocus=True,
                              highlightthickness=1, highlightbackground=self.colors["PANEL"], highlightcolor=self.colors["TEXT"])
        self.output.pack(fill="both", expand=True)
        scroll.configure(command=self.output.yview)
        self.display("Choose Books to find imported Markdown or text notes. Enter a book number and choose Open book.")

    def button(self, parent, label, action):
        button = self.dashboard._btn(parent, label, action)
        button.configure(takefocus=True, highlightthickness=1, highlightbackground=self.colors["BG"], highlightcolor=self.colors["TEXT"])
        button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
        button.pack(side="left", padx=(0, 6))
        return button

    def entry(self, parent, **options):
        return tk.Entry(parent, bg=self.colors["PANEL"], fg=self.colors["TEXT"], insertbackground=self.colors["TEXT"], relief="flat",
                        font=(self.dashboard.font_family, 11), highlightthickness=1, highlightbackground=self.colors["PANEL"],
                        highlightcolor=self.colors["TEXT"], **options)

    def show_import_status(self):
        dashboard = self.dashboard
        for button in self.import_buttons:
            button.configure(state="disabled" if dashboard._markdown_importing else "normal")
        summary = dashboard._markdown_status.splitlines()
        if summary:
            self.import_status.configure(text=summary[0][:220])
            self.import_status.pack(fill="x", padx=14, pady=(4, 0), after=self.import_buttons[0].master)

    def submit_number(self, command):
        value = self.number.get().strip().lstrip("0")
        if not value.isascii() or not value.isdecimal() or len(value) > 7:
            self.display("Enter a positive book or topic number from the list.")
            self.number.focus_set()
            return
        self.submit(f"{command} {value}")

    def submit_page(self, command):
        value = self.page.get().strip()
        if not value:
            self.submit(command)
        elif value.isascii() and value.isdecimal() and value.strip("0") and len(value) <= 7:
            self.submit(f"{command} {value.lstrip('0')}")
        else:
            self.display("Enter a positive list page number or leave it blank for page one.")
            self.page.focus_set()

    def submit_answer(self):
        answer = self.answer.get().strip()
        if answer and not self.busy:
            self.submit(f"answer {answer}")
            self.answer.delete(0, "end")

    def submit(self, args):
        if self.busy:
            return
        self.busy = True
        for button in self.actions:
            button.configure(state="disabled")
        self.display("Working…")

        def work():
            try:
                from kaiyou.study import run
                result = run(self.dashboard.svc.store, args, "panel")
            except Exception as exc:
                result = f"Study unavailable: {exc}"
            self.dashboard.q.put(("study", self, result))

        threading.Thread(target=work, daemon=True).start()

    def finish(self, result):
        self.busy = False
        for button in self.actions:
            button.configure(state="normal")
        self.display(result)

    def display(self, text):
        self.output.configure(state="normal")
        self.output.delete("1.0", "end")
        self.output.insert("1.0", text)
        self.output.configure(state="disabled")
