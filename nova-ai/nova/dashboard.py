"""
KaiYou Learning Dashboard - a native window (tkinter) that shows what KaiYou is learning, live,
and lets you steer it: focus on a topic for a set time, learn/absorb now, pause, change the bandwidth share.

Open it with /dashboard in the chat, the Dashboard icon, or Ctrl+D.
Data is read in-process; anything slow runs on a background thread so the window never freezes.
Refreshes every 4 s only while the window is open and not minimized.
"""
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import Counter
from tkinter import filedialog, ttk

from nova import absorb, polite, webmind
from nova import config, center, learn, theme, uikit, winplace

# Colors come from nova/theme.py and are refreshed by apply_palette() each time a window is created, so the Hub and the
# Dashboard opened from the chat always follow the saved look (Settings, gui section).
BG = PANEL = PANEL2 = HOVER = BORDER = TEXT = SOFT = MUTED = ACCENT = ACCENT_HI = ACCENT_BG = ON_ACCENT = ""
GOOD = BAD = LINK = SCROLL = SCROLL_HI = BTN = BTN_HI = ""
MODE = "dark"
FONT = "Segoe UI"


def apply_palette(pal, font=None):
    """Copy the palette (theme.active()) into this module's color names. Call before building widgets."""
    global BG, PANEL, PANEL2, HOVER, BORDER, TEXT, SOFT, MUTED, ACCENT, ACCENT_HI, ACCENT_BG, ON_ACCENT
    global GOOD, BAD, LINK, SCROLL, SCROLL_HI, BTN, BTN_HI, MODE, FONT
    BG, PANEL, PANEL2, HOVER, BORDER = pal["BG"], pal["PANEL"], pal["PANEL2"], pal["HOVER"], pal["BORDER"]
    TEXT, SOFT, MUTED = pal["TEXT"], pal["SOFT"], pal["MUTED"]
    ACCENT, ACCENT_HI, ACCENT_BG, ON_ACCENT = pal["ACCENT"], pal["ACCENT_HI"], pal["ACCENT_BG"], pal["ON_ACCENT"]
    GOOD, BAD, LINK, SCROLL, SCROLL_HI = pal["GOOD"], pal["BAD"], pal["LINK"], pal["SCROLL"], pal["SCROLL_HI"]
    BTN, BTN_HI = HOVER, BORDER
    MODE = pal.get("MODE", "dark")
    if font:
        FONT = font


def current_palette(svc=None, root=None):
    """(palette, font family) for the saved look. Never raises; a missing service means the dark default."""
    try:
        gui = (svc.settings() or {}).get("gui") if svc is not None else {}
    except Exception:
        gui = {}
    pal = theme.active(gui if isinstance(gui, dict) else {})
    family = "Segoe UI"
    try:
        from tkinter import font as tkfont
        family = theme.pick_font(tkfont.families(root), theme.UI_FONTS, "TkDefaultFont")
    except Exception:
        pass
    return pal, family


apply_palette(theme.active({}))


def tooltip(widget, text):
    """Small label under the widget after Enter, gone on Leave or click. One window at a time, no timers."""
    state = {"win": None}

    def hide(_e=None):
        if state["win"] is not None:
            try:
                state["win"].destroy()
            except tk.TclError:
                pass
            state["win"] = None

    def show(_e=None):
        hide()
        try:
            tip = state["win"] = tk.Toplevel(widget)
            tip.overrideredirect(True)
            tip.geometry(f"+{widget.winfo_rootx() + 8}+{widget.winfo_rooty() + widget.winfo_height() + 6}")
            tk.Label(tip, text=text, bg=HOVER, fg=TEXT, padx=8, pady=4, font=(FONT, 9),
                     highlightthickness=1, highlightbackground=BORDER).pack()
        except tk.TclError:
            state["win"] = None
    widget.bind("<Enter>", show, add="+")
    for seq in ("<Leave>", "<ButtonPress>", "<Destroy>"):
        widget.bind(seq, hide, add="+")
    return hide


def row_text(values):
    """One table row as plain text for the clipboard."""
    return "  /  ".join(str(v) for v in values if str(v) != "")


