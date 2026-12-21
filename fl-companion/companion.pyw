"""
FL Companion - a lightweight helper window for FL Studio.
Pure Python + tkinter (ships with Python). No installs, ~25 MB RAM, ~0% CPU idle.

Tabs: Chords | Melody | Drums | Tools | Session | Ask AI
Every generator exports a .mid you drag into FL Studio.
"""
import array
import json
import math
import queue
import os
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import music_engine as me  # noqa: E402
import synth  # noqa: E402
import commands as cmds  # noqa: E402
import desktop  # noqa: E402
import icons as ui_icons  # noqa: E402
from local_files import replace_text, write_export  # noqa: E402

try:
    import winsound  # Windows only, part of stdlib
except ImportError:
    winsound = None

APP_DIR = os.path.dirname(os.path.abspath(__file__))
FL_PROFILE_HOME = os.environ.get("KAIYOU_FL_HOME")
DATA_DIR = os.path.abspath(FL_PROFILE_HOME) if FL_PROFILE_HOME else os.path.join(os.path.expanduser("~"), "Documents", "FL Companion")
EXPORT_DIR = os.path.join(DATA_DIR, "Exports")
NOTES_DIR = os.path.join(DATA_DIR, "Session Notes")
SETTINGS_FILE = os.path.join(DATA_DIR, "settings.json")
AI_URL = "http://127.0.0.1:8765/api/ask"

BG, PANEL, FG, MUTED, ACCENT, ACCENT2 = "#18191b", "#202225", "#f4f2ef", "#b1b4bc", "#ff994d", "#303237"
BORDER, INK, INPUT, HOVER = "#383a40", "#171413", "#151619", "#40434a"
UI_FONT = "Segoe UI"  # upgraded to "Segoe UI Variable Text" on Windows 11 at startup

DEFAULTS = {"key": "A", "mood": "Dark / Trap", "bpm": 140, "on_top": True, "genre": "Trap",
            "bars_per_chord": 1, "chord_rhythm": "Sustain", "sevenths": False, "geometry": "",
            "ui_scale": 1.0, "accent": "Orange", "export_dir": "", "maximized": False}

# Same accent choices as KaiYou (Settings). Each: (accent, active/hover)
ACCENTS = {"Orange": ("#ff994d", "#ffb47c"), "Blue": ("#4c9dff", "#7ab6ff"), "Teal": ("#2ec4b6", "#5ad8cc"),
           "Green": ("#4cc76b", "#74d98d"), "Purple": ("#a77bff", "#bf9dff"), "Pink": ("#ff6fa8", "#ff93bf"),
           "Red": ("#ff5a5a", "#ff8080")}
UI_SCALES = [("Small (90%)", 0.9), ("Normal (100%)", 1.0), ("Large (115%)", 1.15), ("Larger (130%)", 1.3),
             ("Largest (150%)", 1.5)]
SCALE = 1.0


def fs(n):
    """Font size scaled by the UI size setting; 8 pt text is bumped to 9 pt so hints stay readable."""
    return max(6, round((9 if n == 8 else n) * SCALE))


def scoped_export_dir(path):
    if not path or not FL_PROFILE_HOME:
        return path
    root = os.path.normcase(os.path.realpath(DATA_DIR))
    folder = os.path.normcase(os.path.abspath(path))
    if not folder.startswith(root + os.sep):
        return ""
    resolved = os.path.normcase(os.path.realpath(folder))
    return path if resolved.startswith(root + os.sep) else ""


def apply_prefs(s):
    """Accent, UI size and export folder from settings. Call before building widgets."""
    global ACCENT, SCALE, EXPORT_DIR
    ACCENT = ACCENTS.get(s.get("accent") or "Orange", ACCENTS["Orange"])[0]
    try:
        SCALE = min(1.6, max(0.8, float(s.get("ui_scale") or 1.0)))
    except (TypeError, ValueError):
        SCALE = 1.0
    EXPORT_DIR = scoped_export_dir(s.get("export_dir")) or os.path.join(DATA_DIR, "Exports")


def load_settings():
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            settings = json.load(f)
    except (OSError, ValueError):
        settings = {}
    if not isinstance(settings, dict):
        settings = {}
    choices = {"key": me.NOTES, "mood": list(me.MOODS), "genre": list(me.GENRES),
               "accent": list(ACCENTS), "bars_per_chord": [1, 2],
               "chord_rhythm": ["Sustain", "Stabs", "Syncopated"]}
    for key, default in DEFAULTS.items():
        value = settings.get(key)
        types = (float, int) if key == "ui_scale" else (type(default),)
        if type(value) not in types or (key in choices and value not in choices[key]):
            settings[key] = default
    if not math.isfinite(settings["ui_scale"]):
        settings["ui_scale"] = DEFAULTS["ui_scale"]
    placement = desktop.parse_geometry(settings["geometry"])
    if not placement or not all(placement[:2]) or placement[2] is None:
        settings["geometry"] = ""
    return settings


def save_settings(s):
    replace_text(SETTINGS_FILE, json.dumps(s, indent=2))


def open_folder(path):
    path = os.path.abspath(path)
    os.makedirs(path, exist_ok=True)
    if sys.platform.startswith("win"):
        os.startfile(path)  # noqa
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# ------------------------------------------------------------------ tiny preview synth
SR = 22050


def _render(events, total_beats, bpm, drum=False):
    """events: (start_beat, len_beats, midi_note, vel). Returns 16-bit mono WAV bytes."""
    spb = 60.0 / bpm
    n_total = int((total_beats * spb + 0.3) * SR)
    buf = array.array("f", bytes(4 * n_total))
    rnd = random.Random(1)
    for start, length, note, vel in events:
        s0 = int(start * spb * SR)
        amp = vel / 127.0 * 0.22
        if drum:
            if note == 36:  # kick: pitch-swept sine
                n = int(0.35 * SR)
                ph = 0.0
                for i in range(min(n, n_total - s0)):
                    t = i / SR
                    f = 45 + 110 * math.exp(-t * 30)
                    ph += 2 * math.pi * f / SR
                    buf[s0 + i] += math.sin(ph) * math.exp(-t * 9) * amp * 3
            else:  # noise-based snare / clap / hats
                dec = {38: 18, 39: 22, 42: 70, 46: 14, 37: 40}.get(note, 30)
                n = int(min(0.3, 6.0 / dec) * SR)
                g = amp * (1.3 if note in (38, 39) else 0.7)
                for i in range(min(n, n_total - s0)):
                    buf[s0 + i] += (rnd.random() * 2 - 1) * math.exp(-i / SR * dec) * g
        else:
            f = 440.0 * 2 ** ((note - 69) / 12)
            n = int(length * spb * SR)
            w = 2 * math.pi * f / SR
            rel = int(0.05 * SR)
            for i in range(min(n + rel, n_total - s0)):
                env = min(1.0, i / 200.0) * (1.0 if i < n else 1 - (i - n) / rel) * math.exp(-i / SR * 1.2)
                buf[s0 + i] += (math.sin(w * i) + 0.3 * math.sin(2 * w * i)) * env * amp
    peak = max(1e-6, max(abs(x) for x in buf))
    scale = 32000 / max(peak, 1.0) if peak > 1.0 else 32000
    pcm = array.array("h", (int(x * scale) for x in buf))
    if sys.byteorder == "big":
        pcm.byteswap()
    data = pcm.tobytes()
    import struct
    hdr = b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16)
    return hdr + b"data" + struct.pack("<I", len(data)) + data


def play_events(events, total_beats, bpm, drum=False):
    if not winsound:
        return
    def worker():
        wav = _render(events, total_beats, bpm, drum)
        path = os.path.join(DATA_DIR, "_preview.wav")
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(path, "wb") as f:
            f.write(wav)
        winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
    threading.Thread(target=worker, daemon=True).start()


def stop_audio():
    if winsound:
        winsound.PlaySound(None, winsound.SND_PURGE)