def slim_scrollbar_style(style, name, trough):
    """Thin scrollbar like the chat window's: no arrows, flat thumb."""
    style.layout(name, [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
        ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
    style.configure(name, troughcolor=trough, background=SCROLL, bordercolor=trough, lightcolor=SCROLL,
                    darkcolor=SCROLL, arrowsize=9, gripcount=0, relief="flat")
    style.map(name, background=[("active", SCROLL_HI)])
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
        pal, family = current_palette(svc, root)
        apply_palette(pal, family)
        self.pal, self.scale = pal, winplace.ui_scale(root)
        w = self.win = tk.Toplevel(root)
        w.title("KaiYou - Learning Dashboard")
        w.configure(bg=BG)
        w.geometry(f"{round(1050 * self.scale)}x{round(730 * self.scale)}")
        w.minsize(round(720 * self.scale), round(570 * self.scale))
        try:
            from nova import icons
            icons.app_icon(w, "kaiyou")
        except Exception:
            pass
        self._style()
        self._build()
        try:
            from nova import winstyle
            w.after(50, lambda: winstyle.apply(w, BG, BORDER, TEXT, dark=MODE == "dark"))
        except Exception:
            pass
        w.protocol("WM_DELETE_WINDOW", self.close)
        w.bind("<Escape>", lambda e: self.close())
        self.refresh(heavy=True)
        self._poll()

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
        st.configure("Dash.Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT,
                     borderwidth=0, rowheight=round(39 * self.scale), bordercolor=PANEL, lightcolor=PANEL,
                     darkcolor=PANEL, font=(FONT, 10))
        st.configure("Dash.Treeview.Heading", background=BTN, foreground=MUTED, relief="flat",
                     borderwidth=0, padding=(2, 8), font=(FONT, 9, "bold"))
        st.map("Dash.Treeview", background=[("selected", ACCENT_BG)], foreground=[("selected", TEXT)])
        st.layout("Dash.TNotebook", [("Frame.border", {"sticky": "nswe"})])
        st.layout("Dash.TNotebook.Tab", [])
        st.configure("Dash.TNotebook", background=BG, borderwidth=0, tabmargins=0)
        slim_scrollbar_style(st, "Dash.Vertical.TScrollbar", PANEL)
        slim_scrollbar_style(st, "DashBg.Vertical.TScrollbar", BG)
        for name in ("TCombobox", "TSpinbox"):
            st.configure(name, fieldbackground=PANEL2, background=HOVER, foreground=TEXT, arrowcolor=TEXT,
                         bordercolor=BORDER, lightcolor=PANEL2, darkcolor=PANEL2, padding=4)
            st.map(name, fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", TEXT)],
                   selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", TEXT)])
        st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=PANEL2, borderwidth=0)
        self.win.option_add("*TCombobox*Listbox.background", PANEL2)
        self.win.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.win.option_add("*TCombobox*Listbox.selectBackground", ACCENT_BG)
        self.win.option_add("*TCombobox*Listbox.selectForeground", TEXT)
        self.win.option_add("*TCombobox*Listbox.font", (FONT, 10))

    def _label(self, parent, text, size=10, fg=TEXT, bold=False, **kw):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=fg, anchor="w",
                        font=(FONT, size, "bold" if bold else "normal"), **kw)

    def _card(self, parent, title):
        f = tk.Frame(parent, bg=PANEL)
        self._label(f, title, 12, TEXT, True).pack(fill="x", padx=16, pady=(12, 8))
        body = tk.Frame(f, bg=PANEL)
        body.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        return f, body

    def _btn(self, parent, text, cmd, accent=False):
        return tk.Button(parent, text=text, bg=ACCENT if accent else BTN, fg=ON_ACCENT if accent else TEXT,
                         activebackground=ACCENT_HI if accent else BTN_HI,
                         activeforeground=ON_ACCENT if accent else TEXT, relief="flat", bd=0,
                         font=(FONT, 10, "bold"), padx=13, pady=6, cursor="hand2", command=cmd)

    def _table(self, parent, cols, height=4):
        table = ttk.Treeview(parent, style="Dash.Treeview", columns=[c[0] for c in cols],
                             show="headings", height=height, selectmode="browse")
        for key, name, width in cols:
            table.heading(key, text=name, anchor="w")
            table.column(key, width=round(width * self.scale), minwidth=round(50 * self.scale),
                         stretch=key in ("task", "what", "p"))
        bar = ttk.Scrollbar(parent, command=table.yview, style="Dash.Vertical.TScrollbar")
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
        outer = self.outer = tk.Frame(w, bg=BG)
        outer.pack(fill="both", expand=True, padx=24, pady=18)
        head = tk.Frame(outer, bg=BG)
        head.pack(fill="x")
        sc = self.scale
        logo = self.logo = tk.Canvas(head, width=round(40 * sc), height=round(40 * sc), bg=BG, highlightthickness=0)
        logo.pack(side="left", padx=(0, 12))
        for x, h in enumerate((12, 26, 38, 20, 30, 12)):
            logo.create_line((5 + x*6) * sc, (20-h/2) * sc, (5 + x*6) * sc, (20+h/2) * sc, fill=ACCENT,
                             width=round(4 * sc), capstyle="round")
        self.heading = self._label(head, "Command Center", 19, TEXT, True)
        self.heading.pack(side="left")
        self.summary = self._label(head, "Checking status...", 10, MUTED, True)
        self.summary.pack(side="right")
        nav = self.nav = tk.Frame(outer, bg=BG)
        nav.pack(fill="x", pady=(14, 0))
        self.tabs = ttk.Notebook(outer, style="Dash.TNotebook")
        self.tabs.pack(fill="both", expand=True, pady=(14, 0))
        self.center, library, self.controls, history = [tk.Frame(self.tabs, bg=BG) for _ in range(4)]
        self.history = history
        self._nav = {}
        for page, title in ((self.center, "Overview"), (library, "Knowledge"), (self.controls, "Learning controls"),
                            (history, "Activity")):
            self.tabs.add(page)
            block = tk.Frame(nav, bg=BG)
            block.pack(side="left", padx=(0, 20))
            button = self._btn(block, title, lambda p=page: self.tabs.select(p))
            button.configure(bg=BG, padx=4)
            button.pack()
            line = tk.Frame(block, height=3, bg=BG)
            line.pack(fill="x")
            self._nav[str(page)] = (button, line)
        def select(event=None):
            for name, (button, line) in self._nav.items():
                active = name == self.tabs.select()
                button.configure(fg=ACCENT if active else MUTED)
                line.configure(bg=ACCENT if active else BG)
        self.tabs.bind("<<NotebookTabChanged>>", select)
        select()
        stats = self.stats = tk.Frame(self.center, bg=BG)
        stats.pack(fill="x", pady=(0, 14))
        self.metrics = []
        for i, (title, color) in enumerate((("Workers", ACCENT), ("Knowledge base", LINK),
                                             ("Local model", GOOD))):
            stats.columnconfigure(i, weight=1, uniform="metric")
            card = tk.Frame(stats, bg=PANEL)
            card.grid(row=0, column=i, sticky="ew", padx=(0 if i == 0 else 6, 0 if i == 2 else 6))
            tk.Frame(card, bg=color, width=3).pack(side="left", fill="y")
            self._label(card, title, 10, MUTED, True).pack(fill="x", padx=15, pady=(12, 0))
            value = self._label(card, "Loading", 17, TEXT, True)
            value.pack(fill="x", padx=15)
            detail = self._label(card, "", 9, MUTED)
            detail.pack(fill="x", padx=15, pady=(0, 12))
            self.metrics.append((value, detail))
        block, body = self._card(self.center, "Worker status")
        self.worker_panel = block
        block.pack(fill="both", expand=True)
        self._worker_message = "Checking worker reports..."
        self.worker_detail = self._label(body, self._worker_message, 10, MUTED)
        self.worker_detail.pack(side="bottom", fill="x", pady=(10, 0))
        self.workers = self._table(body, [("source", "Worker", 120), ("state", "Status", 100),
                                          ("task", "Latest update", 290), ("age", "Updated", 100)])
        for state, color in (("running", ACCENT), ("busy", ACCENT), ("stale", BAD), ("blocked", BAD),
                             ("invalid", BAD), ("queued", MUTED)):
            self.workers.tag_configure(state, foreground=color)
        self.workers.bind("<<TreeviewSelect>>", self._detail)
        foot = tk.Frame(self.center, bg=BG)
        foot.pack(fill="x", pady=(12, 0))
        self.pill_state = self._label(foot, "", 10, MUTED)
        self.pill_state.pack(side="left", fill="x", expand=True)
        refresh_button = self._btn(foot, "Refresh", lambda: self.refresh(True))
        refresh_button.pack(side="right")
        tooltip(refresh_button, "Refresh (F5)")
        search_button = self._btn(foot, "Search knowledge", lambda: self.hub.navigate("library") if self.hub else self.tabs.select(library), True)
        self.accent_widgets.append(search_button)
        search_button.pack(side="right", padx=10)

        search = tk.Frame(library, bg=PANEL, padx=14, pady=12)
        search.pack(fill="x")
        self.query = tk.Entry(search, bg=BG, fg=TEXT, insertbackground=ACCENT, relief="flat", font=(FONT, 11))
        self.query.pack(side="left", fill="x", expand=True, ipady=7)
        self.query.bind("<Return>", self._search)
        self._btn(search, "Search local files", self._search, True).pack(side="left", padx=(10, 0))
        self._btn(search, "Clear", self._clear_search).pack(side="left", padx=(8, 0))
        imports = tk.Frame(library, bg=PANEL, padx=14, pady=8)
        imports.pack(fill="x", pady=(0, 12))
        self.import_buttons = (
            self._btn(imports, "Import note files…", self._choose_markdown),
            self._btn(imports, "Import note folder…", lambda: self._choose_markdown(folder=True)),
        )
        for button in self.import_buttons:
            button.configure(takefocus=True, highlightthickness=1, highlightbackground=PANEL, highlightcolor=TEXT)
            button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
            button.pack(side="left", padx=(0, 8))
        result_box = tk.Frame(library, bg=PANEL)
        result_box.pack(fill="both", expand=True)
        self.result = tk.Text(result_box, bg=PANEL, fg=TEXT, padx=16, pady=12, relief="flat", height=5,
                              font=(FONT, 10), wrap="word", state="disabled", spacing3=5, highlightthickness=0,
                              selectbackground=ACCENT_BG, selectforeground=TEXT, inactiveselectbackground=ACCENT_BG)
        self._text_scroll(self.result)
        self.result.tag_configure("title", foreground=ACCENT, font=(FONT, 11, "bold"))
        self._search_id = 0
        self._searching = False
        self._knowledge_body = ""
        self._markdown_importing = False
        self._markdown_status = ""
        # Keep the original text-widget API for integrations.
        self.learned = self.result
        self._library = library
        lower = tk.Frame(library, bg=BG)
        lower.pack(fill="both", expand=True, pady=(12, 0))
        sc, sb = self._card(lower, "Web topics")
        sc.pack(side="left", fill="both", expand=True, padx=(0, 6))
        self.subs = self._table(sb, [("p", "Topic", 105), ("pages", "Pages", 68), ("last", "Last read", 89)], 2)
        rc, rb = self._card(lower, "Recently learned")
        rc.pack(side="left", fill="both", expand=True, padx=(6, 0))
        self.recent = self._table(rb, [("what", "Source", 195), ("when", "Updated", 98)], 2)
        focus, fb = self._card(self.controls, "Focus on a topic")
        focus.pack(fill="x")
        row = tk.Frame(fb, bg=PANEL)
        row.pack(fill="x")
        self.topic = tk.Entry(row, bg=BG, fg=TEXT, insertbackground=ACCENT, relief="flat", font=(FONT, 11))
        self.topic.pack(side="left", fill="x", expand=True, ipady=7)
        self.topic.insert(0, "e.g. vocal mixing")
        self.topic.bind("<FocusIn>", lambda e: self.topic.get().startswith("e.g.") and self.topic.delete(0, "end"))
        self.topic.bind("<Return>", lambda e: self.start_focus())
        self.dur = ttk.Combobox(row, values=[d[0] for d in DURATIONS], width=10, state="readonly")
        self.dur.set("2 hours")
        self.dur.pack(side="left", padx=10)
        self._btn(row, "Start", self.start_focus, True).pack(side="left")
        self._btn(row, "Stop", self.stop_focus).pack(side="left", padx=(6, 0))
        self.focus_lbl = self._label(fb, "", fg=MUTED)
        self.focus_lbl.pack(fill="x", pady=8)
        self.focus_bar = ttk.Progressbar(fb, maximum=100)
        self.focus_bar.pack(fill="x")
        controls, cb = self._card(self.controls, "Web learning")
        controls.pack(fill="x", pady=12)
        self.pill_budget = self._label(cb, "", fg=MUTED)
        self.pill_budget.pack(fill="x", pady=(0, 8))
        row = tk.Frame(cb, bg=PANEL)
        row.pack(fill="x")
        self.pause_btn = self._btn(row, "Pause web learning", self.toggle_web)
        self.pause_btn.pack(side="left")
        self._btn(row, "Learn now", lambda: self._job("Learning", lambda: webmind.learn_cycle(force=True))).pack(side="left", padx=8)
        self._label(row, "Bandwidth %", fg=MUTED).pack(side="left", padx=6)
        self.share = ttk.Spinbox(row, from_=0.1, to=10, increment=0.1, width=5, command=self.set_share)
        self.share.pack(side="left")
        self._label(row, "Link Mbps", fg=MUTED).pack(side="left", padx=5)
        self.link = ttk.Spinbox(row, from_=1, to=100000, width=7, command=self.set_share)
        self.link.pack(side="left")
        for field in (self.link, self.share):
            field.bind("<Return>", lambda e: self.set_share())
            field.bind("<FocusOut>", lambda e: self.set_share())
        self.rate_label = self._label(cb, "", fg=MUTED)
        self.rate_label.pack(anchor="w", pady=4)
        local, row = self._card(self.controls, "Local inbox")
        local.pack(fill="x")
        self._btn(row, "Open folder", self.open_inbox).pack(side="left", padx=(0, 8))
        self._btn(row, "Absorb files", lambda: self._job("Absorbing", lambda: absorb.cycle(force=True)), True).pack(side="left")
        study_button = self._btn(row, "Study notes…", self._open_study)
        study_button.configure(takefocus=True, highlightthickness=1, highlightbackground=PANEL, highlightcolor=TEXT)
        study_button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
        study_button.pack(side="left", padx=(8, 0))
        self.ctrl_lbl = self._label(self.controls, "", fg=MUTED, wraplength=620, justify="left")
        self.ctrl_lbl.pack(fill="x", pady=10)
        act_box = tk.Frame(history, bg=PANEL)
        act_box.pack(fill="both", expand=True)
        self.act = tk.Text(act_box, bg=PANEL, fg=TEXT, relief="flat", font=(FONT, 10), height=6,
                           wrap="word", padx=16, pady=14, state="disabled", spacing3=8, highlightthickness=0,
                           selectbackground=ACCENT_BG, selectforeground=TEXT, inactiveselectbackground=ACCENT_BG)
        self.act.tag_configure("src", foreground=ACCENT)
        self.act.tag_configure("muted", foreground=MUTED)
        self._text_scroll(self.act)
        self._context_menus()
        self._refreshing = False
        self._pending = False
        self._sources = None

    def _text_scroll(self, text):
        """Pack a read-only Text with a slim scrollbar that only shows when the text is longer than the box."""
        bar = ttk.Scrollbar(text.master, command=text.yview, style="Dash.Vertical.TScrollbar")

        def scroll(lo, hi):
            bar.set(lo, hi)
            if float(lo) <= 0 and float(hi) >= 1:
                bar.pack_forget()
            elif not bar.winfo_manager():
                bar.pack(side="right", fill="y", before=text)
        text.configure(yscrollcommand=scroll)
        text.pack(fill="both", expand=True)

    def popup(self, event, items):
        """Context menu at the pointer. `items` is a list of (label, command) or None for a separator."""
        menu = tk.Menu(self.win, tearoff=0, bg=PANEL, fg=TEXT, activebackground=ACCENT_BG, activeforeground=TEXT,
                       bd=0, relief="flat", font=(FONT, 10))
        for item in items:
            if item is None:
                menu.add_separator()
            else:
                menu.add_command(label=item[0], command=item[1])
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            menu.grab_release()
        return "break"

    def copy_text(self, text):
        self.win.clipboard_clear()
        self.win.clipboard_append(text)

    def table_menu(self, table):
        """Right-click on a table row: select it, then copy its text or refresh."""
        def handler(event):
            row = table.identify_row(event.y)
            if row:
                table.selection_set(row)
            items = []
            if row:
                items.append(("Copy row text", lambda: self.copy_text(row_text(table.item(row, "values")))))
            items.append(("Refresh", lambda: self.refresh(True)))
            return self.popup(event, items)
        uikit.bind_context(table, handler)

    def text_menu(self, text):
        """Right-click on read-only text: copy the selection or select everything."""
        def copy():
            try:
                self.copy_text(text.get("sel.first", "sel.last"))
            except tk.TclError:
                pass

        def select_all():
            text.tag_add("sel", "1.0", "end-1c")

        def handler(event):
            text.focus_set()
            return self.popup(event, [("Copy", copy), ("Select all", select_all)])
        uikit.bind_context(text, handler)
        uikit.accel(text, "a", lambda e: (select_all(), "break")[1])

    def _context_menus(self):
        self.table_menu(self.workers)
        self.text_menu(self.result)
        self.text_menu(self.act)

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
                from nova.markdown_import import import_notes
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
        self.ctrl_lbl.configure(text=f"{label}...", fg=ACCENT)

        def work():
            try:
                res = fn()
            except Exception as e:
                res = f"{type(e).__name__}: {e}"
            self.q.put(("job", label, res))
        threading.Thread(target=work, daemon=True).start()

    def start_focus(self):
        topic = self.topic.get().strip()
        if not topic or topic.startswith("e.g."):
            self.topic.focus_set()
            return
        minutes = dict(DURATIONS).get(self.dur.get(), 120)
        webmind.set_focus(topic, minutes)
        self._job("Starting focus", lambda: webmind.learn_cycle(force=True))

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
                        self.summary.configure(text=f"Refresh failed ({type(exc).__name__}). Retrying...", fg=BAD)
                        import logging
                        logging.getLogger("nova").exception("Dashboard refresh failed")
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
                    self.ctrl_lbl.configure(text=f"{msg[1]} done: {txt}", fg=MUTED)
                    self.refresh(heavy=True)
        except queue.Empty:
            pass
        self._tick = getattr(self, "_tick", 0) + 1
        if self.refresh_ms and self.win.state() != "iconic" and self._tick % max(1, self.refresh_ms // 250) == 0:
            self.refresh(heavy=self._tick % (max(10000, self.refresh_ms * 2) // 250) == 0)
        self.win.after(250, self._poll)

    def _render(self, d, heavy):
        st, web, (ok, why) = d.get("status", {}), d.get("web", {}), d.get("polite", (True, ""))
        working = st.get("working_on")
        if working:
            self.pill_state.configure(text=working, fg=ACCENT)
        elif st and ok:
            self.pill_state.configure(text="Ready to learn (PC is free)", fg=GOOD)
        else:
            self.pill_state.configure(text=why if st else "KaiYou status unavailable", fg=MUTED)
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
        if "error" not in web:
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
                                              f"{fs['learned']}/{max(1, fs['total'])} pages learned", fg=ACCENT)
                self.focus_bar["value"] = pct
            else:
                self.focus_lbl.configure(text="No active focus. Start a topic to request a web learning session.", fg=MUTED)
                self.focus_bar["value"] = 0
            self.subs.delete(*self.subs.get_children())
            for name in ["Focus", "Music", "PC", "You", "Sources"]:
                if name in subs:
                    s = subs[name]
                    self.subs.insert("", "end", values=(name, f"{s['learned']}/{s['total']}", _ago(s["last"])))
            self.recent.delete(*self.recent.get_children())
            rows = [(t, f"Web - {sub}: {label} ({b / 1000:.1f} KB)") for t, sub, label, b in web.get("recent", [])]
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
        merged = [(a.get("time"), a.get("source"), a.get("text")) for a in acts] + log
        merged = sorted((m for m in merged if m[0]), key=lambda m: -m[0])[:80]
        checked = time.strftime("%H:%M:%S")
        mode = "Manual" if not self.refresh_ms else "Live"
        if worker_errors or not st:
            mode = "Partial status" if st or reports else "Status unavailable"
        self.summary.configure(fg=GOOD if st and not worker_errors else BAD, text=f"{mode} / {checked}")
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
            self.act.insert("end", "Nothing yet - KaiYou learns while you're idle. Try 'Learn from web now'.", "muted")
        self.act.configure(state="disabled")

    def close(self):
        LearningDashboard._open = None
        self.win.destroy()


class MarkdownStudyPanel:
    def __init__(self, dashboard):
        self.dashboard = dashboard
        self.busy = False
        self.actions = []
        self.win = tk.Toplevel(dashboard.win, bg=BG)
        self.win.title("Study notes")
        self.win.geometry("680x480")
        self.win.minsize(555, 375)
        self.win.protocol("WM_DELETE_WINDOW", self.win.withdraw)
        self.win.bind("<Escape>", lambda event: (self.win.withdraw(), "break")[1])

        imports = tk.Frame(self.win, bg=BG)
        imports.pack(fill="x", padx=14, pady=(12, 0))
        self.import_buttons = tuple(
            self.button(imports, label, lambda f=folder: dashboard._choose_markdown(folder=f, parent=self.win))
            for label, folder in (("Import files…", False), ("Import folder…", True))
        )
        self.actions.append(self.button(imports, "Run team", lambda: self.submit("team")))
        self.actions.append(self.button(imports, "Shared notes", lambda: self.submit("shared")))
        self.import_status = dashboard._label(self.win, "", fg=MUTED, justify="left", wraplength=510)
        self.show_import_status()

        browser = tk.Frame(self.win, bg=BG)
        browser.pack(fill="x", padx=14, pady=(8, 0))
        self.books = self.button(browser, "Books", lambda: self.submit_page("books"))
        self.actions.append(self.books)
        self.actions.append(self.button(browser, "Topics", lambda: self.submit_page("topics")))
        dashboard._label(browser, "Number").pack(side="left", padx=(4, 4))
        self.number = self.entry(browser, width=5)
        self.number.pack(side="left", padx=(0, 8), ipady=3)
        self.actions.append(self.button(browser, "Open book", lambda: self.submit_number("book")))
        self.actions.append(self.button(browser, "Study topic", lambda: self.submit_number("topic")))

        review = tk.Frame(self.win, bg=BG)
        review.pack(fill="x", padx=14, pady=(6, 8))
        self.actions.append(self.button(review, "Review", lambda: self.submit_page("review")))
        for label, command in (("Check", "check"), ("Watch edits", "watch"), ("Stop watching", "unwatch")):
            self.actions.append(self.button(review, label, lambda arg=command: self.submit(arg)))
        dashboard._label(review, "List page").pack(side="left", padx=(4, 4))
        self.page = self.entry(review, width=4)
        self.page.pack(side="left", ipady=3)

        answer = tk.Frame(self.win, bg=BG)
        answer.pack(fill="x", side="bottom", padx=14, pady=(8, 12))
        dashboard._label(answer, "Your answer").pack(side="left", padx=(0, 8))
        self.answer = self.entry(answer)
        self.answer.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=4)
        self.answer.bind("<Return>", lambda event: (self.submit_answer(), "break")[1])
        self.actions.append(self.button(answer, "Answer", self.submit_answer))

        output = tk.Frame(self.win, bg=PANEL)
        output.pack(fill="both", expand=True, padx=14)
        scroll = ttk.Scrollbar(output)
        scroll.pack(side="right", fill="y")
        self.output = tk.Text(output, bg=PANEL, fg=TEXT, padx=12, pady=10, wrap="word", relief="flat",
                              font=(FONT, 11), yscrollcommand=scroll.set, takefocus=True,
                              highlightthickness=1, highlightbackground=PANEL, highlightcolor=TEXT)
        self.output.pack(fill="both", expand=True)
        scroll.configure(command=self.output.yview)
        self.display("Choose Books to find imported Markdown or text notes. Enter a book number and choose Open book.")

    def button(self, parent, label, action):
        button = self.dashboard._btn(parent, label, action)
        button.configure(takefocus=True, highlightthickness=1, highlightbackground=BG, highlightcolor=TEXT)
        button.bind("<Return>", lambda event: (event.widget.invoke(), "break")[1])
        button.pack(side="left", padx=(0, 6))
        return button

    def entry(self, parent, **options):
        return tk.Entry(parent, bg=PANEL, fg=TEXT, insertbackground=TEXT, relief="flat",
                        font=(FONT, 11), highlightthickness=1, highlightbackground=PANEL,
                        highlightcolor=TEXT, **options)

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
                from nova.study import run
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