# ------------------------------------------------------------------ app
class Companion(tk.Tk):
    def __init__(self):
        host = os.environ.get("KAIYOU_EMBED") or None
        if host is None:
            desktop.dpi_aware()
        super().__init__(use=host)
        self.embedded = host is not None
        self.s = load_settings()
        apply_prefs(self.s)
        global UI_FONT
        from tkinter import font as tkfont
        fams = set(tkfont.families(self))
        UI_FONT = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "Inter", "DejaVu Sans") if f in fams), "TkDefaultFont")
        self.configure(bg=BG)
        if not self.embedded:
            self.title("FL Companion")
            try:
                ui_icons.app_icon(self, "flcompanion")
            except Exception:
                pass
            self._restore_placement()
            self.attributes("-topmost", bool(self.s["on_top"]))
        self._style()
        self.session_start = time.time()
        self.prog = None
        self.melody = None
        self.grid_data = None
        self.taps = []
        self._q = queue.Queue()
        self._closing = False

        top = tk.Frame(self, bg=BG)
        top.pack(fill="x", padx=18, pady=(12, 10))
        tk.Frame(top, bg=ACCENT, width=3, height=22).pack(side="left", padx=(0, 9))
        tk.Label(top, text="FL Companion", fg=FG, bg=BG, font=(UI_FONT, fs(16), "bold")).pack(side="left")
        self.timer_lbl = tk.Label(top, text="00:00", fg=MUTED, bg=BG, font=("Consolas", fs(11)))
        self.on_top_var = tk.BooleanVar(value=self.s["on_top"])
        self._action(top, "Settings", "settings", self.open_settings, "Small.TButton").pack(side="right")
        if not self.embedded:
            ttk.Checkbutton(top, text="Pin", variable=self.on_top_var, command=self._toggle_top).pack(side="right", padx=10)
        self.timer_lbl.pack(side="right", padx=(0, 2))

        # global key / bpm bar
        bar = tk.Frame(self, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        bar.pack(fill="x", padx=18, pady=(0, 10))
        tk.Label(bar, text="Key", fg=MUTED, bg=PANEL, font=(UI_FONT, fs(9))).pack(side="left", padx=(10, 5), pady=8)
        self.key_var = tk.StringVar(value=self.s["key"])
        ttk.Combobox(bar, textvariable=self.key_var, values=me.NOTES, width=4, state="readonly").pack(side="left")
        tk.Label(bar, text="Tempo", fg=MUTED, bg=PANEL, font=(UI_FONT, fs(9))).pack(side="left", padx=(14, 5))
        self.bpm_var = tk.IntVar(value=self.s["bpm"])
        ttk.Spinbox(bar, from_=40, to=300, textvariable=self.bpm_var, width=5).pack(side="left")
        tk.Label(bar, text="BPM", fg=MUTED, bg=PANEL, font=(UI_FONT, fs(8))).pack(side="left", padx=5)
        self._action(bar, "Exports", "open", lambda: open_folder(EXPORT_DIR), "Small.TButton").pack(side="right", padx=8, pady=5)

        cbar = tk.Frame(self, bg=BG)
        cbar.pack(fill="x", padx=18, pady=(0, 2))
        self.cmd_var = tk.StringVar()
        self.cmd_entry = tk.Entry(cbar, textvariable=self.cmd_var, bg=INPUT, fg=FG, insertbackground=ACCENT,
                                  relief="flat", font=("Consolas", fs(11)), highlightthickness=1,
                                  highlightbackground=BORDER, highlightcolor=ACCENT)
        self.cmd_entry.pack(side="left", fill="x", expand=True, ipady=7)
        self.cmd_entry.bind("<Return>", lambda e: self._submit_cmd())
        self.cmd_entry.bind("<Tab>", self._complete_cmd)
        self.cmd_entry.bind("<Up>", lambda e: self._history(-1))
        self.cmd_entry.bind("<Down>", lambda e: self._history(1))
        self._action(cbar, "Run", "send", self._submit_cmd, "Accent.TButton").pack(side="right", padx=(6, 0))
        self.hint = tk.Label(self, text=f"/help for commands   ·   Tab to complete   ·   {desktop.label('L')} to focus",
                             fg=MUTED, bg=BG, anchor="w", font=(UI_FONT, fs(8)))
        self.hint.pack(fill="x", padx=19, pady=(0, 8))
        self.cmd_hist, self.hist_i = [], 0
        desktop.accel(self, "L", lambda e: self._focus_command())
        desktop.accel(self, "K", lambda e: self._open_command_palette())
        desktop.accel(self, "comma", lambda e: self._shortcut_settings())

        self.nb = nb = ttk.Notebook(self)
        nb.pack(fill="both", expand=True, padx=18, pady=(0, 8))
        self.tabs = {}
        for name, builder in [("Chords", self._tab_chords), ("Melody", self._tab_melody), ("Drums", self._tab_drums),
                              ("Tools", self._tab_tools), ("Session", self._tab_session),
                              ("Sounds", self._tab_sounds), ("Assistant", self._tab_assistant)]:
            f = tk.Frame(nb, bg=BG)
            self.tabs[name] = f
            builder(f)
        for name in ["Assistant", "Sounds", "Chords", "Melody", "Drums", "Tools", "Session"]:
            nb.add(self.tabs[name], text=name, padding=(2, 0))
        nb.enable_traversal()

        tk.Frame(self, bg=BORDER, height=1).pack(fill="x", padx=18)
        self.status = tk.Label(self, text="Ready", fg=MUTED, bg=BG, anchor="w", justify="left",
                               font=(UI_FONT, fs(8)))
        self.status.pack(fill="x", padx=18, pady=(5, 8))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(1, e.width)))
        self._tick()
        self._autosave_notes()
        self._poll_q()
        if (os.environ.get("KAIYOU_HUB_PIPE") or os.environ.get("KAIYOU_FL_WATCHER_PIPE")) and sys.stdin:
            def wait_for_parent():
                try:
                    sys.stdin.read(1)
                finally:
                    self._q.put(self._close)
            threading.Thread(target=wait_for_parent, daemon=True).start()
        if not self.embedded:
            self._build_menu()
            self.protocol("WM_DELETE_WINDOW", self._close)
            try:
                import winstyle  # dark, color-matched Windows 11 title bar
                self.after(60, lambda: winstyle.apply(self, BG, BORDER, FG))
            except Exception:
                pass

    def _restore_placement(self):
        dpi = desktop.ui_scale(self)
        monitors = desktop.monitor_work_areas(self)
        min_w = round(max(520, 510 * SCALE) * dpi)
        min_h = round(max(660, 530 + 120 * SCALE) * dpi)
        if monitors:
            min_w = min(min_w, min(m[2] for m in monitors))
            min_h = min(min_h, max(1, min(m[3] for m in monitors) - round(48 * dpi)))
        minimum = (min_w, min_h)
        self.minsize(*minimum)
        geometry = self.s["geometry"]
        if not geometry:
            w = round(max(600, 510 * SCALE) * dpi)
            h = round(790 * dpi)
            if monitors:
                left, top, width, height = next((m for m in monitors if m[0] <= 0 < m[0] + m[2]
                                                 and m[1] <= 0 < m[1] + m[3]), monitors[0])
                w = min(w, width)
                h = min(h, max(1, height - round(48 * dpi)))
                x = max(left, left + width - w - round(20 * dpi))
                y = top + round(12 * dpi)
            else:
                x, y = max(0, self.winfo_screenwidth() - w - 20), 40
            geometry = f"{w}x{h}+{x}+{y}"
        self._normal_geometry = desktop.clamp_geometry(geometry, monitors, minimum)
        self.geometry(self._normal_geometry)
        self.bind("<Configure>", self._remember_placement, add="+")
        if self.s["maximized"]:
            self.after_idle(self._maximize)

    def _maximize(self):
        try:
            self.state("zoomed")
        except tk.TclError:
            try:
                self.attributes("-zoomed", True)
            except tk.TclError:
                pass

    def _remember_placement(self, event=None):
        if event is not None and event.widget is not self:
            return
        state = self.state()
        if state in ("iconic", "withdrawn"):
            return
        maximized = state == "zoomed"
        if not maximized and self.tk.call("tk", "windowingsystem") == "x11":
            maximized = bool(self.attributes("-zoomed"))
        self.s["maximized"] = maximized
        if state == "normal" and not maximized:
            self._normal_geometry = self.geometry()

    def _focus_command(self):
        self.cmd_entry.focus_set()
        return "break"

    def _shortcut_settings(self):
        self.open_settings()
        return "break"

    def _build_menu(self):
        menu = tk.Menu(self)
        companion = tk.Menu(menu, tearoff=False)
        companion.add_command(label="Command Palette", accelerator=desktop.label("K"), command=self._open_command_palette)
        companion.add_command(label="Focus Command Entry", accelerator=desktop.label("L"), command=self._focus_command)
        companion.add_command(label="Exports", command=lambda: open_folder(EXPORT_DIR))
        companion.add_separator()
        companion.add_command(label="Settings", accelerator=desktop.label("comma"), command=self.open_settings)
        companion.add_command(label="Close", command=self._close)
        menu.add_cascade(label="Companion", menu=companion)
        tabs = tk.Menu(menu, tearoff=False)
        for tab in self.nb.tabs():
            tabs.add_command(label=self.nb.tab(tab, "text"), command=lambda page=tab: self.nb.select(page))
        menu.add_cascade(label="View", menu=tabs)
        self.configure(menu=menu)

    def _open_command_palette(self):
        if getattr(self, "_palette", None) and self._palette.winfo_exists():
            self._palette.lift()
            self._palette_entry.focus_set()
            return "break"
        win = self._palette = tk.Toplevel(self)
        win.title("Command Palette")
        win.transient(self)
        win.configure(bg=BG)
        tk.Label(win, text="Search commands", bg=BG, fg=FG, font=(UI_FONT, fs(9))).pack(
            anchor="w", padx=12, pady=(12, 4))
        query = tk.StringVar(win)
        entry = self._palette_entry = ttk.Entry(win, textvariable=query)
        entry.pack(fill="x", padx=12)
        results = tk.Listbox(win, height=10, width=32, bg=INPUT, fg=FG, selectbackground=ACCENT,
                             selectforeground=INK, exportselection=False, font=(UI_FONT, fs(10)))
        results.pack(fill="both", expand=True, padx=12, pady=(6, 12))
        empty = tk.Label(win, text="No matching commands", bg=BG, fg=MUTED, font=(UI_FONT, fs(9)))
        commands = cmds.all_command_names()

        def update(*_):
            term = query.get().strip().casefold()
            matches = [name for name in commands if term in name.casefold()]
            results.delete(0, "end")
            if matches:
                results.insert("end", *matches)
                results.selection_set(0)
                results.activate(0)
                empty.pack_forget()
            else:
                empty.pack(anchor="w", padx=12, pady=(0, 12))

        def choose(_=None):
            selection = results.curselection()
            if selection:
                self.cmd_var.set(results.get(selection[0]) + " ")
                win.destroy()
                self._focus_command()
                self.cmd_entry.icursor("end")
            return "break"

        def focus_results(_):
            if results.size():
                results.focus_set()
            return "break"

        query.trace_add("write", update)
        update()
        entry.bind("<Down>", focus_results)
        win.bind("<Return>", choose)
        results.bind("<Double-Button-1>", choose)
        win.bind("<Escape>", lambda e: win.destroy())
        entry.focus_set()
        return "break"

    # ---------------------------------------------------------- style helpers
    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor=BORDER,
                     lightcolor=BORDER, darkcolor=BORDER, focuscolor=ACCENT,
                     font=(UI_FONT, fs(9)))
        st.configure("TNotebook", background=BG, borderwidth=0, lightcolor=BG, darkcolor=BG, bordercolor=BG)
        st.configure("TNotebook.Tab", background=BG, foreground=MUTED, padding=(8, 7), borderwidth=0,
                     lightcolor=BG, darkcolor=BG, bordercolor=BG, font=(UI_FONT, fs(9), "bold"))
        st.map("TNotebook.Tab", background=[("selected", ACCENT2), ("active", PANEL)],
               foreground=[("selected", ACCENT), ("active", FG)])
        st.configure("TButton", background=ACCENT2, foreground=FG, padding=(10, 6), borderwidth=1,
                     lightcolor=ACCENT2, darkcolor=ACCENT2, focuscolor=ACCENT)
        st.map("TButton", background=[("active", HOVER)], bordercolor=[("focus", ACCENT)])
        st.configure("Accent.TButton", background=ACCENT, foreground=INK, font=(UI_FONT, fs(9), "bold"))
        st.map("Accent.TButton", background=[("active", ACCENTS.get(self.s["accent"], ACCENTS["Orange"])[1])],
               bordercolor=[("focus", FG)])
        st.configure("TCheckbutton", background=BG, foreground=FG, indicatorbackground=INPUT,
                     indicatorforeground=ACCENT)
        st.map("TCheckbutton", indicatorbackground=[("selected", ACCENT)],
               indicatorforeground=[("selected", INK)])
        st.configure("TCombobox", fieldbackground=INPUT, background=ACCENT2, foreground=FG, arrowcolor=FG)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
               selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", ACCENT)],
               background=[("readonly", ACCENT2)], bordercolor=[("focus", ACCENT)])
        st.configure("TSpinbox", fieldbackground=INPUT, background=ACCENT2, foreground=FG, arrowcolor=FG)
        st.map("TSpinbox", bordercolor=[("focus", ACCENT)])
        st.configure("Horizontal.TScale", troughcolor=PANEL, background=ACCENT, bordercolor=BG,
                     lightcolor=ACCENT, darkcolor=ACCENT)
        st.configure("Vertical.TScrollbar", background=ACCENT2, troughcolor=INPUT, arrowcolor=MUTED,
                     bordercolor=BORDER, darkcolor=ACCENT2, lightcolor=ACCENT2)
        st.configure("Small.TButton", padding=(8, 4), font=(UI_FONT, fs(8)))
        self.option_add("*TCombobox*Listbox.background", PANEL)
        self.option_add("*TCombobox*Listbox.foreground", FG)

    def _action(self, parent, text, icon, command, style="TButton"):
        button = ttk.Button(parent, text=text, command=command, style=style)
        zoom = SCALE * float(self.tk.call("tk", "scaling")) / (4 / 3)
        pixels = min((16, 20, 24, 28, 32), key=lambda size: abs(size - 16 * zoom))
        if style == "Accent.TButton":
            fg, bg, hover = INK, ACCENT, ACCENTS.get(self.s["accent"], ACCENTS["Orange"])[1]
        else:
            fg, bg, hover = FG, ACCENT2, HOVER
        normal = ui_icons.icon(self, icon, pixels, fg, bg)
        active = ui_icons.icon(self, icon, pixels, fg, hover)
        if normal and active:
            button.configure(image=(normal, "active", active), compound="left")
            button._icon_images = (normal, active)
        return button

    def _label(self, parent, text, size=9, color=FG, bold=False, wrap=False):
        label = tk.Label(parent, text=text, fg=color, bg=BG, font=(UI_FONT, fs(size), "bold" if bold else "normal"),
                         anchor="w", justify="left")
        if wrap:
            label.bind("<Configure>", lambda e: label.configure(wraplength=max(1, e.width - 4)))
        return label

    def _text(self, parent, height=6, mono=False):
        t = tk.Text(parent, height=height, bg=PANEL, fg=FG, insertbackground=FG, relief="flat", wrap="word",
                    highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
                    font=("Consolas" if mono else UI_FONT, fs(10)), padx=12, pady=10,
                    selectbackground=ACCENT2, selectforeground=FG)
        return t

    def _set_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)

    def _say(self, msg):
        self.status.configure(text=msg)

    def _key(self):
        return me.NOTES.index(self.key_var.get())

    def _bpm(self):
        try:
            return max(40, min(300, int(self.bpm_var.get())))
        except Exception:
            return 140

    def _export(self, midi, kind, label):
        fname = f"{datetime.now():%m%d_%H%M%S} {kind} {label}.mid".replace("/", "-").replace("#", "s")
        path = write_export(os.path.join(EXPORT_DIR, fname), midi.to_bytes())
        if kind in ("Chords", "Melody", "Drums", "Arp"):
            try:
                from suite_events import record_midi
                record_midi(kind)
            except Exception:
                pass  # Learning is optional when Companion runs alone.
        self.clipboard_clear()
        self.clipboard_append(path)
        self._say(f"Saved {os.path.basename(path)} (path copied). Drag it from the Exports folder into FL.")
        return path

    # ---------------------------------------------------------- Chords
    def _tab_chords(self, f):
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x", pady=(10, 4))
        self._label(row, "Mood").pack(side="left")
        self.mood_var = tk.StringVar(value=self.s["mood"])
        ttk.Combobox(row, textvariable=self.mood_var, values=list(me.MOODS), state="readonly", width=17).pack(side="left", padx=6)
        self.sev_var = tk.BooleanVar(value=self.s["sevenths"])
        ttk.Checkbutton(row, text="7ths", variable=self.sev_var).pack(side="left")

        row2 = tk.Frame(f, bg=BG)
        row2.pack(fill="x", pady=4)
        self._label(row2, "Bars/chord").pack(side="left")
        self.bpc_var = tk.IntVar(value=self.s["bars_per_chord"])
        ttk.Combobox(row2, textvariable=self.bpc_var, values=[1, 2], width=3, state="readonly").pack(side="left", padx=6)
        self._label(row2, "Rhythm").pack(side="left")
        self.crh_var = tk.StringVar(value=self.s["chord_rhythm"])
        ttk.Combobox(row2, textvariable=self.crh_var, values=["Sustain", "Stabs", "Syncopated"], width=11,
                     state="readonly").pack(side="left", padx=6)

        btns = tk.Frame(f, bg=BG)
        btns.pack(fill="x", pady=6)
        self._action(btns, "Generate", "create", self._gen_chords, "Accent.TButton").pack(side="left")
        self._action(btns, "Preview", "play", self._play_chords).pack(side="left", padx=4)
        self._action(btns, "Stop", "stop", stop_audio).pack(side="left")
        self._action(btns, "Export MIDI", "export", self._export_chords).pack(side="right")

        self.chord_big = tk.Label(f, text="Press Generate", fg=ACCENT, bg=PANEL, font=(UI_FONT, fs(16), "bold"), pady=12)
        self.chord_big.pack(fill="x", pady=(6, 2))
        self.chord_roman = tk.Label(f, text="", fg=MUTED, bg=PANEL, font=(UI_FONT, fs(10)), pady=4)
        self.chord_roman.pack(fill="x")

        self._label(f, "All chords in this key", bold=True).pack(fill="x", pady=(12, 2))
        self.diatonic_box = self._text(f, height=10, mono=True)
        self.diatonic_box.pack(fill="both", expand=True)
        self.key_var.trace_add("write", lambda *_: self._show_diatonic())
        self.mood_var.trace_add("write", lambda *_: self._show_diatonic())
        self.sev_var.trace_add("write", lambda *_: self._show_diatonic())
        self._show_diatonic()

    def _show_diatonic(self):
        scale = me.MOODS[self.mood_var.get()][0]
        root = self._key()
        lines = [f"{me.NOTES[root]} {scale}   (Camelot {me.camelot(root, 'Minor' in scale or scale in ('Dorian','Phrygian'))})",
                 "Notes: " + "  ".join(me.NOTES[n] for n in me.scale_notes(root, scale)), ""]
        for name, rn, semis in me.all_diatonic(root, scale, self.sev_var.get()):
            notes = " ".join(me.NOTES[(root + s) % 12] for s in semis)
            lines.append(f"{rn:<7}{name:<9}{notes}")
        self._set_text(self.diatonic_box, "\n".join(lines))

    def _gen_chords(self):
        self.prog = me.build_progression(self._key(), self.mood_var.get(), seed=random.random(),
                                         sevenths=self.sev_var.get() or None)
        self.chord_big.configure(text="  ".join(self.prog["names"]))
        self.chord_roman.configure(text=" - ".join(self.prog["romans"]) + f"   ({self.prog['scale']})")
        self._say("New progression. Melody tab will follow these chords.")

    def _chord_events(self):
        bpc = int(self.bpc_var.get())
        m = me.progression_to_midi(self.prog, self._bpm(), bpc, True, self.crh_var.get())
        return m, len(self.prog["names"]) * 4 * bpc

    def _play_chords(self):
        if not self.prog:
            self._gen_chords()
        m, beats = self._chord_events()
        ev = [(s / m.ppq, d / m.ppq, p, v) for s, d, p, v, c in m.notes]
        play_events(ev, beats, self._bpm())
        if not winsound:
            self._say("Preview works on Windows only.")

    def _export_chords(self):
        if not self.prog:
            self._gen_chords()
        m, _ = self._chord_events()
        self._export(m, "Chords", f"{self.key_var.get()} {' '.join(self.prog['names'])}")

    # ---------------------------------------------------------- Melody
    def _tab_melody(self, f):
        self._label(f, "Melody follows the current chord progression.", color=MUTED, wrap=True).pack(fill="x", pady=(10, 5))
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x", pady=4)
        self._label(row, "Scale").pack(side="left")
        self.mel_scale = tk.StringVar(value="(match chords)")
        ttk.Combobox(row, textvariable=self.mel_scale, values=["(match chords)"] + list(me.SCALES), width=16,
                     state="readonly").pack(side="left", padx=6)
        self._label(row, "Density").pack(side="left")
        self.density = tk.DoubleVar(value=0.6)
        ttk.Scale(row, from_=0.2, to=1.0, variable=self.density, length=90).pack(side="left", padx=6)

        btns = tk.Frame(f, bg=BG)
        btns.pack(fill="x", pady=6)
        self._action(btns, "Generate", "create", self._gen_melody, "Accent.TButton").pack(side="left")
        self._action(btns, "Preview", "play", self._play_melody).pack(side="left", padx=4)
        self._action(btns, "Stop", "stop", stop_audio).pack(side="left")
        self._action(btns, "Export MIDI", "export", self._export_melody).pack(side="right")

        self.roll = tk.Canvas(f, bg=INPUT, height=200, highlightthickness=1, highlightbackground=BORDER)
        self.roll.pack(fill="both", expand=True, pady=(8, 8))
        self.roll.bind("<Configure>", lambda e: self._draw_roll())
        self.mel_info = self._text(f, height=5, mono=True)
        self.mel_info.pack(fill="x")

    def _gen_melody(self):
        if not self.prog:
            self._gen_chords()
        scale = self.prog["scale"] if self.mel_scale.get() == "(match chords)" else self.mel_scale.get()
        self.melody = me.generate_melody(self._key(), scale, self.prog["voicings"], int(self.bpc_var.get()),
                                         self.density.get(), seed=random.random())
        self._draw_roll()
        names = " ".join(me.note_name(n) for _, _, n in self.melody[:24])
        self._set_text(self.mel_info, f"Over: {'  '.join(self.prog['names'])}\nScale: {scale}\n\n{names}")
        self._say("Melody ready. Preview it or export MIDI.")

    def _draw_roll(self):
        c = self.roll
        c.delete("all")
        if not self.melody:
            c.create_text(14, 15, text="Generate a melody to fill the piano roll", fill=MUTED,
                          anchor="nw", font=(UI_FONT, fs(9)))
            return
        left, top = 43, 24
        w = max(1, c.winfo_width() - left - 2)
        h = max(1, c.winfo_height() - top - 2)
        total = math.ceil(max(s + l for s, l, _ in self.melody) / 4) * 4
        lo = min(n for _, _, n in self.melody) - 1
        hi = max(n for _, _, n in self.melody) + 1
        row_height = h / (hi - lo + 1)
        for pitch in range(hi, lo - 1, -1):
            y = top + (hi - pitch) * row_height
            fill = PANEL if pitch % 12 not in (1, 3, 6, 8, 10) else INPUT
            c.create_rectangle(left, y, left + w, y + row_height, fill=fill, outline="")
            if pitch % 12 == 0 or pitch == hi:
                c.create_text(left - 8, y + row_height / 2, text=me.note_name(pitch), fill=MUTED,
                              anchor="e", font=("Consolas", fs(8)))
        for b in range(int(total) + 1):
            x = left + b / total * w
            c.create_line(x, top, x, top + h, fill=BORDER if b % 4 else "#555861")
            if b % 4 == 0 and b < total:
                c.create_text(x + 5, top / 2, text=str(b // 4 + 1), anchor="w", fill=MUTED,
                              font=("Consolas", fs(8)))
        for s, l, n in self.melody:
            x0 = left + s / total * w + 1
            x1 = max(x0 + 1, left + (s + l) / total * w - 1)
            y = top + (hi - n) * row_height
            c.create_rectangle(x0, y + 1, x1, y + max(2, row_height - 1), fill=ACCENT, outline="")

    def _play_melody(self):
        if not self.melody:
            self._gen_melody()
        beats = len(self.prog["names"]) * 4 * int(self.bpc_var.get())
        play_events([(s, l, n, 100) for s, l, n in self.melody], beats, self._bpm())

    def _export_melody(self):
        if not self.melody:
            self._gen_melody()
        self._export(me.melody_to_midi(self.melody, self._bpm()), "Melody", self.key_var.get())

    # ---------------------------------------------------------- Drums
    def _tab_drums(self, f):
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x", pady=(10, 4))
        self._label(row, "Genre").pack(side="left")
        self.genre_var = tk.StringVar(value=self.s["genre"])
        cb = ttk.Combobox(row, textvariable=self.genre_var, values=list(me.GENRES), width=11, state="readonly")
        cb.pack(side="left", padx=6)
        cb.bind("<<ComboboxSelected>>", lambda e: self.bpm_var.set(me.GENRES[self.genre_var.get()][0]))
        self._label(row, "Swing").pack(side="left")
        self.swing = tk.DoubleVar(value=0.0)
        ttk.Scale(row, from_=0, to=0.6, variable=self.swing, length=70).pack(side="left", padx=4)
        self._label(row, "Vary").pack(side="left")
        self.vary = tk.DoubleVar(value=0.5)
        ttk.Scale(row, from_=0, to=1, variable=self.vary, length=70).pack(side="left", padx=4)

        btns = tk.Frame(f, bg=BG)
        btns.pack(fill="x", pady=6)
        self._action(btns, "Generate", "create", self._gen_drums, "Accent.TButton").pack(side="left")
        self._action(btns, "Preview", "play", self._play_drums).pack(side="left", padx=4)
        self._action(btns, "Stop", "stop", stop_audio).pack(side="left")
        self._action(btns, "Export MIDI", "export", self._export_drums).pack(side="right")

        self._label(f, "Arrows move · Space or click toggles · R or right-click cycles hat rolls",
                    color=MUTED, size=8, wrap=True).pack(fill="x")
        self.drum_focus = (0, 0)
        self.drum_canvas = tk.Canvas(f, bg=PANEL, height=200, takefocus=True,
                                     highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        self.drum_canvas.pack(fill="x", pady=6)
        self.drum_canvas.bind("<Button-1>", lambda e: self._drum_click(e, False))
        desktop.bind_context(self.drum_canvas, lambda e: self._drum_click(e, True))
        self.drum_canvas.bind("<Configure>", lambda e: self._draw_drums())
        self.drum_canvas.bind("<FocusIn>", lambda e: self._draw_drums())
        self.drum_canvas.bind("<FocusOut>", lambda e: self._draw_drums())
        self.drum_canvas.bind("<KeyPress>", self._drum_key)
        self._label(f, "Tip: in FL, drop the MIDI on a channel's Piano Roll; kick=C3/C5, snare=D, clap=D#, hats=F#/A#.",
                    color=MUTED, size=8, wrap=True).pack(fill="x")

    def _gen_drums(self):
        self.grid_data = me.drum_pattern(self.genre_var.get(), 2, self.vary.get(), seed=random.random())
        self.drum_focus = (0, 0)
        self._draw_drums()

    def _draw_drums(self):
        c = self.drum_canvas
        c.delete("all")
        if not self.grid_data:
            c.create_text(10, 20, text="Press Generate", fill=MUTED, anchor="w")
            return
        w = max(c.winfo_width(), 70)
        label_w = 62
        steps = len(self.grid_data["Kick"])
        cw = (w - label_w - 4) / steps
        ch = 30
        self._dgeom = (label_w, cw, ch)
        focused = c == self.focus_get()
        for r, row in enumerate(me.DRUM_ROWS):
            y = r * ch + 6
            c.create_text(4, y + ch / 2 - 2, text=row, fill=MUTED, anchor="w", font=(UI_FONT, fs(8)))
            for i, v in enumerate(self.grid_data[row]):
                x = label_w + i * cw
                base = ACCENT2 if (i // 4) % 2 == 0 else BORDER
                fill = ACCENT if v == 1 else ("#ffd166" if v > 1 else base)
                c.create_rectangle(x + 1, y, x + cw - 1, y + ch - 6, fill=fill, outline="")
                if v > 1:
                    c.create_text(x + cw / 2, y + (ch - 6) / 2, text=str(v), fill="#111", font=(UI_FONT, fs(7), "bold"))
                if focused and self.drum_focus == (r, i):
                    c.create_rectangle(x + 1, y, x + cw - 1, y + ch - 6, outline=FG, width=2)

    def _drum_click(self, e, right):
        if not self.grid_data:
            return
        label_w, cw, ch = self._dgeom
        i = int((e.x - label_w) // cw)
        r = int((e.y - 6) // ch)
        if r < 0 or r >= len(me.DRUM_ROWS) or i < 0 or i >= len(self.grid_data["Kick"]):
            return
        self.drum_canvas.focus_set()
        self.drum_focus = (r, i)
        self._change_drum_step(r, i, right)
        return "break"

    def _drum_key(self, event):
        if not self.grid_data:
            return None
        key = event.keysym
        row, col = self.drum_focus
        directions = {"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}
        if key in directions:
            dy, dx = directions[key]
            self.drum_focus = (max(0, min(row + dy, len(me.DRUM_ROWS) - 1)),
                               max(0, min(col + dx, len(self.grid_data["Kick"]) - 1)))
            self._draw_drums()
        elif key in ("space", "Return") or (key.lower() == "r" and "Hat" in me.DRUM_ROWS[row]):
            self._change_drum_step(row, col, key.lower() == "r")
        else:
            return None
        return "break"

    def _change_drum_step(self, r, i, right):
        row = me.DRUM_ROWS[r]
        v = self.grid_data[row][i]
        if right and "Hat" in row:
            self.grid_data[row][i] = {0: 2, 1: 2, 2: 3, 3: 4, 4: 1}[v]
        else:
            self.grid_data[row][i] = 0 if v else 1
        self._draw_drums()

    def _play_drums(self):
        if not self.grid_data:
            self._gen_drums()
        m = me.drums_to_midi(self.grid_data, self._bpm(), self.swing.get())
        ev = [(s / m.ppq, d / m.ppq, p, v) for s, d, p, v, c in m.notes]
        play_events(ev * 1, len(self.grid_data["Kick"]) / 4, self._bpm(), drum=True)

    def _export_drums(self):
        if not self.grid_data:
            self._gen_drums()
        self._export(me.drums_to_midi(self.grid_data, self._bpm(), self.swing.get()), "Drums", self.genre_var.get())

    # ---------------------------------------------------------- Tools
    def _tab_tools(self, f):
        tap = tk.Frame(f, bg=BG)
        tap.pack(fill="x", pady=(10, 4))
        self.tap_btn = ttk.Button(tap, text="TAP TEMPO", style="Accent.TButton", command=self._tap)
        self.tap_btn.pack(side="left")
        self.tap_lbl = self._label(tap, "  tap 4+ times", color=MUTED)
        self.tap_lbl.pack(side="left")
        ttk.Button(tap, text="Use BPM", command=self._use_tap).pack(side="right")
        self.bind("<space>", lambda e: self._tap() if self.nb.select() == str(f) and self.focus_get() == self.nb else None)

        ttk.Button(f, text="Refresh for current Key/BPM", command=self._refresh_tools).pack(anchor="w", pady=6)
        self.tools_box = self._text(f, height=22, mono=True)
        self.tools_box.pack(fill="both", expand=True)
        self._refresh_tools()

    def _tap(self):
        now = time.time()
        if self.taps and now - self.taps[-1] > 2:
            self.taps = []
        self.taps.append(now)
        self.taps = self.taps[-12:]
        if len(self.taps) >= 2:
            gaps = [b - a for a, b in zip(self.taps, self.taps[1:])]
            self.tapped = round(60 / (sum(gaps) / len(gaps)))
            self.tap_lbl.configure(text=f"  {self.tapped} BPM ({len(self.taps)} taps)", fg=FG)

    def _use_tap(self):
        if getattr(self, "tapped", None):
            self.bpm_var.set(self.tapped)
            self._refresh_tools()

    def _refresh_tools(self):
        bpm, root = self._bpm(), self._key()
        lines = [f"DELAY / REVERB TIMES @ {bpm} BPM (ms)", f"{'note':<6}{'straight':>10}{'dotted':>10}{'triplet':>10}"]
        for lab, a, b, c in me.delay_times(bpm):
            lines.append(f"{lab:<6}{a:>10.1f}{b:>10.1f}{c:>10.1f}")
        bar_s = 240 / bpm
        lines += ["", f"1 bar = {bar_s:.3f}s   8 bars = {bar_s*8:.1f}s   16 bars = {bar_s*16:.1f}s",
                  f"Pre-delay for tight reverb: ~{60000/bpm/16:.0f} ms (1/64)", "",
                  f"808 / BASS TUNING - key of {me.NOTES[root]}"]
        for n, hz in me.tuning_808(root):
            lines.append(f"  {n:<5}{hz:>8} Hz")
        lines.append("  Tip: in FL, match the 808 sample's root note in Channel settings, then play the key's root.")
        rk, rmin = me.relative_key(root, True)
        lines += ["", "KEY COMPATIBILITY",
                  f"  {me.NOTES[root]} minor = {me.camelot(root, True)}   relative major: {me.NOTES[rk]} ({me.camelot(rk, False)})",
                  f"  {me.NOTES[root]} major = {me.camelot(root, False)}   relative minor: {me.NOTES[(root-3)%12]} ({me.camelot((root-3)%12, True)})",
                  "  Mixes well with +/-1 on the Camelot wheel, or same number A<->B."]
        self._set_text(self.tools_box, "\n".join(lines))

    # ---------------------------------------------------------- Session
    def _tab_session(self, f):
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x", pady=(10, 4))
        self._label(row, "Project").pack(side="left")
        self.proj_var = tk.StringVar(value=f"Beat {datetime.now():%b %d}")
        project = tk.Entry(row, textvariable=self.proj_var, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                           highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        project.pack(side="left", fill="x", expand=True, padx=6)
        for event in ("<Return>", "<FocusOut>"):
            project.bind(event, lambda _: self._switch_notes())
        ttk.Button(row, text="Notes folder", command=lambda: open_folder(NOTES_DIR)).pack(side="right")

        self._label(f, "Session notes (auto-saved)", bold=True).pack(fill="x", pady=(6, 2))
        self.notes_box = self._text(f, height=7)
        self.notes_box.configure(state="disabled")
        self.notes_box.pack(fill="x")
        self.notes_status = self._label(f, "", color=MUTED, wrap=True)
        self.notes_status.pack(fill="x")
        self._active_notes_path = None
        self._active_notes_text = ""
        self._switch_notes()

        ib = tk.Frame(f, bg=BG)
        ib.pack(fill="x", pady=8)
        ttk.Button(ib, text="Beat block? Give me an idea", style="Accent.TButton", command=self._idea).pack(side="left")
        self.idea_lbl = tk.Label(f, text="", fg=ACCENT, bg=PANEL, wraplength=420, justify="left", padx=8, pady=8,
                                 font=(UI_FONT, fs(9)))
        self.idea_lbl.pack(fill="x")

        self._label(f, "Mix checklist", bold=True).pack(fill="x", pady=(10, 2))
        self.check_vars = []
        for item in me.MIX_CHECKLIST:
            v = tk.BooleanVar()
            ttk.Checkbutton(f, text=item, variable=v).pack(anchor="w")
            self.check_vars.append(v)

    def _notes_path(self):
        safe = "".join(ch for ch in self.proj_var.get() if ch.isalnum() or ch in " -_").strip() or "Session"
        return os.path.join(NOTES_DIR, safe + ".md")

    def _switch_notes(self):
        path = self._notes_path()
        if path == self._active_notes_path or not self._save_notes():
            return
        try:
            text = Path(path).read_text(encoding="utf-8")
        except FileNotFoundError:
            text = ""
        except (OSError, UnicodeError) as exc:
            self.notes_status.configure(text=f"Could not open {os.path.basename(path)}. {exc}")
            return
        self._set_text(self.notes_box, text)
        self._active_notes_path = path
        self._active_notes_text = text
        self.notes_status.configure(text="")

    def _save_notes(self):
        path = self._active_notes_path
        if path is None:
            return True
        text = self.notes_box.get("1.0", "end-1c")
        if text == self._active_notes_text:
            return True
        try:
            replace_text(path, text)
        except OSError as exc:
            self.notes_status.configure(text=f"Could not save {os.path.basename(path)}. {exc}")
            return False
        self._active_notes_text = text
        self.notes_status.configure(text="")
        return True

    def _autosave_notes(self):
        self._save_notes()
        self.after(30000, self._autosave_notes)

    def _idea(self):
        self.idea_lbl.configure(text=random.choice(me.CREATIVE_PROMPTS))

    # ---------------------------------------------------------- Assistant (command console)
    def _tab_assistant(self, f):
        transcript = tk.Frame(f, bg=BG)
        transcript.pack(fill="both", expand=True, pady=(10, 8))
        self.console = self._text(transcript, height=20, mono=True)
        scroll = ttk.Scrollbar(transcript, orient="vertical", command=self.console.yview)
        self.console.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.console.pack(side="left", fill="both", expand=True)
        self.console.tag_configure("cmd", foreground=ACCENT, font=("Consolas", fs(9), "bold"))
        self.console.tag_configure("muted", foreground=MUTED)
        self.console.tag_configure("link", foreground="#7cc4ff", underline=True)
        self.console.tag_bind("link", "<Button-1>", self._open_link)
        self.console.tag_bind("link", "<Enter>", lambda e: self.console.configure(cursor="hand2"))
        self.console.tag_bind("link", "<Leave>", lambda e: self.console.configure(cursor=""))
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x")
        for c in ["/beat", "/808", "/chords", "/drums", "/idea", "/help"]:
            ttk.Button(row, text=c, style="Small.TButton", command=lambda c=c: self.run_command(c)).pack(side="left", padx=(0, 3))
        self._links = {}
        self._link_serial = 0
        errs = cmds.load_plugins(self._state())
        self._out("FL Companion ready. Type /help for every command, or just ask a question.", "muted")
        if errs:
            self._out("Plugin errors: " + "; ".join(errs), "muted")

    def _state(self):
        st = {"key": self.key_var.get(), "bpm": self._bpm(), "export_dir": EXPORT_DIR,
              "genre": getattr(self, "genre_var", None) and self.genre_var.get() or self.s["genre"],
              "mood": getattr(self, "mood_var", None) and self.mood_var.get() or self.s["mood"]}
        if self.prog:
            st["chords"] = " ".join(self.prog["names"]) + f" ({self.prog['scale']})"
        return st

    def _out(self, text, tag=None):
        """Append to the console (main thread only)."""
        self.console.configure(state="normal")
        self.console.insert("end", text + "\n", tag or ())
        self._finish_console_line()

    def _out_path(self, label, path):
        self._link_serial += 1
        tag = f"link{self._link_serial}"
        self._links[tag] = path
        self.console.insert("end", label, ("link", tag))
        self.console.insert("end", "\n")
        self._finish_console_line()

    def _finish_console_line(self):
        # Trim in batches so most appends never walk link tags.
        lines = int(self.console.index("end-1c").split(".")[0]) - 1
        if lines > 2200:
            self.console.delete("1.0", f"{lines - 2000 + 1}.0")
            for tag in tuple(self._links):
                if not self.console.tag_ranges(tag):
                    self.console.tag_delete(tag)
                    del self._links[tag]
        self.console.see("end")

    def _open_link(self, e):
        idx = self.console.index(f"@{e.x},{e.y}")
        for tag in self.console.tag_names(idx):
            if tag in self._links:
                p = self._links[tag]
                open_folder(p if os.path.isdir(p) else os.path.dirname(p))

    def _bg(self, work, done):
        """Run work() on a thread, then done(result) on the UI thread."""
        def runner():
            try:
                res = work()
            except Exception as e:  # show errors instead of crashing
                res = e
            self._q.put(lambda: done(res))
        threading.Thread(target=runner, daemon=True).start()

    def _progress(self, msg):
        self._q.put(lambda: self._say(msg))

    def _poll_q(self):
        """Worker threads never touch Tk directly; they queue callbacks that run here."""
        busy = False
        try:
            for _ in range(64):
                fn = self._q.get_nowait()
                busy = True
                try:
                    fn()
                except Exception as e:
                    self._say(f"Error: {e}")
                if self._closing:
                    return
        except queue.Empty:
            pass
        self.after(40 if busy or threading.active_count() > 1 else 200, self._poll_q)

    def _submit_cmd(self):
        text = self.cmd_var.get().strip()
        if not text:
            return
        self.cmd_hist.append(text)
        self.hist_i = len(self.cmd_hist)
        self.cmd_var.set("")
        self.run_command(text)

    def _history(self, d):
        if not self.cmd_hist:
            return
        self.hist_i = max(0, min(len(self.cmd_hist), self.hist_i + d))
        self.cmd_var.set(self.cmd_hist[self.hist_i] if self.hist_i < len(self.cmd_hist) else "")
        self.cmd_entry.icursor("end")

    def _complete_cmd(self, e):
        cur = self.cmd_var.get()
        if not cur.startswith("/") or " " in cur:
            return None
        matches = [n for n in cmds.all_command_names() if n.startswith(cur)]
        if not matches:
            return None
        if len(matches) == 1:
            self.cmd_var.set(matches[0] + " ")
        elif matches:
            self.hint.configure(text="  ".join(matches[:14]))
        self.cmd_entry.icursor("end")
        return "break"

    def run_command(self, text):
        self.nb.select(self.tabs["Assistant"])
        self._out(f"\n> {text}", "cmd")
        if not text.startswith("/"):
            return self._ask_anything(text)
        name, _, args = text[1:].partition(" ")
        name, args = name.lower(), args.strip()
        st = self._state()
        try:
            p = cmds.parse_common(args, st) if name in {"beat", "pack", "chords", "drums", "arrange", "key", "bpm", "genre"} else {}
            if name == "help":
                self._out(cmds.help_text())
            elif name == "beat":
                genre = p.get("genre", st["genre"])
                key = p.get("key", st["key"])
                bpm = p.get("bpm", me.GENRES[genre][0])
                self.key_var.set(key)
                self.bpm_var.set(bpm)
                self.genre_var.set(genre)
                self._out(f"Building a {genre} beat in {key} at {bpm} BPM... (takes a few seconds)", "muted")

                def done(res):
                    if isinstance(res, Exception):
                        return self._out(f"Error: {res}")
                    folder, prog, plan = res
                    self.prog = prog
                    prev = os.path.join(folder, "0 Beat preview.wav")
                    if os.path.exists(prev) and winsound:
                        winsound.PlaySound(prev, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self.chord_big.configure(text="  ".join(prog["names"]))
                    self.chord_roman.configure(text=" - ".join(prog["romans"]) + f"   ({prog['scale']})")
                    self._out(plan)
                    self._out_path(f"Open beat folder: {folder}", folder)
                    self._say("Beat kit ready - drag the files into FL.")
                self._bg(lambda: cmds.build_beat(st, genre, key, bpm, self._progress), done)
            elif name == "pack":
                key = p.get("key", st["key"])
                self._out(f"Making a sample pack in {key} (about 30 sounds)...", "muted")
                self._bg(lambda: cmds.build_pack(st, key, 2, self._progress),
                         lambda r: self._out(f"Error: {r}") if isinstance(r, Exception) else
                         (self._out_path(f"Open pack: {r}", r), self._say("Sample pack ready.")))
            elif name in cmds.SOUND_CMDS:
                kind = cmds.SOUND_CMDS[name]

                def done(res):
                    if isinstance(res, Exception):
                        return self._out(f"Error: {res}")
                    path, buf = res
                    self._out_path(f"Made {os.path.basename(path)}  (click to open folder)", path)
                    self._play_buf(buf)
                self._bg(lambda: cmds.make_sound(st, kind, args), done)
            elif name == "chords":
                if "mood" in p:
                    self.mood_var.set(p["mood"])
                if "key" in p:
                    self.key_var.set(p["key"])
                self._gen_chords()
                self._out(f"{'  '.join(self.prog['names'])}\n{' - '.join(self.prog['romans'])}  ({self.prog['scale']})")
                path = self._export(self._chord_events()[0], "Chords", f"{self.key_var.get()} {' '.join(self.prog['names'])}")
                self._out_path(f"Saved {os.path.basename(path)}", path)
            elif name == "melody":
                self._gen_melody()
                path = self._export(me.melody_to_midi(self.melody, self._bpm()), "Melody", self.key_var.get())
                self._out(" ".join(me.note_name(n) for _, _, n in self.melody[:32]))
                self._out_path(f"Saved {os.path.basename(path)}", path)
            elif name == "drums":
                if "genre" in p:
                    self.genre_var.set(p["genre"])
                    self.bpm_var.set(me.GENRES[p["genre"]][0])
                self._gen_drums()
                rows = [f"{r[:6]:<7}" + "".join("x" if v == 1 else (str(v) if v else ".") for v in self.grid_data[r][:16])
                        for r in me.DRUM_ROWS]
                self._out("\n".join(rows))
                path = self._export(me.drums_to_midi(self.grid_data, self._bpm(), self.swing.get()), "Drums",
                                    self.genre_var.get())
                self._out_path(f"Saved {os.path.basename(path)} (edit it in the Drums tab)", path)
            elif name == "arp":
                if not self.prog:
                    self._gen_chords()
                modes = {"up": "Up", "down": "Down", "bounce": "Bounce", "random": "Random", "stabs": "Chord stabs"}
                mode = next((modes[w] for w in args.lower().split() if w in modes), "Up")
                rate = 0.5 if "1/8" in args else 0.25
                m = me.arpeggiate(self.prog["voicings"], self._bpm(), mode, rate, int(self.bpc_var.get()), 2)
                path = self._export(m, "Arp", f"{mode} {self.key_var.get()}")
                self._out(f"{mode} arp at {'1/8' if rate == 0.5 else '1/16'} over {'  '.join(self.prog['names'])}")
                self._out_path(f"Saved {os.path.basename(path)}", path)
            elif name == "render":
                if not self.prog:
                    self._gen_chords()
                if not self.grid_data:
                    self._gen_drums()
                self._out("Rendering a preview of your current idea...", "muted")

                def done(res):
                    if isinstance(res, Exception):
                        return self._out(f"Error: {res}")
                    self._out_path(f"Preview: {os.path.basename(res)}  (click to open folder)", res)
                    if winsound:
                        winsound.PlaySound(res, winsound.SND_FILENAME | winsound.SND_ASYNC)
                    self._say("Preview ready.")
                prog, grid, mel = self.prog, {k: list(v) for k, v in self.grid_data.items()}, list(self.melody or [])
                bpm, bpc = self._bpm(), int(self.bpc_var.get())  # read Tk values here, not on the worker thread
                self._bg(lambda: cmds.render_current(st, prog, grid, mel, bpm, bpc, self._progress), done)
            elif name == "samples":
                import samples as smp
                sub, _, rest = args.partition(" ")
                if sub == "scan" and rest:
                    folder = rest.strip().strip('"')
                    if not os.path.isdir(folder):
                        return self._out(f"Folder not found: {folder}")
                    self._out(f"Indexing {folder} ...", "muted")
                    self._bg(lambda: smp.scan(folder, DATA_DIR, self._progress),
                             lambda r: self._out(f"Error: {r}") if isinstance(r, Exception) else
                             self._out(f"Added {r[0]} samples. Library: {r[1]} total. Try /samples find dark 808"))
                elif sub in ("find", "search") and rest:
                    res, total = smp.search(rest, DATA_DIR)
                    if not total:
                        return self._out("Library is empty - run /samples scan <your samples folder> first.")
                    self._out(f"{len(res)} match(es) in {total} samples:" if res else "No matches.")
                    for f in res:
                        meta = " ".join(x for x in [f.get("key") or "", f"{f['bpm']}bpm" if f.get("bpm") else ""] if x)
                        self._out_path(f"  {os.path.basename(f['path'])}  {meta}", f["path"])
                else:
                    folders, total, counts = smp.stats(DATA_DIR)
                    self._out(f"Sample library: {total} files in {len(folders)} folder(s)\n" +
                              ", ".join(f"{t} {n}" for t, n in counts[:14]) +
                              "\n/samples scan <folder>  ·  /samples find <words>")
            elif name == "analyze":
                import samples as smp
                path = args.strip().strip('"')
                if not path.lower().endswith(".wav") or not os.path.exists(path):
                    return self._out("Usage: /analyze C:\\path\\to\\sample.wav  (WAV files)")
                self._out("Analyzing...", "muted")
                self._bg(lambda: (smp.estimate_bpm(path), smp.estimate_key(path)),
                         lambda r: self._out(f"Error: {r}") if isinstance(r, Exception) else
                         self._out(f"BPM ~ {r[0] or '?'} (could be half/double)   Key ~ {r[1] or '? (install numpy for key)'}"))
            elif name == "idea":
                if args:
                    cmds.save_idea(st, args)
                    self._out("Idea saved. /ideas to see them all.")
                else:
                    self._out(random.choice(me.CREATIVE_PROMPTS) + "\n(Save your own: /idea <text>)")
            elif name == "ideas":
                ideas = cmds.list_ideas(st, args)
                self._out("\n".join(ideas) if ideas else "No ideas saved yet. /idea <text> saves one.")
            elif name == "arrange":
                import fl_help
                self._out(fl_help.arrangement(p.get("genre", st["genre"]), p.get("bpm", st["bpm"])))
            elif name == "fl":
                if not args:
                    return self._out("Usage: /fl <question>, e.g. /fl sidechain")
                ans = cmds.fl_answer(args)
                if ans and ans[1] >= 3:
                    self._out(ans[0])
                else:
                    if ans:
                        self._out(ans[0] + "\n\n(Also asking KaiYou for more...)", "muted")
                    self._ask_anything(f"In FL Studio: {args}", quiet=bool(ans))
            elif name == "shortcuts":
                self._out(cmds.fl_answer("shortcuts hotkeys")[0])
            elif name in ("plugins-free", "freeplugins"):
                self._out(cmds.fl_answer("free plugins vst")[0])
            elif name == "mix":
                self._out("\n".join("[ ] " + c for c in me.MIX_CHECKLIST))
            elif name == "ask":
                self._ask_anything(args)
            elif name == "key":
                if "key" not in p:
                    return self._out("Usage: /key F# minor")
                self.key_var.set(p["key"])
                if p.get("quality") == "major" and "Minor" in self.mood_var.get() + me.MOODS[self.mood_var.get()][0]:
                    self.mood_var.set("Pop / Happy")
                self._refresh_tools()
                self._out(f"Key set to {p['key']}.")
            elif name == "bpm":
                if "bpm" not in p:
                    return self._out("Usage: /bpm 140")
                self.bpm_var.set(p["bpm"])
                self._refresh_tools()
                self._out(f"BPM set to {p['bpm']}.")
            elif name == "genre":
                if "genre" not in p:
                    return self._out("Genres: " + ", ".join(me.GENRES))
                self.genre_var.set(p["genre"])
                self._out(f"Genre set to {p['genre']}.")
            elif name in ("delay", "tune"):
                self._refresh_tools()
                txt = self.tools_box.get("1.0", "end").strip()
                part = txt.split("808 / BASS TUNING")
                self._out(part[0].strip() if name == "delay" else "808 / BASS TUNING" + part[1])
            elif name == "scale":
                scale = args.title() if args.title() in me.SCALES else me.MOODS[self.mood_var.get()][0]
                root = self._key()
                self._out(f"{me.NOTES[root]} {scale}: " + " ".join(me.NOTES[n] for n in me.scale_notes(root, scale)))
                for nm, rn, _ in me.all_diatonic(root, scale, self.sev_var.get()):
                    self._out(f"  {rn:<7}{nm}")
            elif name == "open":
                open_folder(EXPORT_DIR)
            elif name == "plugins":
                errs = cmds.load_plugins(st)
                names = [n for n in cmds.all_command_names() if cmds.plugin_command(n[1:])]
                self._out("Plugin commands: " + (", ".join(names) or "none") +
                          f"\nPlugin folder: {os.path.join(DATA_DIR, 'plugins')}")
                if errs:
                    self._out("Errors: " + "; ".join(errs))
            elif cmds.plugin_command(name):
                meta = cmds.plugin_command(name)
                self._bg(lambda: meta["run"](args, st), lambda r: self._out(str(r)))
            else:
                close = [n for n in cmds.all_command_names() if n[1:].startswith(name[:2])]
                self._out(f"Unknown command /{name}." + (f" Did you mean {', '.join(close[:4])}?" if close else " Try /help."))
        except Exception as e:
            self._out(f"Error: {e}")

    def _ask_anything(self, text, quiet=False):
        if FL_PROFILE_HOME:
            if not quiet:
                local = cmds.fl_answer(text)
                self._out(local[0] if local else "Ask in the KaiYou hub for answers beyond the built-in FL guide.")
            return
        if not quiet:
            local = cmds.fl_answer(text)
            if local and local[1] >= 4:
                self._out(local[0])
                self._out("(From the built-in FL guide. Start KaiYou for smarter answers.)", "muted")
                return
            self._out("Asking KaiYou...", "muted")

        context = cmds.kaiyou_context(self._state())  # read Tk values on the UI thread

        def work():
            return cmds.ask_kaiyou(text, context)

        def done(res):
            if isinstance(res, Exception):
                local = cmds.fl_answer(text)
                self._out(local[0] if local else "KaiYou isn't running (open the KaiYou app first) and nothing in the "
                                                 "FL guide matched. Try /help.")
            else:
                self._out(res)
        self._bg(work, done)

    def _play_buf(self, buf):
        if not winsound:
            return
        def worker():
            path = os.path.join(DATA_DIR, "_preview.wav")
            os.makedirs(DATA_DIR, exist_ok=True)
            with open(path, "wb") as fh:
                fh.write(synth.to_wav_bytes(buf))
            winsound.PlaySound(path, winsound.SND_FILENAME | winsound.SND_ASYNC)
        threading.Thread(target=worker, daemon=True).start()

    # ---------------------------------------------------------- Sounds (sound designer)
    def _tab_sounds(self, f):
        self._label(f, "Design one-shots and save them as WAV. Every Generate is unique.", color=MUTED).pack(fill="x", pady=(10, 4))
        row = tk.Frame(f, bg=BG)
        row.pack(fill="x", pady=4)
        self._label(row, "Sound").pack(side="left")
        self.snd_type = tk.StringVar(value="808")
        ttk.Combobox(row, textvariable=self.snd_type, values=synth.SOUND_TYPES, width=12, state="readonly").pack(side="left", padx=6)
        self._label(row, "Octave").pack(side="left")
        self.snd_oct = tk.StringVar(value="auto")
        ttk.Combobox(row, textvariable=self.snd_oct, values=["auto", "0", "1", "2", "3", "4", "5", "6"], width=5,
                     state="readonly").pack(side="left", padx=6)
        self._label(row, "(note = Key)", color=MUTED, size=8).pack(side="left")

        self.snd_params = {}
        for label, default in [("Decay / length", 0.5), ("Tone / brightness", 0.5), ("Drive / distortion", 0.3),
                               ("Punch / attack", 0.5)]:
            r = tk.Frame(f, bg=BG)
            r.pack(fill="x", pady=2)
            self._label(r, label).pack(side="left")
            v = tk.DoubleVar(value=default)
            ttk.Scale(r, from_=0, to=1, variable=v, length=220).pack(side="right")
            self.snd_params[label.split(" ")[0].lower()] = v

        btns = tk.Frame(f, bg=BG)
        btns.pack(fill="x", pady=8)
        ttk.Button(btns, text="Generate + Preview", style="Accent.TButton", command=self._gen_sound).pack(side="left")
        ttk.Button(btns, text="Replay", command=lambda: self._play_buf(self._last_buf) if getattr(self, "_last_buf", None) else None).pack(side="left", padx=4)
        ttk.Button(btns, text="Save WAV", command=self._save_sound).pack(side="left")
        ttk.Button(btns, text="Sample pack", command=lambda: self.run_command("/pack")).pack(side="right")

        self.wave = tk.Canvas(f, bg=PANEL, height=150, highlightthickness=0)
        self.wave.pack(fill="both", expand=True, pady=6)
        self.wave.bind("<Configure>", lambda e: self._draw_wave(self._last_buf) if hasattr(self, "_last_buf") else None)
        self._label(f, "Tips: 808s come out tuned to your Key - set the sample's root note to the same key in FL.\n"
                       "Drag saved WAVs from Exports\\Sounds into the Channel Rack.", color=MUTED, size=8, wrap=True).pack(fill="x")

    def _gen_sound(self):
        kind = self.snd_type.get()
        note = None
        if kind in synth.TONAL:
            o = self.snd_oct.get()
            octv = synth.DEFAULT_OCTAVE.get(kind, 4) if o == "auto" else int(o)
            note = 12 * (octv + 1) + self._key()
        prm = {k: v.get() for k, v in self.snd_params.items()}
        self._say(f"Designing {kind}...")

        def work():
            return synth.make(kind, note=note, decay=prm["decay"], tone=prm["tone"], drive=prm["drive"],
                              punch=prm["punch"], seed=random.random())

        def done(buf):
            if isinstance(buf, Exception):
                return self._say(f"Error: {buf}")
            self._last_buf, self._last_kind = buf, kind + (f" {me.note_name(note)}" if note else "")
            self._draw_wave(buf)
            self._play_buf(buf)
            self._say(f"{self._last_kind}: {len(buf) / synth.SR:.2f}s. Save WAV to keep it.")
        self._bg(work, done)

    def _draw_wave(self, buf):
        c = self.wave
        c.delete("all")
        w, h = c.winfo_width(), c.winfo_height()
        n = len(buf)
        mid = h / 2
        c.create_line(0, mid, w, mid, fill=BORDER)
        for x in range(min(w, n)):
            start = x * n // w
            stop = max(start + 1, (x + 1) * n // w)
            seg = buf[start:stop]
            hi, lo = max(seg), min(seg)
            c.create_line(x, mid - hi * mid * 0.9, x, mid - lo * mid * 0.9, fill=ACCENT)

    def _save_sound(self):
        if not getattr(self, "_last_buf", None):
            self._gen_sound()
            return
        path = os.path.join(EXPORT_DIR, "Sounds", cmds._safe(f"{self._last_kind} {datetime.now():%H%M%S}.wav"))
        path = write_export(path, synth.to_wav_bytes(self._last_buf))
        self._say(f"Saved {os.path.basename(path)}")
        self._out_path(f"Saved sound {os.path.basename(path)}", path)

    # ---------------------------------------------------------- lifecycle
    def open_settings(self):
        """Appearance and folders. Text size applies after reopening; everything is saved right away."""
        win = tk.Toplevel(self)
        win.title("FL Companion settings")
        win.configure(bg=BG)
        win.transient(self)
        win.resizable(False, False)
        body = tk.Frame(win, bg=BG)
        body.pack(fill="both", padx=16, pady=14)

        def row(r, text):
            tk.Label(body, text=text, fg=MUTED, bg=BG, font=(UI_FONT, fs(9)), anchor="w").grid(row=r, column=0, sticky="w", pady=5)
        row(0, "Text and UI size")
        cur = float(self.s.get("ui_scale") or 1.0)
        scale_var = tk.StringVar(value=min(UI_SCALES, key=lambda x: abs(x[1] - cur))[0])
        scale_box = ttk.Combobox(body, textvariable=scale_var, values=[n for n, _ in UI_SCALES],
                                 state="readonly", width=18)
        scale_box.grid(row=0, column=1, sticky="w", padx=(10, 0))
        row(1, "Accent color")
        accent_var = tk.StringVar(value=self.s.get("accent") or "Orange")
        sw_row = tk.Frame(body, bg=BG)
        sw_row.grid(row=1, column=1, sticky="w", padx=(10, 0))
        ttk.Combobox(sw_row, textvariable=accent_var, values=list(ACCENTS), state="readonly", width=12).pack(side="left")
        swatch = tk.Frame(sw_row, bg=ACCENTS[accent_var.get()][0], width=20, height=20)
        swatch.pack(side="left", padx=6)
        accent_var.trace_add("write", lambda *_: swatch.configure(bg=ACCENTS[accent_var.get()][0]))
        row(2, "Exports folder")
        exp_var = tk.StringVar(value=self.s.get("export_dir") or EXPORT_DIR)
        ef = tk.Frame(body, bg=BG)
        ef.grid(row=2, column=1, sticky="w", padx=(10, 0))
        tk.Entry(ef, textvariable=exp_var, width=34, bg=PANEL, fg=FG, insertbackground=FG, relief="flat",
                 highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT).pack(side="left", ipady=3)

        def browse():
            from tkinter import filedialog
            d = filedialog.askdirectory(parent=win, title="Where should exports go?")
            if d:
                exp_var.set(os.path.normpath(d))
        ttk.Button(ef, text="Browse", style="Small.TButton", command=browse).pack(side="left", padx=4)
        tk.Label(body, text="Text size and accent apply the next time FL Companion opens.", fg=MUTED, bg=BG,
                 font=(UI_FONT, fs(8))).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def save():
            global EXPORT_DIR
            d = exp_var.get().strip()
            if d and not scoped_export_dir(d):
                from tkinter import messagebox
                messagebox.showerror("Exports folder", "Choose a folder inside this FL Companion profile.", parent=win)
                return
            self.s["ui_scale"] = dict(UI_SCALES).get(scale_var.get(), 1.0)
            self.s["accent"] = accent_var.get()
            self.s["export_dir"] = "" if not d or d == os.path.join(DATA_DIR, "Exports") else d
            EXPORT_DIR = d or os.path.join(DATA_DIR, "Exports")
            save_settings(self.s)
            self.status.configure(text=f"Settings saved. Exports go to {EXPORT_DIR}")
            win.destroy()
        btns = tk.Frame(win, bg=BG)
        btns.pack(fill="x", padx=16, pady=(0, 14))
        ok = ttk.Button(btns, text="Save", style="Accent.TButton", command=save)
        cancel = ttk.Button(btns, text="Cancel", command=win.destroy)
        desktop.pack_buttons(ok, cancel)
        win.bind("<Escape>", lambda e: win.destroy())
        scale_box.focus_set()
        return win

    def _toggle_top(self):
        self.attributes("-topmost", self.on_top_var.get())

    def _tick(self):
        el = int(time.time() - self.session_start)
        h, rem = divmod(el, 3600)
        self.timer_lbl.configure(text=(f"{h}:" if h else "") + f"{rem // 60:02d}:{rem % 60:02d}")
        self.after(1000, self._tick)

    def _close(self):
        if not self._save_notes():
            return
        self.s.update(key=self.key_var.get(), mood=self.mood_var.get(), bpm=self._bpm(), on_top=self.on_top_var.get(),
                      genre=self.genre_var.get(), bars_per_chord=int(self.bpc_var.get()),
                      chord_rhythm=self.crh_var.get(), sevenths=self.sev_var.get())
        if not self.embedded:
            self._remember_placement()
            self.s["geometry"] = self._normal_geometry
        try:
            save_settings(self.s)
        except OSError as exc:
            self._say(f"Could not save settings. {exc}")
            return
        self._closing = True
        try:
            stop_audio()
        except RuntimeError:
            pass
        self.destroy()


if __name__ == "__main__":
    Companion().mainloop()
