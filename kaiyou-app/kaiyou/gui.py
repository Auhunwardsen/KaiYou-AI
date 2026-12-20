"""KaiYou desktop window: a native tkinter/ttk GUI (stdlib only, no web UI).

    from kaiyou.gui import KaiYouWindow
    KaiYouWindow(service).run()

`service` is the in-process facade (kaiyou/service.py, KaiYouService):
status, commands, conversations, conversation, delete_conversation, chat (iterator of
events), stop, feedback, items, add_item, update_item, delete_item, settings,
update_settings, import_file, optional alerts/dismiss_alert, and an `on_focus`
attribute we set.

Threading rules: Tk is only touched on the main thread. Chat streams on its own
thread; other service calls run on one worker thread. Both post into self.q,
which the main thread drains with root.after() (30 ms while busy, 250 ms idle).

Windows-only extras (each guarded and optional; failure just turns them off):
* Ctrl+Alt+N global hotkey (RegisterHotKey + its own GetMessageW loop thread).
* Drag & drop of files onto the window (DragAcceptFiles + WM_DROPFILES through a
  subclassed wndproc). This part can't run on Linux and is untested there.
* Timer beeps through winsound, and the window flashes when a timer ends.
"""
from __future__ import annotations

import os
import queue
import re
import sys
import threading
import time
import traceback
import webbrowser

import tkinter as tk
import tkinter.font as tkfont
from tkinter import filedialog, ttk

from kaiyou import theme, uikit, winplace

IS_WIN = sys.platform == "win32"

# ---- palette: values live in kaiyou/theme.py; apply_theme() copies the chosen theme in before widgets are built
_P = theme.palette("dark")
BG, PANEL, PANEL2, HOVER, BORDER = _P["BG"], _P["PANEL"], _P["PANEL2"], _P["HOVER"], _P["BORDER"]
TEXT, SOFT, MUTED = _P["TEXT"], _P["SOFT"], _P["MUTED"]
ACCENT, ACCENT_HI, ACCENT_BG, ON_ACCENT = _P["ACCENT"], _P["ACCENT_HI"], _P["ACCENT_BG"], _P["ON_ACCENT"]
CODEBG, CODEHDR, ICBG, CODE_FG, IC_FG = _P["CODEBG"], _P["CODEHDR"], _P["ICBG"], _P["CODE_FG"], _P["IC_FG"]
GOOD, BAD, LINK = _P["GOOD"], _P["BAD"], _P["LINK"]
SCROLL, SCROLL_HI, LITE_FG = _P["SCROLL"], _P["SCROLL_HI"], _P["LITE_FG"]
DANGER_BG, DANGER_FG, DANGER_HI = _P["DANGER_BG"], _P["DANGER_FG"], _P["DANGER_HI"]
THEME_MODE = "dark"  # "dark" or "light": what is actually in use
SP = theme.SPACE      # spacing scale: xs 4, sm 8, md 12, lg 16, xl 24

# Accent choices (Settings -> Appearance): see kaiyou/theme.py
ACCENTS = theme.ACCENTS
UI_SCALES = [("Small (90%)", 0.9), ("Normal (100%)", 1.0), ("Large (115%)", 1.15), ("Larger (130%)", 1.3),
             ("Largest (150%)", 1.5)]
UI_SCALE = 1.0


def apply_theme(gui_cfg: dict | None):
    """Set the colors (theme: system, dark or light, plus accent) and UI scale from saved settings. Call before
    building any widgets."""
    global UI_SCALE, THEME_MODE
    gui_cfg = gui_cfg or {}
    choice = str(gui_cfg.get("theme") or "dark").lower()
    THEME_MODE = theme.resolve_mode(choice, theme.system_prefers_dark() if choice == "system" else None)
    globals().update(theme.palette(THEME_MODE, gui_cfg.get("accent") or "Orange"))
    try:
        UI_SCALE = min(1.6, max(0.8, float(gui_cfg.get("ui_scale") or 1.0)))
    except (TypeError, ValueError):
        UI_SCALE = 1.0
    FlatButton.KINDS = FlatButton.make_kinds()


KINDS = [("memory", "Memory"), ("idea", "Ideas"), ("note", "Notes"), ("todo", "Todos")]
QUICK = ["/pc", "/optimize", "/image", "/ideas", "/todos", "/unload", "/help"]
QUICK_ACCENT = {"/optimize"}  # "optimization and cleanup" is the user's standing rule
LOCAL_COMMANDS = [{"cmd": "/timer", "usage": "/timer 10m [label] | list | cancel",
                   "desc": "Countdown timer (runs in this window)", "group": "Tools"},
                  {"cmd": "/editor", "usage": "/editor [file]",
                   "desc": "Editor window: trim, compress, export presets, GIF, audio and photo edits with previews", "group": "Media"},
                  {"cmd": "/skinstudio", "usage": "/skinstudio [image]",
                   "desc": "CS2 Skin Studio window: design original weapon finishes and export Workshop-ready TGAs", "group": "Media"},
                  {"cmd": "/center", "usage": "/center", "desc": "Live Command Center", "group": "Self"},
                  {"cmd": "/dashboard", "usage": "/dashboard",
                   "desc": "Learning Dashboard: see what KaiYou is learning, focus it on a topic for a set time",
                   "group": "Self"},
                  {"cmd": "/tree", "usage": "/tree",
                   "desc": "World Tree: the animated picture of KaiYou growing", "group": "Self"},
                  {"cmd": "/studio", "usage": "/studio",
                   "desc": "Studio tab: the tools KaiYou can drive, the slices it leased, its plans and recipes",
                   "group": "Self"},
                  {"cmd": "/panel", "usage": "/panel", "desc": "Show or hide the details panel", "group": "Tools"}]
# Order of command groups in the "/" palette (matches what the command modules actually produce).
GROUP_ORDER = ["Chat", "Daily", "Memory", "Ideas & Notes", "Knowledge", "Research", "Music", "Media", "Files",
               "PC", "Safety", "Power tools", "Labs", "Games", "Study", "Self", "Tools", "AI Model", "Plugins"]


def _pick(fams, prefs, default):
    low = {f.lower(): f for f in fams}
    for p in prefs:
        if p.lower() in low:
            return low[p.lower()]
    return default


# --------------------------------------------------------------------------- #
# Markdown -> (text, tags, extra) segments
# --------------------------------------------------------------------------- #
FENCE = re.compile(r"^\s*(```|~~~)\s*([\w+#.\-]*)\s*$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
INLINE = re.compile(
    r"(?P<code>`[^`\n]+`)"
    r"|(?P<bi>\*\*\*[^*\n]+?\*\*\*)"
    r"|(?P<b>\*\*[^*\n]+?\*\*|__[^_\n]+?__)"
    r"|(?P<s>~~[^~\n]+?~~)"
    r"|(?P<link>\[[^\]\n]+\]\((?:https?://|mailto:)[^)\s]+\))"
    r"|(?P<url>https?://[^\s<>()\[\]`]+[^\s<>()\[\]`.,;:!?'\"])"
    r"|(?P<i>(?<![\w*])\*(?!\s)[^*\n]+?\*(?![\w*])|(?<!\w)_(?!\s)[^_\n]+?_(?!\w))")
CMD_RE = re.compile(r"^/[a-z][\w-]*(\s.*)?$")


def md_inline(text: str, base: tuple = ()) -> list:
    """Inline markdown -> [(text, tags, extra)] where extra is None or (kind, value)."""
    out, pos = [], 0
    for m in INLINE.finditer(text):
        if m.start() > pos:
            out.append((text[pos:m.start()], base, None))
        k, s = m.lastgroup, m.group(0)
        if k == "code":
            inner = s[1:-1]
            if CMD_RE.match(inner):  # clicking a `/command` puts it in the input box (never auto-runs)
                out.append((inner, base + ("ic", "cmd"), ("cmd", inner)))
            else:
                out.append((inner, base + ("ic",), None))
        elif k == "bi":
            out.append((s[3:-3], base + ("bi",), None))
        elif k == "b":
            out.append((s[2:-2], base + ("b",), None))
        elif k == "s":
            out.append((s[2:-2], base + ("strike",), None))
        elif k == "i":
            out.append((s[1:-1], base + ("i",), None))
        elif k == "link":
            label, url = re.match(r"\[([^\]]+)\]\(([^)]+)\)", s).groups()
            out.append((label, base + ("link",), ("url", url)))
        elif k == "url":
            out.append((s, base + ("link",), ("url", s)))
        pos = m.end()
    if pos < len(text):
        out.append((text[pos:], base, None))
    return out


def _plain(s: str) -> str:
    s = re.sub(r"\*\*\*|\*\*|__|~~|`", "", s)
    s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return s.strip()


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def render_md(raw: str, width_chars: int = 100, base: tuple = ("body",)) -> list:
    """Markdown -> list of (text, tags, extra). Works on partial (streaming) text."""
    out: list = []
    add = out.append
    lines = raw.replace("\r\n", "\n").split("\n")
    i, n, blank = 0, len(lines), False
    while i < n:
        ln = lines[i]
        fm = FENCE.match(ln)
        if fm:
            j, code = i + 1, []
            while j < n and not FENCE.match(lines[j]):
                code.append(lines[j])
                j += 1
            body = "\n".join(code)
            add((f" {fm.group(2) or 'code'}   ", base + ("codehdr",), None))
            add(("⧉ copy", base + ("codehdr", "copy"), ("copy", body)))
            add(("\n", base + ("codehdr",), None))
            for c in code or [""]:
                add((" " + c + "\n", base + ("code",), None))
            add(("\n", base + ("gap",), None))
            i, blank = j + 1, True
            continue
        if ln.lstrip().startswith("|") and i + 1 < n and TABLE_SEP.match(lines[i + 1]):
            rows = [_cells(ln)]
            j = i + 2
            while j < n and lines[j].lstrip().startswith("|"):
                rows.append(_cells(lines[j]))
                j += 1
            _render_table(rows, width_chars, base, add)
            i, blank = j, True
            continue
        if not ln.strip():
            if not blank and out:
                add(("\n", base + ("gap",), None))
            blank = True
            i += 1
            continue
        blank = False
        hm = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if hm:
            tag = "h%d" % min(3, len(hm.group(1)))
            add((_plain(hm.group(2)) + "\n", base + (tag,), None))
            i += 1
            continue
        if re.match(r"^\s*([-*_])\s*(\1\s*){2,}$", ln):
            add(("─" * max(8, min(48, width_chars)) + "\n", base + ("hr",), None))
            i += 1
            continue
        lm = re.match(r"^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$", ln)
        if lm:
            lvl = min(2, len(lm.group(1).replace("\t", "  ")) // 2)
            mk = lm.group(2)
            marker = ("•", "◦", "▪")[lvl] if not mk[0].isdigit() else mk
            tags = base + ("li%d" % lvl,)
            add((marker + " ", tags + ("limark",), None))
            out.extend(md_inline(lm.group(3), tags))
            add(("\n", tags, None))
            i += 1
            continue
        qm = re.match(r"^\s*>\s?(.*)$", ln)
        if qm:
            out.extend(md_inline(qm.group(1), base + ("quote",)))
            add(("\n", base + ("quote",), None))
            i += 1
            continue
        out.extend(md_inline(ln, base + ("p",)))
        add(("\n", base + ("p",), None))
        i += 1
    return out


_NUM_CELL = re.compile(r"[\d.,:%\s/]+\s*(B|KB|MB|GB|TB|ms|W|°C|MiB|s|%)?")


def _render_table(rows, width_chars, base, add):
    rows = [[_plain(c) for c in r] for r in rows]
    ncol = max(len(r) for r in rows)
    rows = [r + [""] * (ncol - len(r)) for r in rows]
    head, body = rows[0], rows[1:]
    has_head = any(h for h in head)
    src = rows if has_head else (body or rows)
    widths = [max(len(r[c]) for r in src) for c in range(ncol)]
    total = sum(widths) + 3 * (ncol - 1)
    if total <= width_chars:
        if has_head:
            add((" " + "   ".join(h.ljust(w) for h, w in zip(head, widths)).rstrip() + "\n", base + ("table", "thead"), None))
            add((" " + "─" * total + "\n", base + ("table", "tline"), None))
        for r in body:
            cells = [c.rjust(w) if c and _NUM_CELL.fullmatch(c) else c.ljust(w) for c, w in zip(r, widths)]
            add((" " + "   ".join(cells).rstrip() + "\n", base + ("table",), None))
    else:  # too wide for the window: one small card per row
        for r in body:
            if has_head:
                add(("▸ " + (r[0] or "—") + "\n", base + ("li0", "b"), None))
                for h, c in zip(head[1:], r[1:]):
                    if c:
                        add((f"{h}: " if h else "", base + ("li1", "dim"), None))
                        add((c + "\n", base + ("li1",), None))
            else:
                first, rest = r[0], [x for x in r[1:] if x]
                add((first + (": " if rest else ""), base + ("li0", "b"), None))
                add((" · ".join(rest) + "\n", base + ("li0",), None))
    add(("\n", base + ("gap",), None))


# --------------------------------------------------------------------------- #
# Small widgets
# --------------------------------------------------------------------------- #
class FlatButton(tk.Button):
    """A flat, themeable, keyboard-accessible button, optionally with one of KaiYou's line icons."""

    @staticmethod
    def make_kinds():
        return {"ghost": (PANEL, TEXT, HOVER), "accent": (ACCENT, ON_ACCENT, ACCENT_HI),
                "chip": (PANEL, SOFT, HOVER), "chipon": (ACCENT_BG, ACCENT_HI, HOVER),
                "bare": (BG, SOFT, PANEL if THEME_MODE == "dark" else HOVER), "rail": (PANEL2, SOFT, HOVER),
                "danger": (DANGER_BG, DANGER_FG, DANGER_HI),
                "tab": (PANEL, SOFT, HOVER), "tabon": (ACCENT_BG, ACCENT_HI, HOVER)}
    KINDS: dict = {}

    def __init__(self, master, text, command=None, kind="ghost", font=None, padx=10, pady=4, icon=None,
                 icon_px=None, **kw):
        self.kind = kind
        self.icon_name, self.icon_px = icon, icon_px
        bg, fg, hover = self.KINDS[kind]
        compound = kw.pop("compound", "left")
        super().__init__(master, text=text, bg=bg, fg=fg, font=font, padx=padx, pady=pady,
                         cursor="hand2", takefocus=1, highlightthickness=2, highlightbackground=bg,
                         highlightcolor=ACCENT, compound=compound, command=command, bd=0,
                         relief="flat", overrelief="flat", activebackground=hover, activeforeground=fg, **kw)
        self._paint(bg)
        self.bind("<Enter>", lambda e: self._paint(self.KINDS[self.kind][2]))
        self.bind("<Leave>", lambda e: self._paint(self.KINDS[self.kind][0]))
        self.bind("<Return>", lambda e: (self.invoke(), "break")[1])

    def _paint(self, bg):
        self.configure(bg=bg)
        if self.icon_name:
            from kaiyou import icons
            img = icons.icon(self, self.icon_name, self.icon_px or icons.size(20), self.KINDS[self.kind][1], bg)
            if img is not None:
                self.configure(image=img)
                self._img = img
                if self.cget("text"):
                    self.configure(text=" " + self.cget("text").strip())

    def set_icon(self, name):
        self.icon_name = name
        self._paint(self.cget("bg"))

    def set_kind(self, kind):
        self.kind = kind
        bg, fg, hover = self.KINDS[kind]
        self.configure(fg=fg, highlightbackground=bg, activebackground=hover, activeforeground=fg)
        self._paint(bg)


FlatButton.KINDS = FlatButton.make_kinds()


class PEntry(tk.Entry):
    """Entry with a placeholder."""

    def __init__(self, master, placeholder="", font=None, bg=None, **kw):
        bg = bg or PANEL2
        super().__init__(master, font=font, bg=bg, fg=TEXT, insertbackground=TEXT, relief="flat",
                         highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT,
                         disabledbackground=bg, **kw)
        self.ph = placeholder
        self._ph_on = False
        self.bind("<FocusIn>", self._in, add="+")
        self.bind("<FocusOut>", self._out, add="+")
        self._out()

    def _in(self, _e=None):
        if self._ph_on:
            self.delete(0, "end")
            self.configure(fg=TEXT)
            self._ph_on = False

    def _out(self, _e=None):
        if not self.get() and self.ph:
            self.insert(0, self.ph)
            self.configure(fg=MUTED)
            self._ph_on = True

    def value(self) -> str:
        return "" if self._ph_on else self.get()

    def set_value(self, v: str):
        self._in()
        self.delete(0, "end")
        self.insert(0, v)
        if self.focus_get() is not self:
            self._out()

    def clear(self):
        self.set_value("")


def _dialog(parent, title):
    top = tk.Toplevel(parent)
    top.withdraw()
    top.title(title)
    top.configure(bg=PANEL, padx=16, pady=14)
    top.transient(parent.winfo_toplevel())
    top.resizable(True, False)
    return top


def _center(top, parent):
    top.update_idletasks()
    p = parent.winfo_toplevel()
    x = p.winfo_rootx() + (p.winfo_width() - top.winfo_reqwidth()) // 2
    y = p.winfo_rooty() + max(30, (p.winfo_height() - top.winfo_reqheight()) // 3)
    top.geometry(f"+{max(0, x)}+{max(0, y)}")
    top.deiconify()
    try:
        from kaiyou import winstyle
        winstyle.apply(top, PANEL, BORDER, TEXT, dark=THEME_MODE == "dark")
    except Exception:
        pass


def ask_text(parent, title, prompt, initial="", multiline=False, font=None):
    """Small dark modal prompt. Returns the text, or None when cancelled."""
    top = _dialog(parent, title)
    res = {"v": None}
    tk.Label(top, text=prompt, bg=PANEL, fg=SOFT, font=font, anchor="w", justify="left").pack(fill="x", pady=(0, 6))
    if multiline:
        w = tk.Text(top, height=6, width=52, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat", wrap="word",
                    font=font, highlightthickness=1, highlightbackground=BORDER, highlightcolor=ACCENT)
        w.insert("1.0", initial)

        def get():
            return w.get("1.0", "end-1c")
    else:
        w = PEntry(top, font=font, width=52)
        w.set_value(initial)

        def get():
            return w.value()
    w.pack(fill="both", expand=True)
    row = tk.Frame(top, bg=PANEL)
    row.pack(fill="x", pady=(10, 0))

    def ok(_e=None):
        res["v"] = get()
        top.destroy()
        return "break"
    uikit.pack_buttons(FlatButton(row, "Save", ok, "accent", font=font),
                       FlatButton(row, "Cancel", top.destroy, "ghost", font=font))
    if multiline:
        uikit.accel(w, "Return", ok)
    else:
        w.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())
    _center(top, parent)
    w.focus_set()
    if not multiline:
        w.select_range(0, "end")
    try:
        top.grab_set()
    except tk.TclError:
        pass
    parent.wait_window(top)
    return res["v"]


def ask_yes(parent, title, message, font=None, yes="Delete") -> bool:
    top = _dialog(parent, title)
    res = {"v": False}
    tk.Label(top, text=message, bg=PANEL, fg=TEXT, font=font, wraplength=360, justify="left").pack(fill="x")
    row = tk.Frame(top, bg=PANEL)
    row.pack(fill="x", pady=(12, 0))

    def ok(_e=None):
        res["v"] = True
        top.destroy()
    uikit.pack_buttons(FlatButton(row, yes, ok, "danger", font=font),
                       FlatButton(row, "Cancel", top.destroy, "ghost", font=font))
    top.bind("<Return>", ok)
    top.bind("<Escape>", lambda e: top.destroy())
    _center(top, parent)
    top.focus_set()
    try:
        top.grab_set()
    except tk.TclError:
        pass
    parent.wait_window(top)
    return res["v"]


# --------------------------------------------------------------------------- #
# Transcript (read-only tk.Text with markdown tags)
# --------------------------------------------------------------------------- #
class Msg:
    _n = 0

    def __init__(self, role, raw="", mid=None, rating=0):
        Msg._n += 1
        self.n = Msg._n
        self.role, self.raw, self.mid, self.rating = role, raw, mid, rating or 0
        self.mark = f"m{self.n}"
        self.tags: list[str] = []
        self.dirty = False
        self.error = ""


class Transcript:
    MAXW = 860  # text column width on wide windows (centered)

    def __init__(self, win, master):
        self.win = win
        f = win.fonts
        self.t = tk.Text(master, wrap="word", bg=BG, fg=TEXT, bd=0, highlightthickness=0, padx=0, pady=10,
                         font=f["body"], cursor="arrow", insertwidth=0, takefocus=0, undo=False,
                         selectbackground=ACCENT_BG, selectforeground=TEXT, inactiveselectbackground=ACCENT_BG,
                         spacing2=3, exportselection=True)
        self.sb = ttk.Scrollbar(master, orient="vertical", command=self.t.yview, style="KaiYou.Vertical.TScrollbar")
        self.t.configure(yscrollcommand=self.sb.set, state="disabled")
        self.side = 18
        self.click: dict = {}
        self._uid = 0
        self.welcome_frame = None
        self.welcome_cards = []
        self.welcome_width = 0
        self.margins: dict[str, tuple[int, int]] = {}
        T = self._tag
        # creation order = priority (later wins for options that conflict)
        T("body", 0, 0, spacing1=1, spacing3=1)
        T("gap", 0, 0, font=f["tiny"])
        T("p", 0, 0)
        T("user", 0, 0, foreground=SOFT)
        T("role_user", 0, 0, foreground=MUTED, font=f["small_b"], spacing1=16, spacing3=3)
        T("role_kaiyou", 0, 0, foreground=ACCENT, font=f["small_b"], spacing1=16, spacing3=3)
        T("h1", 0, 0, font=f["h1"], spacing1=8, spacing3=4)
        T("h2", 0, 0, font=f["h2"], spacing1=8, spacing3=3)
        T("h3", 0, 0, font=f["h3"], spacing1=6, spacing3=2)
        T("li0", 6, 22)
        T("li1", 26, 42)
        T("li2", 46, 62)
        T("quote", 10, 10, foreground=MUTED, font=f["italic"])
        T("hr", 0, 0, foreground=BORDER)
        T("codehdr", 0, 0, background=CODEHDR, foreground=MUTED, font=f["small"], spacing1=4, lmargincolor=BG, rmargincolor=BG)
        T("code", 0, 0, background=CODEBG, font=f["mono"], foreground=CODE_FG, wrap="char", spacing2=1, lmargincolor=BG, rmargincolor=BG)
        T("table", 0, 0, font=f["mono"], wrap="none", spacing1=0, spacing3=0, spacing2=0)
        T("thead", 0, 0, font=f["mono_b"], foreground=TEXT)
        T("tline", 0, 0, foreground=BORDER)
        T("sys", 0, 0, foreground=MUTED, font=f["small_i"], spacing1=8)
        T("alert", 0, 0, foreground=ACCENT_HI, font=f["small"], spacing1=6)
        T("err", 0, 0, foreground=BAD)
        T("act", 0, 0, foreground=MUTED, font=f["small"], spacing1=2, spacing3=2)
        T("limark", None, None, foreground=ACCENT)
        T("dim", None, None, foreground=MUTED)
        T("ic", None, None, font=f["mono"], background=ICBG, foreground=IC_FG)
        T("b", None, None, font=f["bold"])
        T("i", None, None, font=f["italic"])
        T("bi", None, None, font=f["bold_i"])
        T("strike", None, None, overstrike=True)
        T("link", None, None, foreground=LINK, underline=True)
        T("cmd", None, None, underline=True)
        T("copy", None, None, foreground=ACCENT)
        T("cursor", None, None, foreground=ACCENT)
        T("welcome", 0, 0, justify="center", spacing1=34, spacing3=14)
        T("act_on", None, None, foreground=ACCENT)
        T("hand", None, None)
        for tag in ("link", "cmd", "copy", "hand"):
            self.t.tag_bind(tag, "<Enter>", lambda e: self.t.configure(cursor="hand2"))
            self.t.tag_bind(tag, "<Leave>", lambda e: self.t.configure(cursor="arrow"))
        self.t.bind("<Configure>", self._on_resize)
        uikit.accel(self.t, "a", lambda e: (self.t.tag_add("sel", "1.0", "end-1c"), "break")[1])

    def _tag(self, name, l1, l2, **kw):
        if l1 is not None:
            self.margins[name] = (l1, l2)
            kw.update(lmargin1=self.side + l1, lmargin2=self.side + l2, rmargin=self.side)
        self.t.tag_configure(name, **kw)

    def _on_resize(self, e):
        side = max(18, (e.width - self.MAXW) // 2)
        if side != self.side:
            self.side = side
            for name, (l1, l2) in self.margins.items():
                self.t.tag_configure(name, lmargin1=side + l1, lmargin2=side + l2, rmargin=side)
        self._layout_welcome(e.width)

    def _layout_welcome(self, width):
        if self.welcome_frame is None:
            return
        width = min(680, max(220, width - 2 * self.side - 6))
        if width == self.welcome_width:
            return
        self.welcome_width = width
        columns = 2 if width >= 430 else 1
        available = width // columns
        self.welcome_intro.configure(wraplength=width)
        self.welcome_frame.grid_columnconfigure(0, minsize=available)
        self.welcome_frame.grid_columnconfigure(1, minsize=available if columns == 2 else 0)
        for i, (card, title, detail) in enumerate(self.welcome_cards):
            card.grid(row=2 + i // columns, column=i % columns, sticky="nsew", padx=4, pady=4)
            title.configure(wraplength=available - 52)
            detail.configure(wraplength=available - 38)

    def width_chars(self) -> int:
        w = self.t.winfo_width()
        if w < 50:
            return 90
        cw = max(1, self.win.fonts["mono"].measure("0"))
        return max(20, (w - 2 * self.side - 8) // cw)

    def at_bottom(self) -> bool:
        return self.t.yview()[1] >= 0.998

    def scroll_end(self):
        self.t.see("end")

    def _write(self, segs, at="end", owner: Msg | None = None):
        """Insert [(text, tags, extra)] with a single Tk call."""
        args = []
        for text, tags, extra in segs:
            if extra:
                self._uid += 1
                ct = f"k{self._uid}"
                kind, val = extra
                tags = tuple(tags) + (ct,)
                if kind == "url":
                    self.click[ct] = lambda v=val: webbrowser.open(v)
                elif kind == "copy":
                    self.click[ct] = lambda v=val: self.win.copy_text(v, "Code copied")
                elif kind == "cmd":
                    self.click[ct] = lambda v=val: self.win.fill_input(v)
                elif kind == "fn":
                    self.click[ct] = val
                self.t.tag_bind(ct, "<Button-1>", lambda e, c=ct: self._clicked(c))
                self.t.tag_bind(ct, "<Enter>", lambda e: self.t.configure(cursor="hand2"))
                self.t.tag_bind(ct, "<Leave>", lambda e: self.t.configure(cursor="arrow"))
                if owner is not None:
                    owner.tags.append(ct)
            args += [text, tags]
        if args:
            self.t.configure(state="normal")
            self.t.insert(at, *args)
            self.t.configure(state="disabled")

    def _clicked(self, tag):
        fn = self.click.get(tag)
        if fn:
            self.t.after_idle(fn)
        return "break"

    def clear(self):
        if self.welcome_frame is not None:
            self.welcome_frame.destroy()
            self.welcome_frame = None
            self.welcome_cards.clear()
            self.welcome_width = 0
        self.t.configure(state="normal")
        self.t.delete("1.0", "end")
        self.t.configure(state="disabled")
        for tg in list(self.click):
            try:
                self.t.tag_delete(tg)
            except tk.TclError:
                pass
        self.click.clear()

    def welcome(self, name="KaiYou"):
        self.clear()
        from kaiyou import icons
        f = self.win.fonts
        frame = self.welcome_frame = tk.Frame(self.t, bg=BG)
        tk.Label(frame, text=f"Start with {name}", bg=BG, fg=TEXT, font=f["hero"]).grid(
            row=0, column=0, columnspan=2, sticky="w", padx=4)
        self.welcome_intro = tk.Label(frame, text="Ask a question or choose a task to get started.",
                                      bg=BG, fg=SOFT, font=f["body"], justify="left", anchor="w")
        self.welcome_intro.grid(row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=(4, 20))
        cards = [
            ("doctor", "Check PC health", "Review hardware and system status.", lambda: self.win.send("/pc")),
            ("workspace-attach", "Attach files", "Discuss notes or inspect a project, archive or executable.", self.win.analyze_file),
            ("create", "Make a picture", "Generate an image locally, no credits.", lambda: self.win.fill_input("/image ")),
            ("plus", "Save an idea", "Capture a thought, task or note for later.",
             lambda: self.win.fill_input("/idea ")),
            ("optimize", "Explore optimizations", "Review speed-ups and cleanup options.", lambda: self.win.send("/optimize")),
            ("chat", "Teach KaiYou about you", "Set your name, interests and answer style.",
             lambda: self.win.send("/setup")),
        ]
        for icon, label, description, action in cards:
            card = tk.Frame(frame, bg=PANEL, highlightbackground=BORDER, highlightcolor=ACCENT,
                            highlightthickness=1, cursor="hand2", takefocus=1, padx=13, pady=11)
            title = FlatButton(card, label, action, "ghost", font=f["ui_b"], anchor="w",
                               justify="left", padx=0, pady=0, icon=icon, icon_px=icons.size(16))
            detail = tk.Label(card, text=description, bg=PANEL, fg=MUTED, font=f["small"], anchor="w", justify="left")
            title.pack(fill="x")
            detail.pack(fill="x", pady=(4, 0))
            for widget in (card, detail):
                widget.bind("<ButtonRelease-1>", lambda e, fn=action: fn())
            for widget in (card, title, detail):
                widget.bind("<Enter>", lambda e, c=card: c.configure(highlightbackground=ACCENT))
                widget.bind("<Leave>", lambda e, c=card: c.configure(highlightbackground=BORDER))
            card.configure(takefocus=0)
            self.welcome_cards.append((card, title, detail))
        self._layout_welcome(self.t.winfo_width())
        self.t.configure(state="normal")
        self.t.window_create("1.0", window=frame)
        self.t.insert("end", "\n")
        self.t.tag_add("welcome", "1.0", "2.0")
        self.t.configure(state="disabled")

    def add_user(self, text):
        segs = [("You\n", ("body", "role_user"), None)]
        segs += [(t, tg + ("user",), ex) for t, tg, ex in render_md(text, self.width_chars())]
        self._write(segs)

    def add_sys(self, text, err=False):
        self._write([(text.rstrip() + "\n", ("body", "sys") + (("err",) if err else ()), None)])

    def add_alerts(self, alerts, on_dismiss):
        segs = [(f"{len(alerts)} alert(s) from KaiYou\n", ("body", "role_kaiyou"), None)]
        for a in alerts:
            segs.append(("• " + str(a.get("text", "")).strip() + "   ", ("body", "alert"), None))
            segs.append(("Dismiss", ("body", "alert", "link"), ("fn", lambda a=a: on_dismiss(a))))
            segs.append(("\n", ("body", "alert"), None))
        self._write(segs)

    def start_assistant(self, msg: Msg, name="KaiYou"):
        self._write([(f"{name}\n", ("body", "role_kaiyou"), None)])
        self.t.mark_set(msg.mark, "end-1c")
        self.t.mark_gravity(msg.mark, "left")
        self.render_body(msg, streaming=True)

    def render_body(self, msg: Msg, streaming=False):
        """(Re)render msg.raw from its mark to the end of the transcript."""
        stick = self.at_bottom()
        for tg in msg.tags:
            self.click.pop(tg, None)
            try:
                self.t.tag_delete(tg)
            except tk.TclError:
                pass
        msg.tags.clear()
        self.t.configure(state="normal")
        self.t.delete(msg.mark, "end-1c")  # "end" would also eat the newline before the mark
        self.t.configure(state="disabled")
        segs = render_md(msg.raw, self.width_chars()) if msg.raw else []
        if streaming:
            if not msg.raw:
                segs.append(("thinking…", ("body", "p", "dim"), None))
            segs.append(("▍\n" if not msg.raw or msg.raw.endswith("\n") else " ▍\n", ("body", "p", "cursor"), None))
        if msg.error:
            segs.append(("Error: " + msg.error + "\n", ("body", "p", "err"), None))
        self._write(segs, owner=msg)
        msg.dirty = False
        if stick:
            self.scroll_end()

    def add_actions(self, msg: Msg):
        w = self.win
        segs = []
        if msg.mid is not None:
            up, down = f"up{msg.n}", f"dn{msg.n}"
            segs.append(("Helpful", ("body", "act", up, "hand") + (("act_on",) if msg.rating > 0 else ()),
                         ("fn", lambda: w.rate(msg, 1))))
            segs.append(("   ", ("body", "act"), None))
            segs.append(("Not helpful", ("body", "act", down, "hand") + (("act_on",) if msg.rating < 0 else ()),
                         ("fn", lambda: w.rate(msg, -1))))
            segs.append(("   ", ("body", "act"), None))
        segs.append(("Copy", ("body", "act", "hand"), ("fn", lambda: w.copy_text(msg.raw, "Copied"))))
        segs.append(("   ", ("body", "act"), None))
        segs.append(("Save to notes", ("body", "act", "hand"), ("fn", lambda: w.save_note(msg))))
        segs.append(("\n", ("body", "act"), None))
        self._write(segs)

    def mark_rating(self, msg: Msg):
        for tag, on in ((f"up{msg.n}", msg.rating > 0), (f"dn{msg.n}", msg.rating < 0)):
            self.t.tag_configure(tag, foreground=ACCENT if on else MUTED)
            self.t.tag_raise(tag)


# --------------------------------------------------------------------------- #
# Main window
# --------------------------------------------------------------------------- #
class KaiYouWindow:
    def __init__(self, service, root: tk.Tk | tk.Frame | None = None, navigate=None):
        if root is None:
            _dpi_aware()
            root = tk.Tk()
        self.root, self.svc = root, service
        self.hosted = isinstance(root, tk.Frame)
        self.navigate = navigate
        self.q: queue.Queue = queue.Queue()
        self.errors: list[str] = []
        root.configure(bg=BG)
        if not self.hosted:
            root.report_callback_exception = self._tk_error
            root.title("KaiYou")
            root.minsize(420, 400)
        self._closed = False
        self._busy = 0
        self.conv_id = None
        self.streaming = False
        self.gen = 0
        self.cur: Msg | None = None
        self.msgs: list[Msg] = []
        self.commands: list[dict] = list(LOCAL_COMMANDS)
        self.convs: list[dict] = []
        self.items: list[dict] = []
        self.kind = None  # None = chats tab
        self.timers: list[dict] = []
        self._timer_job = None
        self.history: list[str] = []
        self._hist_i = None
        self.pending: list[str] = []
        self.status_data: dict = {}
        self._last_render = 0.0
        self._toast_job = None
        self._toast_action = None
        self._auto_hidden = False
        self._normal_geo = None
        self._hk_tid = None
        self._dnd: list = []
        self._pal_items: list[dict] = []
        self._pal_open = False
        self._welcome = False
        self._deb: dict = {}
        self._settings_win = None
        self.name = "KaiYou"

        try:
            self.settings = service.settings() or {}
        except Exception:
            self.settings = {}
        apply_theme(self.settings.get("gui") or {})
        root.configure(bg=BG)  # again: the theme may just have changed the background
        try:
            from kaiyou import icons
            icons.SCALE = UI_SCALE * max(1.0, root.winfo_fpixels("1i") / 96.0)
            if not self.hosted:
                icons.app_icon(root, "kaiyou")
        except Exception:
            pass
        self._fonts()
        self._style()
        self.name = (self.settings.get("name") or "KaiYou").strip() or "KaiYou"
        gui = self.settings.get("gui") or {}
        self.sidebar_w = None  # None = never resized (default width); else the width the owner dragged it to
        if gui.get("sidebar_w") is not None:
            self.sidebar_w = winplace.clamp_pane_width(gui.get("sidebar_w"), None, UI_SCALE, int(56 * UI_SCALE))
        self.right_panel_w = None
        if gui.get("right_panel_w") is not None:
            self.right_panel_w = winplace.clamp_pane_width(
                gui.get("right_panel_w"), None, UI_SCALE, int(56 * UI_SCALE), lo=180, hi=420)
        self.right_panel_on = bool(gui.get("right_panel", False))
        self._right_auto_hidden = False
        self._narrow = False
        self._wbucket = None
        if not self.hosted:
            geo = gui.get("geometry") or "1100x750"
            try:  # a saved position on a monitor that is gone (or off the edge) is pulled back onto a screen
                geo = winplace.clamp_geometry(geo, winplace.monitor_work_areas(root), (420, 400))
            except Exception:
                pass
            root.geometry(geo)
            if gui.get("zoomed") and IS_WIN:
                try:
                    root.state("zoomed")
                except tk.TclError:
                    pass
        self.sidebar_on = bool(gui.get("sidebar", True))

        self._tasks: queue.Queue = queue.Queue()
        self._worker = threading.Thread(target=self._worker_loop, name="kaiyou-gui-worker", daemon=True)
        self._worker.start()

        self._build()
        self._bind_keys()
        if self.hosted:
            root.bind("<Destroy>", self._host_destroyed, add="+")
        else:
            root.protocol("WM_DELETE_WINDOW", self.close)
            try:
                service.on_focus = lambda: self.q.put(("focus",))
            except Exception:
                pass

        self.show_welcome()
        self.bg(service.commands, then=self._set_commands)
        try:  # first run: offer the short, skippable /setup chat (profile + model that fits this PC)
            if callable(getattr(service, "needs_setup", None)) and service.needs_setup():
                self.root.after(900, lambda: None if self.streaming else self.send("/setup"))
        except Exception:
            pass

        def check_gpu():
            from kaiyou import create
            return create.startup_check()

        self.bg(check_gpu, then=lambda msg: self.tr.add_sys(msg) if msg else None)
        if getattr(service, "safe_mode", False):
            from kaiyou import safemode
            self.tr.add_sys("KaiYou started in safe mode because " + (safemode.reason() or "the last start failed")
                            + ", so plugins were skipped. It turns off after two clean runs, or type /safemode off.")
        self.refresh_convs()
        self.refresh_status()
        self._poll_id = root.after(30, self._poll)
        self._status_job = root.after(15000, self._status_tick)
        if IS_WIN and not self.hosted:
            root.after(300, self._win_extras)
        self.inp.focus_set()

    # ------------------------------------------------------------------ setup
    def _fonts(self):
        fams = tkfont.families(self.root)
        ui = _pick(fams, theme.UI_FONTS, "TkDefaultFont")
        disp = _pick(fams, theme.DISPLAY_FONTS + [ui], ui)  # headings (Windows 11)
        mono = _pick(fams, theme.MONO_FONTS, "TkFixedFont")
        family = {"ui": ui, "disp": disp, "mono": mono}

        def F(fam, size, *style):
            size = max(5, round(size * UI_SCALE))
            return tkfont.Font(self.root, family=fam, size=size, weight="bold" if "bold" in style else "normal",
                               slant="italic" if "italic" in style else "roman")
        self.fonts = {name: F(family[kind], size, *(["bold"] if bold else []), *(["italic"] if italic else []))
                      for name, (kind, size, bold, italic) in theme.FONT_SPECS.items()}

    def _style(self):
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        slim = [("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})]
        for name, trough in (("KaiYou.Vertical.TScrollbar", BG), ("Side.Vertical.TScrollbar", PANEL)):
            st.layout(name, slim)
            st.configure(name, troughcolor=trough, background=SCROLL, bordercolor=trough,
                         lightcolor=SCROLL, darkcolor=SCROLL, arrowsize=9, gripcount=0, relief="flat")
            st.map(name, background=[("active", SCROLL_HI)])
        # dark dropdowns everywhere (Settings, dialogs)
        st.configure("TCombobox", fieldbackground=PANEL2, background=HOVER, foreground=TEXT, arrowcolor=TEXT,
                     bordercolor=BORDER, lightcolor=PANEL2, darkcolor=PANEL2, selectbackground=PANEL2,
                     selectforeground=TEXT, padding=4)
        st.map("TCombobox", fieldbackground=[("readonly", PANEL2)], foreground=[("readonly", TEXT)],
               selectbackground=[("readonly", PANEL2)], selectforeground=[("readonly", TEXT)],
               background=[("active", BORDER)])
        self.root.option_add("*TCombobox*Listbox.background", PANEL2)
        self.root.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_BG)
        self.root.option_add("*TCombobox*Listbox.selectForeground", ACCENT_HI)

    def _build(self):
        r, f = self.root, self.fonts
        r.grid_columnconfigure(2, weight=1)
        r.grid_columnconfigure(3, minsize=5)
        r.grid_rowconfigure(0, weight=1)

        # ---- icon rail: one click opens each part of KaiYou (commands still work for typists)
        self._build_rail(r)

        # ---- sidebar
        sb = self.sidebar = tk.Frame(r, bg=PANEL, width=self._sidebar_width())
        sb.grid(row=0, column=1, sticky="nsw")
        sb.grid_propagate(False)
        sb.pack_propagate(False)
        top = tk.Frame(sb, bg=PANEL)
        top.pack(fill="x", padx=SP["lg"], pady=(SP["lg"], SP["md"]))
        tk.Label(top, text="KaiYou", bg=PANEL, fg=TEXT, font=f["logo"]).pack(anchor="w")
        new_chat = FlatButton(top, "＋  New chat", self.new_chat, "accent", font=f["ui_b"], padx=12, pady=7,
                              anchor="w")
        new_chat.pack(fill="x", pady=(12, 0))
        self._button_tip(new_chat, "New chat", key="n")
        tabs = tk.Frame(sb, bg=PANEL)
        tabs.pack(fill="x", padx=14)
        self.tab_btns = {}
        for n, (key, label) in enumerate([(None, "Chats")] + KINDS + [("activity", "Activity")]):
            b = FlatButton(tabs, label, lambda k=key: self.show_tab(k), "tab", font=f["small_b"], padx=3, pady=5)
            b.grid(row=n // 3, column=n % 3, sticky="ew", padx=2, pady=2)
            tabs.grid_columnconfigure(n % 3, weight=1, uniform="tabs")
            self.tab_btns[key] = b
        tk.Frame(sb, bg=BORDER, height=1).pack(fill="x", padx=SP["lg"], pady=(10, SP["sm"]))
        self.sidebar_title = tk.Label(sb, bg=PANEL, fg=MUTED, font=f["small_b"], anchor="w")
        self.sidebar_title.pack(fill="x", padx=SP["lg"], pady=(0, SP["sm"]))

        self.chat_panel = tk.Frame(sb, bg=PANEL)
        self.conv_list, cwrap = self._listbox(self.chat_panel)
        self._conv_wrap = cwrap
        cwrap.pack(fill="both", expand=True, padx=(14, 8))
        self._conv_skeleton = None  # one placeholder while the first list of chats is on its way
        self.conv_list.bind("<<ListboxSelect>>", self._conv_clicked)
        self.conv_list.bind("<Button-3>", self._conv_menu)
        self.conv_list.bind("<Delete>", lambda e: self._conv_delete(self._sel(self.conv_list)))
        ip = self.item_panel = tk.Frame(sb, bg=PANEL)
        self.search = PEntry(ip, "Search…", font=f["ui"], bg=PANEL2)
        self.search.pack(fill="x", padx=(14, 8), pady=(0, 6), ipady=3)
        self.search.bind("<KeyRelease>", lambda e: self._debounce("search", 250, self.reload_items))
        self.item_list, iwrap = self._listbox(ip)
        iwrap.pack(fill="both", expand=True, padx=(14, 8))
        il = self.item_list
        il.bind("<Double-Button-1>", lambda e: self.edit_item())
        il.bind("<Return>", lambda e: self.edit_item())
        il.bind("<Delete>", lambda e: self.delete_item())
        il.bind("<space>", lambda e: (self.toggle_item(), "break")[1])
        il.bind("<Button-1>", self._item_click, add="+")
        il.bind("<<ListboxSelect>>", self._item_selected, add="+")
        il.bind("<Button-3>", self._item_menu)
        self.add_entry = PEntry(ip, "+ Add…", font=f["ui"], bg=PANEL2)
        self.add_entry.pack(fill="x", padx=(14, 8), pady=(6, 2), ipady=3)
        self.add_entry.bind("<Return>", lambda e: self.add_item())
        self.item_hint = tk.Label(ip, text="", bg=PANEL, fg=MUTED, font=f["small"], justify="left", anchor="w",
                                  wraplength=236)
        self.item_hint.pack(fill="x", padx=SP["lg"], pady=(2, SP["sm"]))

        ap = self.act_panel = tk.Frame(sb, bg=PANEL)
        self.act_text = tk.Text(ap, bg=PANEL, fg=SOFT, bd=0, highlightthickness=0, wrap="word", font=f["small"],
                                padx=4, pady=2, cursor="arrow", takefocus=0, spacing1=2, spacing3=4)
        self.act_text.tag_configure("time", foreground=MUTED)
        self.act_text.tag_configure("src", foreground=ACCENT)
        asb = ttk.Scrollbar(ap, orient="vertical", command=self.act_text.yview, style="Side.Vertical.TScrollbar")
        self.act_text.configure(yscrollcommand=asb.set, state="disabled")
        self.act_text.pack(side="left", fill="both", expand=True, padx=(8, 0), pady=(0, 8))
        asb.pack(side="right", fill="y", pady=(0, 8))
        self._act_job = None
        self._act_pending = False

        self._build_splitter(sb)

        # ---- main column
        main = self.main = tk.Frame(r, bg=BG)
        main.grid(row=0, column=2, sticky="nsew")
        main.grid_columnconfigure(0, weight=1)
        main.grid_rowconfigure(1, weight=1)
        head = tk.Frame(main, bg=BG)
        head.grid(row=0, column=0, columnspan=2, sticky="ew")
        header_content = tk.Frame(head, bg=BG)
        header_content.pack(fill="x", padx=SP["lg"], pady=10)
        self.sidebar_button = FlatButton(header_content, "Sidebar", self.toggle_sidebar, "bare",
                                         font=f["small_b"], padx=8, pady=5, icon="workspace-sidebar")
        self.sidebar_button.pack(side="left")
        self.title_lbl = tk.Label(header_content, text="New chat", bg=BG, fg=TEXT, font=f["ui_b"], anchor="w")
        self.header_actions = [self.sidebar_button]
        for label, icon, action in (("Settings", "settings", self.open_settings),
                                    ("Dashboard", "workspace-dashboard", self.open_dashboard),
                                    ("Editor", "editor", lambda: self.open_editor(None))):
            button = FlatButton(header_content, label, action, "bare", font=f["small_b"], padx=8, pady=5, icon=icon)
            button.pack(side="right")
            self.header_actions.append(button)
        self.details_button = FlatButton(header_content, "Details", self.toggle_right_panel, "bare",
                                         font=f["small_b"], padx=8, pady=5)
        self.details_button.pack(side="right")
        self._button_tip(self.details_button, "Details panel", key="i", shift=True)
        self.title_lbl.pack(side="left", fill="x", expand=True, padx=7)
        tk.Frame(head, bg=BORDER, height=1).pack(fill="x", padx=16)

        self.tr = Transcript(self, main)
        self.tr.t.grid(row=1, column=0, sticky="nsew")
        self.tr.sb.grid(row=1, column=1, sticky="ns")

        quick = self.quick = tk.Frame(main, bg=BG)
        quick.grid(row=2, column=0, columnspan=2, sticky="ew", padx=20, pady=(6, SP["sm"]))
        self.quick_buttons = []
        self.quick_columns = 0
        for c in QUICK:
            self.quick_buttons.append(FlatButton(quick, c, lambda c=c: self.send(c),
                                                 "chipon" if c in QUICK_ACCENT else "chip",
                                                 font=f["chip"], padx=8, pady=3))

        box = self.input_wrap = tk.Frame(main, bg=PANEL, highlightthickness=1, highlightbackground=BORDER,
                                         highlightcolor=ACCENT)
        box.grid(row=3, column=0, columnspan=2, sticky="ew", padx=20)
        box.grid_columnconfigure(1, weight=1)
        self.attach_button = FlatButton(box, "Attach files", self.analyze_file, "ghost", font=f["small_b"],
                                        padx=6, pady=4, icon="workspace-attach")
        self.attach_button.grid(row=0, column=0, sticky="s", padx=(8, 0), pady=8)
        for button, key in zip((*self.header_actions, self.attach_button), ("b", "comma", "d", "e", None)):
            self._button_tip(button, button.cget("text").strip(), compact_only=True, key=key)
        self.inp = tk.Text(box, height=1, wrap="word", bg=PANEL, fg=TEXT, insertbackground=ACCENT, relief="flat",
                           font=f["body"], bd=0, highlightthickness=0, padx=8, pady=12, undo=True, maxundo=50,
                           selectbackground=ACCENT_BG, selectforeground=TEXT)
        self.inp.grid(row=0, column=1, sticky="ew")
        self.input_hint = tk.Label(self.inp, text="Message KaiYou…", bg=PANEL, fg=MUTED, font=f["body"], bd=0)
        self.input_hint.bind("<Button-1>", lambda e: self._focus_input())
        self.inp.bind("<FocusIn>", lambda e: (box.configure(highlightbackground=ACCENT), self._autogrow()), add="+")
        self.inp.bind("<FocusOut>", lambda e: (box.configure(highlightbackground=BORDER), self._autogrow()), add="+")
        commands_button = FlatButton(box, "Commands", self.open_palette_button, "ghost", font=f["small_b"], padx=8,
                                     pady=6)
        commands_button.grid(row=0, column=2, sticky="s", pady=8)
        self._button_tip(commands_button, "Command palette", key="p", shift=True)
        self.send_btn = FlatButton(box, "Send", self._send_or_stop, "accent", font=f["ui_b"],
                                   padx=12, pady=4, icon="workspace-send")
        self.send_btn.grid(row=0, column=3, sticky="s", padx=(3, 8), pady=8)
        self._button_tip(self.send_btn, lambda: "Stop" if self.streaming else "Send (Enter)", compact_only=True)
        self.composer_help = tk.Label(main, text="Enter to send · Shift+Enter for a new line", bg=BG, fg=MUTED,
                                      font=f["small"], anchor="w")
        self.composer_help.grid(row=4, column=0, columnspan=2, sticky="ew", padx=20, pady=(6, SP["sm"]))
        main.bind("<Configure>", self._layout_composer)

        # slash-command palette (overlay frame above the input)
        self.pal = tk.Frame(main, bg=BORDER, padx=1, pady=1)
        self.pal_list = tk.Listbox(self.pal, bg=PANEL2, fg=TEXT, selectbackground=ACCENT_BG,
                                   selectforeground=ACCENT_HI, activestyle="none", bd=0, highlightthickness=0,
                                   font=f["ui"], height=8, exportselection=False)
        self.pal_list.pack(fill="both", expand=True)
        self.pal_list.bind("<ButtonRelease-1>", lambda e: self._pal_accept(send_if_complete=False))

        self._build_right_panel(r)

        # ---- status bar
        bar = self.bar = tk.Frame(r, bg=PANEL2)
        bar.grid(row=1, column=0, columnspan=5, sticky="ew")
        self.st_dot = tk.Label(bar, text="●", bg=PANEL2, fg=MUTED, font=f["small"])
        self.st_dot.pack(side="left", padx=(10, 3), pady=3)
        self.st_model = tk.Label(bar, text="Connecting to Ollama…", bg=PANEL2, fg=SOFT, font=f["small"])
        self.st_model.pack(side="left")
        self.st_lite = tk.Label(bar, text=" LITE ", bg=ACCENT, fg=LITE_FG, font=f["small_b"])
        self.st_alerts = FlatButton(bar, "", self.show_alerts, "accent", font=f["small_b"], padx=5, pady=0)
        self.st_counts = tk.Label(bar, text="", bg=PANEL2, fg=MUTED, font=f["small"])
        self.st_counts.pack(side="left", padx=10)
        self.st_work = tk.Label(bar, text="", bg=PANEL2, fg=ACCENT_HI, font=f["small"])
        self.st_work.pack(side="left", padx=(4, 0))
        for w in (self.st_dot, self.st_model, self.st_lite, self.st_counts):
            w.configure(cursor="hand2")
            w.bind("<Button-1>", lambda e: self.open_settings())
        for w in (self.st_model, self.st_counts):  # hover: text brightens, so it reads as clickable
            w.bind("<Enter>", lambda e, w=w: (setattr(w, "_fg0", w.cget("fg")), w.configure(fg=TEXT)))
            w.bind("<Leave>", lambda e, w=w: w.configure(fg=getattr(w, "_fg0", None) or w.cget("fg")))
        self.st_toast = tk.Label(bar, text="", bg=PANEL2, fg=ACCENT_HI, font=f["small_b"], cursor="hand2")
        self.st_toast.pack(side="right", padx=10)
        self.st_toast.bind("<Button-1>", self._toast_click)
        self.st_timer = FlatButton(bar, "", lambda: self.timer_cmd("/timer list"), "rail", font=f["small_b"],
                                   padx=4, pady=0)

        self.show_tab(None)
        if not self.sidebar_on:
            self.sidebar.grid_remove()
        self._input_binds()
        r.bind("<Configure>", self._on_root_resize, add="+")
        self.splitter.lift()
        self._autogrow()

    def _sidebar_default(self):
        return max(248, round(214 * UI_SCALE))

    def _sidebar_width(self, window_w=None):
        return winplace.clamp_pane_width(self.sidebar_w, window_w, UI_SCALE, int(self.rail.cget("width")),
                                         default=self._sidebar_default())

    def _build_splitter(self, sb):
        """Thin draggable edge on the right of the sidebar. Invisible until hovered or focused; arrow keys resize,
        double-click or Home restores the default width."""
        grip = self.splitter = tk.Frame(sb, width=5, bg=PANEL, cursor="sb_h_double_arrow", takefocus=1,
                                        highlightthickness=0)
        grip.place(relx=1.0, rely=0, relheight=1.0, anchor="ne")
        self._grip_on = False

        def paint(color=None):
            grip.configure(bg=color or (ACCENT if grip.focus_get() is grip else PANEL))

        def drag(e):
            self._set_sidebar_width(e.x_root - sb.winfo_rootx())

        def press(_e):
            self._grip_on = True
            paint(ACCENT)
            grip.focus_set()

        def release(_e):
            self._grip_on = False
            paint(BORDER)

        def step(delta):
            self._set_sidebar_width(sb.winfo_width() + delta)
            return "break"

        def reset(_e=None):
            self.sidebar_w = None
            self._apply_sidebar_width()
            return "break"
        grip.bind("<Enter>", lambda e: paint(BORDER))
        grip.bind("<Leave>", lambda e: None if self._grip_on else paint())
        grip.bind("<FocusIn>", lambda e: paint(ACCENT))
        grip.bind("<FocusOut>", lambda e: paint(PANEL))
        grip.bind("<ButtonPress-1>", press)
        grip.bind("<B1-Motion>", drag)
        grip.bind("<ButtonRelease-1>", release)
        grip.bind("<Double-Button-1>", reset)
        grip.bind("<Left>", lambda e: step(-16))
        grip.bind("<Right>", lambda e: step(16))
        grip.bind("<Home>", reset)
        sb.bind("<Configure>", lambda e: self.item_hint.configure(wraplength=max(120, e.width - 12)), add="+")

    def _build_right_panel(self, root):
        panel = self.right_panel = tk.Frame(root, bg=PANEL, width=self._right_panel_width())
        panel.grid(row=0, column=4, sticky="nse")
        panel.grid_propagate(False)
        panel.pack_propagate(False)

        top = tk.Frame(panel, bg=PANEL)
        top.pack(fill="x", padx=SP["lg"], pady=(SP["lg"], SP["md"]))
        tk.Label(top, text="Details", bg=PANEL, fg=TEXT, font=self.fonts["ui_b"]).pack(anchor="w")
        self.detail_title = tk.Label(panel, text="", bg=PANEL, fg=SOFT, font=self.fonts["small_b"],
                                     justify="left", anchor="nw", wraplength=max(120, self._right_panel_width() - 32))
        self.detail_title.pack(fill="x", padx=SP["lg"], pady=(0, SP["sm"]))
        body = tk.Frame(panel, bg=PANEL)
        body.pack(fill="both", expand=True, padx=(SP["lg"], SP["sm"]), pady=(0, SP["lg"]))
        self.detail_body = tk.Text(body, bg=PANEL, fg=SOFT, bd=0, highlightthickness=0, wrap="word",
                                   font=self.fonts["small"], padx=0, pady=2, cursor="arrow", takefocus=0,
                                   spacing1=2, spacing3=4)
        scrollbar = ttk.Scrollbar(body, orient="vertical", command=self.detail_body.yview,
                                  style="Side.Vertical.TScrollbar")
        self.detail_body.configure(yscrollcommand=scrollbar.set, state="disabled")
        self.detail_body.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        grip = self.right_panel_splitter = tk.Frame(root, width=5, bg=BG, cursor="sb_h_double_arrow",
                                                   takefocus=1, highlightthickness=0)
        grip.grid(row=0, column=3, sticky="ns")
        self._right_grip_on = False

        def paint(color=None):
            grip.configure(bg=color or (ACCENT if grip.focus_get() is grip else BG))

        def drag(e):
            self._set_right_panel_width(self._right_drag_w + self._right_drag_x - e.x_root)

        def press(e):
            self._right_grip_on = True
            self._right_drag_x = e.x_root
            self._right_drag_w = self.right_panel.winfo_width()
            paint(ACCENT)
            grip.focus_set()

        def release(_e):
            self._right_grip_on = False
            paint(BORDER)

        def step(delta):
            self._set_right_panel_width(self.right_panel.winfo_width() + delta)
            return "break"

        def reset(_e=None):
            self.right_panel_w = None
            self._apply_right_panel_width()
            return "break"

        grip.bind("<Enter>", lambda e: paint(BORDER))
        grip.bind("<Leave>", lambda e: None if self._right_grip_on else paint())
        grip.bind("<FocusIn>", lambda e: paint(ACCENT))
        grip.bind("<FocusOut>", lambda e: paint(BG))
        grip.bind("<ButtonPress-1>", press)
        grip.bind("<B1-Motion>", drag)
        grip.bind("<ButtonRelease-1>", release)
        grip.bind("<Double-Button-1>", reset)
        grip.bind("<Left>", lambda e: step(16))
        grip.bind("<Right>", lambda e: step(-16))
        grip.bind("<Home>", reset)
        if not self.right_panel_on:
            panel.grid_remove()
            grip.grid_remove()

    def _right_panel_width(self, window_w=None):
        if window_w is None:
            width = self.root.winfo_width()
            window_w = width if width > 1 else None
        sidebar_w = self._sidebar_width(window_w) if self.sidebar.winfo_ismapped() else 0
        rail_w = int(self.rail.cget("width")) + sidebar_w
        want = self.right_panel_w if self.right_panel_w is not None else round(260 * UI_SCALE)
        return winplace.clamp_pane_width(want, window_w, UI_SCALE, rail_w, lo=180, hi=420, main_min=360)

    def _right_panel_min_width(self):
        rail_w = int(self.rail.cget("width"))
        if self.sidebar.winfo_ismapped():
            rail_w += self._sidebar_width()
        return rail_w + round((180 + 360) * UI_SCALE)

    def _set_right_panel_width(self, width):
        ww = self.root.winfo_width()
        self.right_panel_w = winplace.clamp_pane_width(
            width, ww if ww > 1 else None, UI_SCALE,
            int(self.rail.cget("width")) +
            (self._sidebar_width() if self.sidebar.winfo_ismapped() else 0),
            lo=180, hi=420, main_min=360)
        self._apply_right_panel_width()

    def _apply_right_panel_width(self):
        want = self._right_panel_width()
        if int(self.right_panel.cget("width")) != want:
            self.right_panel.configure(width=want)
        self.detail_title.configure(wraplength=max(120, want - 32))

    def _sync_right_panel_visibility(self, window_w=None):
        if not self.right_panel_on:
            return
        if window_w is None:
            window_w = self.root.winfo_width()
        visible = self.right_panel.winfo_ismapped()
        minimum = self._right_panel_min_width()
        if visible and window_w < minimum:
            self.right_panel.grid_remove()
            self.right_panel_splitter.grid_remove()
            self._right_auto_hidden = True
        elif self._right_auto_hidden and window_w >= minimum + 40:
            self.right_panel.grid()
            self.right_panel_splitter.grid()
            self._right_auto_hidden = False
        if self.right_panel.winfo_ismapped():
            self._apply_right_panel_width()

    def _set_details(self, title, body):
        self.detail_title.configure(text=title)
        self.detail_body.configure(state="normal")
        self.detail_body.delete("1.0", "end")
        self.detail_body.insert("1.0", body)
        self.detail_body.configure(state="disabled")

    def _show_conversation_details(self, conversation):
        if not conversation:
            self._set_details("Details", "Select a conversation or saved item to inspect it.")
            return
        title = (conversation.get("title") or "Untitled").strip()
        body = "Conversation"
        if conversation.get("updated"):
            body += "\nUpdated: " + str(conversation["updated"])
        self._set_details(title, body)

    def _show_item_details(self, item):
        if not item:
            self._set_details("Details", "Select a saved item to inspect it.")
            return
        kind = dict(KINDS).get(self.kind, "Saved item")
        body = []
        if self.kind == "todo":
            body.append("Status: " + ("Complete" if item.get("done") else "Open"))
        if item.get("created"):
            body.append("Created: " + str(item["created"]))
        body.extend(("", str(item.get("text") or "")))
        self._set_details(kind, "\n".join(body).lstrip())

    def _item_selected(self, _event=None):
        self._show_item_details(self._cur_item())

    def _set_sidebar_width(self, width):
        ww = self.root.winfo_width()
        self.sidebar_w = winplace.clamp_pane_width(width, ww if ww > 1 else None, UI_SCALE,
                                                   int(self.rail.cget("width")))
        self._apply_sidebar_width()

    def _apply_sidebar_width(self):
        want = self._sidebar_width(self.root.winfo_width() if self.root.winfo_width() > 1 else None)
        if int(self.sidebar.cget("width")) != want:
            self.sidebar.configure(width=want)

    def _layout_composer(self, event):
        compact = event.width < 570
        if compact != getattr(self, "_compact_controls", None):
            self._compact_controls = compact
            for button in (*self.header_actions, self.attach_button, self.send_btn):
                button.configure(compound="none" if compact else "left")
            self.input_hint.configure(text="Message…" if compact else f"Message {self.name}…")
        margin = max(16, (event.width - Transcript.MAXW) // 2)
        for widget in (self.quick, self.input_wrap, self.composer_help):
            widget.grid_configure(padx=margin)
        available = event.width - margin * 2
        columns, used = 0, 0
        for button in self.quick_buttons:
            used += button.winfo_reqwidth() + 5
            if used > available:
                break
            columns += 1
        columns = max(1, columns)
        if columns != self.quick_columns:
            self.quick_columns = columns
            for i, button in enumerate(self.quick_buttons):
                button.grid(row=i // columns, column=i % columns, sticky="w", padx=(0, 5), pady=2)

    def _listbox(self, master):
        wrap = tk.Frame(master, bg=PANEL)
        lb = tk.Listbox(wrap, bg=PANEL, fg=SOFT, selectbackground=ACCENT_BG, selectforeground=TEXT, bd=0,
                        highlightthickness=1, highlightbackground=PANEL, highlightcolor=ACCENT,  # ring shows focus
                        activestyle="none", font=self.fonts["ui"], exportselection=False)
        sc = ttk.Scrollbar(wrap, orient="vertical", command=lb.yview, style="Side.Vertical.TScrollbar")
        lb.configure(yscrollcommand=sc.set)
        lb.pack(side="left", fill="both", expand=True)
        sc.pack(side="right", fill="y")
        return lb, wrap

    def _bind_keys(self):
        # widget-level bindings (with "break") beat Tk's emacs-style class bindings (Ctrl+K/N/B in Text/Entry)
        for w in (self.root, self.inp, self.search, self.add_entry, self.conv_list, self.item_list, self.tr.t):
            uikit.accel(w, "k", lambda e: self._focus_input())
            uikit.accel(w, "n", lambda e: (self.new_chat(), "break")[1])
            uikit.accel(w, "b", lambda e: (self.toggle_sidebar(), "break")[1])
            uikit.accel(w, "i", lambda e: (self.toggle_right_panel(), "break")[1], shift=True)
            uikit.accel(w, "comma", lambda e: (self.open_settings(), "break")[1])
            uikit.accel(w, "p", lambda e: (self.open_palette_button(), "break")[1], shift=True)
        for widget in ((self.root, self.inp) if self.hosted else (self.root,)):
            widget.bind("<Escape>", lambda e: self._escape(), add="+")
            uikit.accel(widget, "d", lambda e: (self.open_dashboard(), "break")[1], add="+")
            uikit.accel(widget, "e", lambda e: (self.open_editor(None), "break")[1], add="+")

    def _input_binds(self):
        i = self.inp
        i.bind("<Return>", self._on_return)
        i.bind("<Shift-Return>", lambda e: None)  # falls through to the class binding = newline
        i.bind("<Tab>", self._on_tab)
        i.bind("<Up>", lambda e: self._on_arrow(-1))
        i.bind("<Down>", lambda e: self._on_arrow(1))
        i.bind("<Escape>", lambda e: (self._escape(), "break")[1])
        i.bind("<KeyRelease>", self._on_input_change)
        i.bind("<<Paste>>", lambda e: self.root.after(1, self._on_input_change), add="+")

    # ------------------------------------------------------------ threading
    def _worker_loop(self):
        while True:
            job = self._tasks.get()
            if job is None:
                return
            fn, args, then, err = job
            try:
                res = fn(*args)
                self.q.put(("call", then, res))
            except Exception as e:  # noqa: BLE001
                self.q.put(("call", err or self._task_error, e))

    def bg(self, fn, *args, then=None, err=None):
        """Run a service call on the worker thread; `then(result)` runs later on the Tk thread."""
        self._busy += 1
        self._tasks.put((fn, args, then, err))

    def _task_error(self, e):
        self.toast(f"Error - {type(e).__name__}: {e}", ms=6000)

    def _chat_thread(self, gen, conv_id, text):
        try:
            for ev in self.svc.chat(conv_id, text):
                self.q.put(("ev", gen, ev))
                if gen != self.gen:
                    break
        except Exception as e:  # noqa: BLE001
            self.q.put(("ev", gen, {"type": "error", "text": f"{type(e).__name__}: {e}"}))
        finally:
            self.q.put(("end", gen))

    def _poll(self):
        if self._closed:
            return
        n = 0
        try:
            while n < 2000 and not self._closed:
                try:
                    item = self.q.get_nowait()
                except queue.Empty:
                    break
                n += 1
                self._handle(item)
            if self._closed:
                return
            cur = self.cur
            if cur is not None and cur.dirty and self.streaming:
                gap = 0.06 if len(cur.raw) < 15000 else 0.25
                if time.monotonic() - self._last_render >= gap:
                    self.tr.render_body(cur, streaming=True)
                    self._last_render = time.monotonic()
        finally:
            # Tk reports callback failures. Keep later worker completions flowing.
            if not self._closed:
                delay = 30 if (self.streaming or self._busy > 0 or n) else 250
                self._poll_id = self.root.after(delay, self._poll)

    def _handle(self, item):
        kind = item[0]
        if kind == "call":
            self._busy = max(0, self._busy - 1)
            if item[1]:
                item[1](item[2])
        elif kind == "ev":
            if item[1] == self.gen:
                self._on_event(item[2])
        elif kind == "end":
            if item[1] == self.gen:
                self._finish_reply()
        elif kind == "focus":
            self.summon()
        elif kind == "drop":
            self.import_files(item[1])
        elif kind == "toast":
            self.toast(item[1])

    def _tk_error(self, exc, val, tb):
        msg = "".join(traceback.format_exception(exc, val, tb))
        self.errors.append(msg)
        sys.stderr.write(msg)
        try:
            self.toast(f"Error - {exc.__name__}: {val}", ms=6000)
        except Exception:
            pass

    # ------------------------------------------------------------ chat
    def _input_text(self) -> str:
        return self.inp.get("1.0", "end-1c")

    def _set_input(self, text: str):
        self.inp.delete("1.0", "end")
        self.inp.insert("1.0", text)
        self.inp.mark_set("insert", "end-1c")
        self._autogrow()

    def fill_input(self, text: str):
        self._set_input(text)
        self._focus_input()
        self._update_palette()

    def _focus_input(self):
        self.inp.focus_set()
        return "break"

    def _send_or_stop(self):
        if self.streaming:
            self.stop()
        else:
            self.send()

    def send(self, text: str | None = None):
        from_box = text is None
        text = (self._input_text() if from_box else text).strip()
        if not text:
            return
        self._hide_palette()
        if from_box:
            self._set_input("")
        self._hist_i = None
        if not self.history or self.history[-1] != text:
            self.history.append(text)
        low = text.lower()
        if low == "/timer" or low.startswith("/timer "):
            self.timer_cmd(text)
            return
        if low in ("/dashboard", "/center"):
            dashboard = self.open_dashboard()
            if dashboard and low == "/center" and self.navigate is None:
                dashboard.tabs.select(dashboard.center)
            return
        if low in ("/tree", "/worldtree"):
            # the World Tree tab of the Command Center, in the workspace and in the dashboard window
            if self.navigate is not None:
                dashboard = self.navigate("center")
                if dashboard is not None and getattr(dashboard, "tree_page", None) is not None:
                    dashboard.tabs.select(dashboard.tree_page)
                return
            dashboard = self.open_dashboard()
            if dashboard and getattr(dashboard, "tree_page", None) is not None:
                dashboard.tabs.select(dashboard.tree_page)
            return
        if low in ("/studio", "/studio "):
            # the Studio tab of the Command Center: tools, leased slices, plans and recipes
            if self.navigate is not None:
                dashboard = self.navigate("center")
                if dashboard is not None and getattr(dashboard, "studio_page", None) is not None:
                    dashboard.tabs.select(dashboard.studio_page)
                    dashboard.refresh_studio()
                return
            dashboard = self.open_dashboard()
            if dashboard and getattr(dashboard, "studio_page", None) is not None:
                dashboard.tabs.select(dashboard.studio_page)
                dashboard.refresh_studio()
            return
        if low == "/editor" or low.startswith("/editor "):
            self.open_editor(text[7:].strip().strip('"') or None)
            return
        if low in ("/skins", "/skinstudio") or low.startswith("/skinstudio "):
            self.open_skins(text.split(" ", 1)[1].strip().strip('"') if " " in text.strip() else None)
            return
        if low == "/new":
            self.new_chat()
            return
        if low == "/panel":
            self.toggle_right_panel()
            return
        if self.streaming:
            self.pending.append(text)
            self.toast("Queued: runs after this reply")
            return
        if self._welcome:
            self.tr.clear()
            self._welcome = False
        self.tr.add_user(text)
        self.cur = Msg("assistant")
        self.msgs.append(self.cur)
        self.tr.start_assistant(self.cur, self.name)
        self.tr.scroll_end()
        self.streaming = True
        self.gen += 1
        self._last_render = 0.0
        self.send_btn.configure(text=" Stop"); self.send_btn.set_icon("stop")
        self.send_btn.set_kind("danger")
        threading.Thread(target=self._chat_thread, args=(self.gen, self.conv_id, text),
                         name="kaiyou-chat", daemon=True).start()

    def _on_event(self, ev):
        t = ev.get("type")
        cur = self.cur
        if t == "meta":
            if ev.get("conv_id") is not None:
                self.conv_id = ev["conv_id"]
        elif t == "token" and cur is not None:
            cur.raw += ev.get("text", "")
            cur.dirty = True
        elif t == "done" and cur is not None:
            cur.mid = ev.get("message_id")
        elif t == "error" and cur is not None:
            cur.error = (cur.error + " " if cur.error else "") + str(ev.get("text", "error"))
            cur.dirty = True

    def _finish_reply(self, stopped=False):
        cur = self.cur
        self.streaming = False
        self.send_btn.configure(text=" Send"); self.send_btn.set_icon("workspace-send")
        self.send_btn.set_kind("accent")
        if cur is not None:
            stick = self.tr.at_bottom()
            if stopped:
                cur.error = cur.error or "stopped"
            if not cur.raw and not cur.error:
                cur.error = "no reply"
            self.tr.render_body(cur, streaming=False)
            if cur.raw:
                self.tr.add_actions(cur)
            if stick:
                self.tr.scroll_end()
        self.cur = None
        self.refresh_convs()
        self.refresh_status()
        if self.pending:
            nxt = self.pending.pop(0)
            self.root.after(50, lambda: self.send(nxt))

    def stop(self):
        if not self.streaming:
            return
        try:
            self.svc.stop()
        except Exception:
            pass
        self.gen += 1  # ignore whatever the old stream still sends
        self.pending.clear()
        self._finish_reply(stopped=True)

    def new_chat(self):
        if self.streaming:
            self.stop()
        self.conv_id = None
        self.msgs.clear()
        self.show_welcome()
        self.conv_list.selection_clear(0, "end")
        self.title_lbl.configure(text="New chat")
        self._set_details("New chat", "This conversation has not started yet.")
        self._focus_input()

    def show_welcome(self):
        self.tr.welcome(self.name)
        self._welcome = True

    def load_conversation(self, conv_id):
        if self.streaming:
            self.stop()
        self.bg(self.svc.conversation, conv_id, then=self._show_conv)

    def _show_conv(self, conv):
        if not conv:
            return
        self.conv_id = conv.get("id")
        self.title_lbl.configure(text=conv.get("title") or "Chat")
        self._show_conversation_details(conv)
        self.tr.clear()
        self._welcome = False
        self.msgs.clear()
        for m in conv.get("messages", []):
            if m.get("role") == "user":
                self.tr.add_user(m.get("content", ""))
            else:
                msg = Msg("assistant", m.get("content", ""), m.get("id"), m.get("rating") or 0)
                self.msgs.append(msg)
                self.tr.start_assistant(msg, self.name)
                self.tr.render_body(msg)
                self.tr.add_actions(msg)
        self.tr.scroll_end()

    # message actions
    def rate(self, msg: Msg, rating: int):
        if msg.mid is None:
            return
        note = ""
        if rating < 0:
            note = ask_text(self.root, "Feedback", "What was wrong? (optional, helps KaiYou learn)", font=self.fonts["ui"])
            if note is None:
                return
        msg.rating = rating
        self.tr.mark_rating(msg)
        self.bg(self.svc.feedback, msg.mid, rating, note,
                then=lambda _r: self.toast("Thanks! KaiYou will learn from that."))

    def save_note(self, msg: Msg):
        self.bg(self.svc.add_item, "note", msg.raw,
                then=lambda _r: (self.toast("Saved to Notes"), self.refresh_status(), self._reload_if("note")))

    def copy_text(self, text: str, toast="Copied"):
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.toast(toast)

    # ------------------------------------------------------------ input / palette
    def _on_return(self, e):
        if self._pal_open and self._pal_items:
            self._pal_accept(send_if_complete=True)
            return "break"
        self.send()
        return "break"

    def _on_tab(self, e):
        if self._pal_open and self._pal_items:
            self._pal_accept(send_if_complete=False)
        return "break"

    def _on_arrow(self, d):
        if self._pal_open and self._pal_items:
            lb = self.pal_list
            cur = (lb.curselection() or (0,))[0]
            new = max(0, min(len(self._pal_items) - 1, cur + d))
            lb.selection_clear(0, "end")
            lb.selection_set(new)
            lb.see(new)
            return "break"
        # history recall while the box is a single line
        try:
            single = self.inp.count("1.0", "end", "displaylines")[0] <= 1
        except Exception:
            single = True
        if single and self.history:
            if d < 0:
                self._hist_i = len(self.history) - 1 if self._hist_i is None else max(0, self._hist_i - 1)
            elif self._hist_i is not None:
                self._hist_i += 1
                if self._hist_i >= len(self.history):
                    self._hist_i = None
                    self._set_input("")
                    return "break"
            else:
                return None
            self._set_input(self.history[self._hist_i])
            return "break"
        return None

    def _on_input_change(self, e=None):
        if e is not None and getattr(e, "keysym", "") in ("Up", "Down", "Return", "Tab", "Escape"):
            return
        self._autogrow()
        self._update_palette()

    def _autogrow(self):
        if self._input_text():
            self.input_hint.place_forget()
        else:
            self.input_hint.place(x=13, rely=0.5, anchor="w")
        try:
            lines = self.inp.count("1.0", "end", "displaylines")[0]
        except Exception:
            lines = 1
        h = max(1, min(8, lines or 1))
        if int(self.inp.cget("height")) != h:
            self.inp.configure(height=h)

    def _update_palette(self):
        txt = self._input_text()
        if not txt.startswith("/") or any(c.isspace() for c in txt):
            self._hide_palette()
            return
        q = txt.lower()
        pre = [c for c in self.commands if c["cmd"].lower().startswith(q)]
        sub = [c for c in self.commands if c not in pre and
               (q[1:] in c["cmd"].lower() or q[1:] in c.get("desc", "").lower())]
        items = (pre + sub)[:40]
        if not items:
            self._hide_palette()
            return
        self._pal_items = items
        lb = self.pal_list
        lb.delete(0, "end")
        for c in items:
            lb.insert("end", f"  {c.get('usage') or c['cmd']}  —  {c.get('desc', '')}")
        lb.configure(height=min(8, len(items)))
        lb.selection_set(0)
        lb.see(0)
        if not self._pal_open:
            self.pal.place(in_=self.input_wrap, relx=0, rely=0, x=0, y=-6, anchor="sw", relwidth=1)
            self.pal.lift()
            self._pal_open = True

    def _hide_palette(self):
        if self._pal_open:
            self.pal.place_forget()
            self._pal_open = False

    def open_palette_button(self):
        if not self._input_text().strip():
            self._set_input("/")
        self._focus_input()
        self._update_palette()

    def _pal_accept(self, send_if_complete=False):
        if not self._pal_items:
            return
        sel = self.pal_list.curselection()
        c = self._pal_items[sel[0] if sel else 0]
        if c["cmd"] == "/panel":
            self.toggle_right_panel()
            self._set_input("")
            self._hide_palette()
            return "break"
        usage = c.get("usage") or c["cmd"]
        takes_args = len(usage.split()) > 1
        if send_if_complete and not takes_args:
            self._set_input(c["cmd"])
            self._hide_palette()
            self.send()
            return
        self._set_input(c["cmd"] + (" " if takes_args else ""))
        self._hide_palette()
        self._focus_input()

    def _set_commands(self, cmds):
        seen, out = set(), []
        for c in list(cmds or []) + LOCAL_COMMANDS:
            if isinstance(c, dict) and c.get("cmd") and c["cmd"] not in seen:
                seen.add(c["cmd"])
                out.append(c)
        rank = {g: i for i, g in enumerate(GROUP_ORDER)}
        out.sort(key=lambda c: rank.get(c.get("group"), len(GROUP_ORDER) - 1.5))  # stable; unknown before Plugins
        self.commands = out

    def _escape(self):
        if self._pal_open:
            self._hide_palette()

    # ------------------------------------------------------------ sidebar
    def toggle_sidebar(self, show: bool | None = None):
        show = (not self.sidebar_on) if show is None else show
        self.sidebar_on = show
        self._auto_hidden = False
        if show:
            self.sidebar.grid()
        else:
            self.sidebar.grid_remove()
        self._sync_right_panel_visibility()

    def toggle_right_panel(self, show: bool | None = None):
        show = (not self.right_panel_on) if show is None else bool(show)
        self.right_panel_on = show
        self._right_auto_hidden = False
        if show:
            self.right_panel.grid()
            self.right_panel_splitter.grid()
            self._apply_right_panel_width()
            self._sync_right_panel_visibility()
        else:
            self.right_panel.grid_remove()
            self.right_panel_splitter.grid_remove()

    def _on_root_resize(self, e):
        if e.widget is not self.root:
            return
        if not self.hosted:
            try:
                if self.root.state() == "normal":
                    self._normal_geo = self.root.geometry()
            except tk.TclError:
                return
        if self.sidebar_w is not None:
            self._apply_sidebar_width()
        if (e.width < 700) != getattr(self, "_narrow", None) or e.width // 60 != getattr(self, "_wbucket", None):
            self._narrow = e.width < 700
            self._wbucket = e.width // 60
            self._apply_status(self.status_data)
        if e.width < 640 and self.sidebar_on and not self._auto_hidden:
            self.sidebar.grid_remove()
            self.sidebar_on = False
            self._auto_hidden = True
        elif e.width >= 720 and self._auto_hidden:
            self.sidebar.grid()
            self.sidebar_on = True
            self._auto_hidden = False
        self._sync_right_panel_visibility(e.width)

    def show_tab(self, kind):
        self.kind = kind
        if kind is None:
            self._set_details("Details", "Select a conversation to inspect it.")
        elif kind == "activity":
            self._set_details("Details", "Activity details are available for chats and saved items.")
        else:
            self._set_details("Details", f"Select a {dict(KINDS)[kind].lower()} item to inspect it.")
        self.sidebar_title.configure(text={None: "Recent chats", "activity": "Recent activity", **dict(KINDS)}[kind])
        for k, b in self.tab_btns.items():
            b.set_kind("tabon" if k == kind else "tab")
        for p in (self.chat_panel, self.item_panel, self.act_panel):
            p.pack_forget()
        if kind is None:
            self.chat_panel.pack(fill="both", expand=True)
            self.refresh_convs()
        elif kind == "activity":
            self.act_panel.pack(fill="both", expand=True)
            self.refresh_activity()
        else:
            self.item_panel.pack(fill="both", expand=True)
            label = dict(KINDS)[kind]
            self.search.ph = f"Search {label.lower()}…"
            self.add_entry.ph = "+ Add " + {"memory": "a memory", "idea": "an idea", "note": "a note",
                                            "todo": "a todo"}[kind] + " (Enter)"
            self.search.clear()
            self.add_entry.clear()
            self.item_hint.configure(text=self._item_hint_text(kind))
            self.reload_items()

    def _conv_loading_placeholder(self, on):
        """Show the shared skeleton bars under the chat list while the first load is running; off removes it."""
        if on and self._conv_skeleton is None:
            try:
                from kaiyou import skeletons
                skel = skeletons.Skeleton(self._conv_wrap, self.colors, bg=PANEL)
                skel.frame.pack(fill="x", side="bottom")
                self._conv_skeleton = skel
            except Exception:
                self._conv_skeleton = None
        elif not on and self._conv_skeleton is not None:
            try:
                self._conv_skeleton.stop()
            except Exception:
                pass
            self._conv_skeleton = None

    def refresh_convs(self):
        if not self.convs and self.conv_list.size() == 0:
            self._list_note(self.conv_list, "Loading chats…")
            self._conv_loading_placeholder(True)
        self.bg(self.svc.conversations, then=self._fill_convs,
                err=lambda e: self._list_note(self.conv_list, "Couldn't load chats. Try again in a moment."))

    @staticmethod
    def _list_note(lb, text):
        """One muted line in a list: loading, empty or error text."""
        lb.delete(0, "end")
        lb.insert("end", "  " + text)
        lb.itemconfigure(0, fg=MUTED)

    def _fill_convs(self, convs):
        self._conv_loading_placeholder(False)
        self.convs = list(convs or [])
        lb = self.conv_list
        lb.delete(0, "end")
        sel = None
        for i, c in enumerate(self.convs):
            lb.insert("end", "  " + (c.get("title") or "Untitled").replace("\n", " ")[:60])
            if c.get("id") == self.conv_id:
                sel = i
                self.title_lbl.configure(text=c.get("title") or "Chat")
        if sel is not None:
            lb.selection_set(sel)
            lb.see(sel)
            self._show_conversation_details(self.convs[sel])
        if not self.convs:
            self._list_note(lb, "No chats yet. Type below to start one.")

    def _sel(self, lb):
        s = lb.curselection()
        return s[0] if s else None

    def _conv_clicked(self, e=None):
        i = self._sel(self.conv_list)
        if i is None or i >= len(self.convs):
            return
        cid = self.convs[i].get("id")
        self._show_conversation_details(self.convs[i])
        if cid != self.conv_id or self._welcome:
            self.load_conversation(cid)
        if self.root.winfo_width() < 640:
            self.toggle_sidebar(False)
            self._auto_hidden = True

    def _conv_menu(self, e):
        i = self.conv_list.nearest(e.y)
        if i < 0 or i >= len(self.convs):
            return
        m = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TEXT, activebackground=ACCENT_BG, activeforeground=TEXT, bd=0)
        m.add_command(label="Open", command=lambda: self.load_conversation(self.convs[i]["id"]))
        m.add_command(label="Delete chat…", command=lambda: self._conv_delete(i))
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _conv_delete(self, i, confirm=True):
        if i is None or i >= len(self.convs):
            return
        c = self.convs[i]
        if confirm and not ask_yes(self.root, "Delete chat",
                                   f"Delete “{c.get('title') or 'Untitled'}”? This can't be undone.",
                                   font=self.fonts["ui"]):
            return
        if c.get("id") == self.conv_id:
            self.new_chat()
        self.bg(self.svc.delete_conversation, c["id"],
                then=lambda _r: (self.refresh_convs(), self.toast("Chat deleted")))

    # items
    def _reload_if(self, kind):
        if self.kind == kind:
            self.reload_items()

    def reload_items(self):
        if self.kind is None:
            return
        kind = self.kind
        if self.item_list.size() == 0:
            self._list_note(self.item_list, "Loading…")
        self.bg(self.svc.items, kind, self.search.value().strip(), then=lambda r, k=kind: self._fill_items(k, r),
                err=lambda e, k=kind: self._items_failed(k))

    def _items_failed(self, kind):
        if kind == self.kind:
            self._list_note(self.item_list, "Couldn't load this list.")
            self.item_hint.configure(text="Couldn't load this list. Check the status bar, then switch tabs to try again.")

    def _fill_items(self, kind, items):
        if kind != self.kind:
            return
        self.items = list(items or [])
        lb = self.item_list
        y = lb.yview()[0]
        lb.delete(0, "end")
        for it in self.items:
            txt = (it.get("text") or "").replace("\n", " ")
            txt = (("[x] " if it.get("done") else "[ ] ") if kind == "todo" else "  ") + txt
            lb.insert("end", txt[:200])
            if kind == "todo" and it.get("done"):
                lb.itemconfigure("end", fg=MUTED)
        hint = self._item_hint_text(kind)
        if not self.items:
            if self.search.value():
                self._list_note(lb, "No matches")
                hint = "Nothing matches your search. Clear the search box to see everything."
            else:
                self._list_note(lb, "Nothing here yet")
                hint = "Nothing here yet. Type in the box below and press Enter to add one."
        self.item_hint.configure(text=hint)
        self._show_item_details(None)
        lb.yview_moveto(y)

    @staticmethod
    def _item_hint_text(kind):
        return ("Double-click to edit · Del deletes"
                + (" · Space or click the box to tick" if kind == "todo" else ""))

    def _cur_item(self, idx=None):
        i = self._sel(self.item_list) if idx is None else idx
        if i is None or i >= len(self.items):
            return None
        return self.items[i]

    def add_item(self):
        text = self.add_entry.value().strip()
        if not text or self.kind is None:
            return "break"
        self.add_entry.delete(0, "end")
        self.bg(self.svc.add_item, self.kind, text, then=lambda _r: (self.reload_items(), self.refresh_status()))
        return "break"

    def edit_item(self):
        it = self._cur_item()
        if not it:
            return "break"
        new = ask_text(self.root, "Edit", f"Edit {it.get('kind') or 'item'}:", it.get("text", ""),
                       multiline=len(it.get("text", "")) > 60, font=self.fonts["ui"])
        if new is not None and new.strip() and new != it.get("text"):
            self.bg(self.svc.update_item, it["id"], new.strip(), None, then=lambda _r: self.reload_items())
        return "break"

    def delete_item(self):
        it = self._cur_item()
        if not it:
            return "break"
        kind, text, done = it.get("kind") or self.kind, it.get("text", ""), it.get("done")

        def undo():
            def readd():
                new = self.svc.add_item(kind, text)
                if done and isinstance(new, dict) and new.get("id") is not None:
                    self.svc.update_item(new["id"], None, True)
            self.bg(readd, then=lambda _r: (self.reload_items(), self.refresh_status(), self.toast("Restored")))
        self.bg(self.svc.delete_item, it["id"], then=lambda _r: (
            self.reload_items(), self.refresh_status(), self.toast("Deleted · click to undo", action=undo, ms=7000)))
        return "break"

    def toggle_item(self, idx=None):
        it = self._cur_item(idx)
        if not it or self.kind != "todo":
            return
        self.bg(self.svc.update_item, it["id"], None, not it.get("done"),
                then=lambda _r: (self.reload_items(), self.refresh_status()))

    def _item_click(self, e):
        if self.kind == "todo" and e.x < 24:
            i = self.item_list.nearest(e.y)
            self.root.after(1, lambda: self.toggle_item(i))

    def _item_menu(self, e):
        i = self.item_list.nearest(e.y)
        if i < 0 or i >= len(self.items):
            return
        self.item_list.selection_clear(0, "end")
        self.item_list.selection_set(i)
        it = self.items[i]
        m = tk.Menu(self.root, tearoff=0, bg=PANEL, fg=TEXT, activebackground=ACCENT_BG, activeforeground=TEXT, bd=0)
        m.add_command(label="Ask KaiYou about this", command=lambda: self.fill_input(it.get("text", "")))
        m.add_command(label="Edit…", command=self.edit_item)
        if self.kind == "todo":
            m.add_command(label="Mark undone" if it.get("done") else "Mark done", command=lambda: self.toggle_item(i))
        m.add_command(label="Copy", command=lambda: self.copy_text(it.get("text", "")))
        m.add_separator()
        m.add_command(label="Delete", command=self.delete_item)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    # ------------------------------------------------------------ status / alerts / toast
    def refresh_status(self):
        self.bg(self.svc.status, then=self._apply_status,
                err=lambda e: self._apply_status({"ok": False, "ollama": False}))

    def _status_tick(self):
        if self._closed:
            return
        try:
            if self.root.winfo_toplevel().state() != "iconic" and (not self.hosted or self.root.winfo_viewable()):
                self.refresh_status()
        except tk.TclError:
            pass
        self._status_job = self.root.after(15000, self._status_tick)

    def _apply_status(self, s):
        s = s or {}
        self.status_data = s
        on = bool(s.get("ollama"))
        self.st_dot.configure(fg=GOOD if on else BAD)
        model = s.get("model") or "?"
        self.st_model.configure(text=(f"Ollama online · {model}" if on else
                                      f"Ollama offline · {model}" + ("" if getattr(self, "_narrow", False) else " · start Ollama to chat"))
                                + ("  · learning…" if s.get("learning") else ""))
        if s.get("lite"):
            if not self.st_lite.winfo_ismapped():
                self.st_lite.pack(side="left", padx=(6, 0), after=self.st_model)
        else:
            self.st_lite.pack_forget()
        try:
            na = int(s.get("alerts") or 0)
        except (TypeError, ValueError):
            na = 0
        if na > 0:
            self.st_alerts.configure(text=f"Alerts: {na}")
            if not self.st_alerts.winfo_ismapped():
                self.st_alerts.pack(side="left", padx=(8, 0), after=self.st_lite if s.get("lite") else self.st_model)
        else:
            self.st_alerts.pack_forget()
        wo = s.get("working_on")
        # the right-hand text only gets what room is left; in a very narrow window it is left out, not half cut off
        room = min(90, (self.root.winfo_width() - 360) // 7) if self.root.winfo_width() > 1 else 90
        if wo and room >= 14:
            self.st_work.configure(text=f"● {wo}"[:room])
        else:
            self.st_work.configure(text="")
        c = s.get("counts") or {}
        if self.root.winfo_width() < 700:
            c = {}  # narrow window: keep the bar to dot, model, alerts and activity
        self.st_counts.configure(text=f"Memory {c.get('memory', 0)} · Ideas {c.get('idea', 0)} · "
                                      f"Notes {c.get('note', 0)} · Todos {c.get('todo', 0)}" if c else "")
        if s.get("name"):
            self.name = s["name"]
        for k, label in KINDS:
            n = c.get(k)
            self.tab_btns[k].configure(text=f"{label} {n}" if n else label)

    def refresh_activity(self):
        """Live feed; polls every 3 s only while the Activity tab is visible."""
        if self._closed:
            return
        if self._act_job:
            self.root.after_cancel(self._act_job)
            self._act_job = None
        if self.kind != "activity":
            return
        self._act_job = self.root.after(3000, self.refresh_activity)
        if self._act_pending or not self.sidebar_on or not self.root.winfo_viewable():
            return
        fn = getattr(self.svc, "activity", None)
        if not callable(fn):
            self._fill_activity([])
            return
        if not self.act_text.get("1.0", "end-1c").strip():
            self._act_note("Loading activity…")
        self._act_pending = True
        self.bg(fn, 100, then=self._activity_done, err=lambda e: self._activity_done([], failed=True))

    def _activity_done(self, rows, failed=False):
        self._act_pending = False
        if self._closed or self.kind != "activity" or not self.sidebar_on or not self.root.winfo_viewable():
            return
        if failed:
            self._act_note("Couldn't load activity. It retries while this tab is open.")
        else:
            self._fill_activity(rows)

    def _act_note(self, text):
        t = self.act_text
        t.configure(state="normal")
        t.delete("1.0", "end")
        t.insert("end", text, "time")
        t.configure(state="disabled")

    def _fill_activity(self, rows):
        t = self.act_text
        y = t.yview()[0]
        t.configure(state="normal")
        t.delete("1.0", "end")
        if not rows:
            t.insert("end", "Nothing yet. KaiYou's background learning and tasks show up here.", "time")
        for r in rows or []:
            ts = r.get("time")
            if isinstance(ts, (int, float)):
                ts = time.strftime("%H:%M:%S", time.localtime(ts))
            t.insert("end", f"{ts or ''}  ", "time", f"{r.get('source') or ''}  ", "src",
                     f"{r.get('text') or ''}\n", ())
        t.configure(state="disabled")
        t.yview_moveto(y)

    def show_alerts(self):
        fn = getattr(self.svc, "alerts", None)
        if not callable(fn):
            self.toast("No alerts")
            return

        def shown(alerts):
            alerts = list(alerts or [])
            if self._welcome:
                self.tr.clear()
                self._welcome = False
            if not alerts:
                self.tr.add_sys("No alerts right now.")
            else:
                self.tr.add_alerts(alerts, self.dismiss_alert)
            self.tr.scroll_end()
        self.bg(fn, then=shown)

    def dismiss_alert(self, alert):
        fn = getattr(self.svc, "dismiss_alert", None)
        if not callable(fn):
            return
        self.bg(fn, alert.get("id"), then=lambda _r: (self.toast("Alert dismissed"), self.refresh_status()))

    def toast(self, text, ms=3500, action=None):
        self._toast_action = action
        self.st_toast.configure(text=text, fg=ACCENT_HI if action is None else LINK)
        if self._toast_job:
            self.root.after_cancel(self._toast_job)
        self._toast_job = self.root.after(ms, self._toast_clear)

    def _toast_clear(self):
        self._toast_job = None
        self._toast_action = None
        self.st_toast.configure(text="")

    def _toast_click(self, e=None):
        a = self._toast_action
        if a:
            self._toast_clear()
            a()

    # ------------------------------------------------------------ settings
    def open_settings(self):
        if self._settings_win is not None and self._settings_win.winfo_exists():
            self._settings_win.lift()
            return self._settings_win
        f = self.fonts
        top = self._settings_win = _dialog(self.root, "KaiYou settings")
        top.resizable(True, True)
        s = dict(self.settings)
        try:
            s.update(self.svc.settings() or {})
        except Exception:
            pass
        tk.Label(top, text="Settings", bg=PANEL, fg=ACCENT, font=f["h2"], anchor="w").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        rows: dict = {}

        def label(r, text):
            tk.Label(top, text=text, bg=PANEL, fg=SOFT, font=f["ui"], anchor="w", justify="left").grid(
                row=r, column=0, sticky="nw", pady=4, padx=(0, 10))

        def entry(r, key, text, val, hint=""):
            label(r, text)
            e = PEntry(top, hint, font=f["ui"], width=40)
            if val not in (None, ""):
                e.set_value(str(val))
            e.grid(row=r, column=1, sticky="ew", pady=4, ipady=2)
            rows[key] = e

        def box(r, key, text, val, h=3):
            label(r, text)
            t = tk.Text(top, height=h, width=40, bg=PANEL2, fg=TEXT, insertbackground=TEXT, relief="flat",
                        wrap="word", font=f["ui"], highlightthickness=1, highlightbackground=BORDER,
                        highlightcolor=ACCENT)
            t.insert("1.0", val or "")
            t.grid(row=r, column=1, sticky="nsew", pady=4)
            rows[key] = t

        entry(1, "name", "Assistant name", s.get("name", "KaiYou"))
        box(2, "personality", "Personality", s.get("personality", ""), 3)
        entry(3, "model", "Model", s.get("model", ""), "e.g. qwen3.5-9b-agent")
        entry(4, "lite_model", "Lite model", s.get("lite_model", ""), "small, fast model")
        lite = tk.BooleanVar(value=bool(s.get("lite")))
        tk.Checkbutton(top, text="Lite mode (smaller model, less RAM/VRAM)", variable=lite, bg=PANEL, fg=TEXT,
                       selectcolor=PANEL2, activebackground=PANEL, activeforeground=TEXT, font=f["ui"],
                       highlightthickness=0, bd=0).grid(row=5, column=1, sticky="w", pady=4)
        entry(6, "keep_alive", "Keep model loaded", s.get("keep_alive", ""), "e.g. 5m (0 = unload right away)")
        entry(7, "num_ctx", "Context size", s.get("num_ctx", ""), "e.g. 4096")
        wf = s.get("watch_folders") or []
        box(8, "watch_folders", "Watch folders\n(one per line)",
            "\n".join(wf if isinstance(wf, list) else [str(wf)]), 4)

        def add_folder():
            d = filedialog.askdirectory(parent=top, title="Folder for KaiYou to learn from")
            if d:
                t = rows["watch_folders"]
                cur = t.get("1.0", "end-1c").rstrip()
                t.delete("1.0", "end")
                t.insert("1.0", (cur + "\n" if cur else "") + os.path.normpath(d))
        FlatButton(top, "Add folder…", add_folder, "ghost", font=f["small"], icon="plus").grid(row=9, column=1, sticky="w")
        top.grid_columnconfigure(1, weight=1)

        # ---- About you: optional, used to tailor answers (first-run setup fills it; any user, any interests)
        tk.Label(top, text="About you (optional)", bg=PANEL, fg=ACCENT, font=f["h3"], anchor="w").grid(
            row=18, column=0, columnspan=2, sticky="w", pady=(14, 2))
        entry(19, "user_name", "Your name", s.get("user_name", ""), "what KaiYou calls you")
        entry(20, "user_interests", "Your interests", s.get("user_interests", ""), "e.g. photography, Python, music")
        entry(21, "tone", "Answer style", s.get("tone", ""), "e.g. short and direct")

        # ---- Appearance: readable at any size, any accent
        gcfg = dict(self.settings.get("gui") or {})
        tk.Label(top, text="Appearance", bg=PANEL, fg=ACCENT, font=f["h3"], anchor="w").grid(
            row=10, column=0, columnspan=2, sticky="w", pady=(14, 2))
        label(11, "Text and UI size")
        cur_scale = float(gcfg.get("ui_scale") or 1.0)
        scale_var = tk.StringVar(value=min(UI_SCALES, key=lambda x: abs(x[1] - cur_scale))[0])
        ttk.Combobox(top, textvariable=scale_var, values=[n for n, _ in UI_SCALES], state="readonly",
                     width=22, font=f["ui"]).grid(row=11, column=1, sticky="w", pady=4)
        label(12, "Accent color")
        accent_var = tk.StringVar(value=gcfg.get("accent") or "Orange")
        acc_row = tk.Frame(top, bg=PANEL)
        acc_row.grid(row=12, column=1, sticky="w", pady=4)
        swatches = {}

        def pick_accent(name):
            accent_var.set(name)
            for n, sw in swatches.items():
                sw.configure(highlightbackground=TEXT if n == name else PANEL)
        for name, (col, _hi, _bg) in ACCENTS.items():
            sw = tk.Frame(acc_row, bg=col, width=22, height=22, highlightthickness=2, highlightcolor=LINK,
                          cursor="hand2", takefocus=1)
            sw.pack(side="left", padx=(0, 6))
            sw.bind("<ButtonRelease-1>", lambda e, n=name: pick_accent(n))
            for key in ("<Return>", "<space>"):  # reachable and choosable from the keyboard
                sw.bind(key, lambda e, n=name: (pick_accent(n), "break")[1])
            self._button_tip(sw, name)
            swatches[name] = sw
        pick_accent(accent_var.get())
        label(13, "Theme")
        theme_names = [n for n, _v in theme.THEMES]
        cur_theme = str(gcfg.get("theme") or "dark").lower()
        theme_var = tk.StringVar(value=next((n for n, v in theme.THEMES if v == cur_theme), "Dark"))
        ttk.Combobox(top, textvariable=theme_var, values=theme_names, state="readonly", width=22,
                     font=f["ui"]).grid(row=13, column=1, sticky="w", pady=4)
        tk.Label(top, text="Text size changes right away; the theme and a new accent color show after KaiYou "
                 "restarts. System follows your operating system's light or dark setting.",
                 bg=PANEL, fg=MUTED, font=f["small"], anchor="w", justify="left", wraplength=420).grid(
            row=14, column=1, sticky="w")
        rows["_appearance"] = (scale_var, accent_var, theme_var)

        # ---- Hardware: works with NVIDIA, AMD, Intel or no GPU; re-checked every start, so upgrades just work
        tk.Label(top, text="Hardware", bg=PANEL, fg=ACCENT, font=f["h3"], anchor="w").grid(
            row=15, column=0, columnspan=2, sticky="w", pady=(14, 2))
        label(16, "Video encoder")
        enc_names = {"auto": "Auto (best GPU found)", "nvidia": "NVIDIA NVENC", "amd": "AMD AMF",
                     "intel": "Intel Quick Sync", "cpu": "CPU only (most compatible)"}
        enc_var = tk.StringVar(value=enc_names.get(str(s.get("video_encoder") or "auto"), enc_names["auto"]))
        ttk.Combobox(top, textvariable=enc_var, values=list(enc_names.values()), state="readonly", width=26,
                     font=f["ui"]).grid(row=16, column=1, sticky="w", pady=4)
        hw_lbl = tk.Label(top, text="Checking which GPU encoders work on this PC...", bg=PANEL, fg=MUTED,
                          font=f["small"], anchor="w", justify="left", wraplength=420)
        hw_lbl.grid(row=17, column=1, sticky="w")
        rows["_encoder"] = (enc_var, {v: k for k, v in enc_names.items()})

        def hw_report():
            from kaiyou import hwenc
            av = hwenc.available()
            found = sorted({v for vs in av.values() for v in vs})
            txt = ("Working GPU encoders: " + ", ".join(hwenc.LABEL[v] for v in found)
                   + (" (AV1 too)" if av.get("av1") else "")) if found else "No GPU encoder found - exports use the CPU."
            try:
                from kaiyou import hwprofile
                txt += "\n" + hwprofile.summary()
            except Exception:
                pass
            return txt

        def show_hw(txt):
            if hw_lbl.winfo_exists():
                hw_lbl.configure(text=txt)
        self.bg(hw_report, then=show_hw, err=lambda e: show_hw("Couldn't check the GPU encoders (is ffmpeg installed?)"))

        def save(_e=None):
            part = {k: rows[k].value().strip() for k in ("name", "model", "lite_model", "keep_alive",
                                                         "user_name", "user_interests", "tone")}
            part = {k: v for k, v in part.items() if v}
            part["personality"] = rows["personality"].get("1.0", "end-1c").strip()
            ctx = rows["num_ctx"].value().strip()
            if ctx:
                try:
                    part["num_ctx"] = int(ctx)
                except ValueError:
                    self.toast("Context size must be a number")
                    return
            part["lite"] = bool(lite.get())
            part["watch_folders"] = [ln.strip() for ln in rows["watch_folders"].get("1.0", "end-1c").splitlines()
                                     if ln.strip()]
            sv, av, tv = rows["_appearance"]
            new_scale = dict(UI_SCALES).get(sv.get(), 1.0)
            g = dict(self.settings.get("gui") or {})
            g.update(self.gui_state(), ui_scale=new_scale, accent=av.get(),
                     theme=dict(theme.THEMES).get(tv.get(), "dark"))
            part["gui"] = g
            try:
                from kaiyou import learn
                learn.note("ui", "settings", True, scale=new_scale, accent=av.get(), theme=tv.get())
            except Exception:
                pass
            self.settings["gui"] = g
            self.rescale(new_scale)
            ev, back = rows["_encoder"]
            part["video_encoder"] = back.get(ev.get(), "auto")

            def done(res):
                if isinstance(res, dict):
                    self.settings.update(res)
                self.name = part.get("name") or self.name
                self.toast("Settings saved")
                self.refresh_status()
            self.bg(self.svc.update_settings, part, then=done)
            top.destroy()

        btns = tk.Frame(top, bg=PANEL)
        btns.grid(row=22, column=0, columnspan=2, sticky="e", pady=(12, 0))
        uikit.pack_buttons(FlatButton(btns, "Save", save, "accent", font=f["ui_b"]),
                           FlatButton(btns, "Cancel", top.destroy, "ghost", font=f["ui"]))
        top.bind("<Escape>", lambda e: top.destroy())
        uikit.accel(top, "Return", save)
        top._save = save  # used by tests
        top._rows = rows
        _center(top, self.root)
        return top

    # ------------------------------------------------------------ files
    def analyze_file(self):
        paths = filedialog.askopenfilenames(parent=self.root, title="Attach text to chat or analyze other files")
        if paths:
            self.import_files(paths)

    def import_files(self, paths):
        paths = [p for p in paths if p and os.path.isfile(p)]
        if not paths:
            self.toast("Only files can be analyzed (not folders)")
            return
        self.toast(f"Importing {len(paths)} file(s)…")

        from kaiyou import brief, markdown_import

        def go():
            return [p if os.path.splitext(p)[1].lower() in markdown_import.EXTENSIONS
                    else self.svc.import_file(p) for p in paths]
        self.bg(go, then=lambda dests: [self.send(brief.attachment(d)) for d in (dests or []) if d])

    # ------------------------------------------------------------ timers
    @staticmethod
    def parse_duration(s: str) -> float | None:
        s = s.strip().lower()
        if not s:
            return None
        m = re.fullmatch(r"(\d+):(\d{1,2})(?::(\d{1,2}))?", s)
        if m:
            a, b, c = m.groups()
            return int(a) * 3600 + int(b) * 60 + int(c) if c else int(a) * 60 + int(b)
        if re.fullmatch(r"\d+(\.\d+)?", s):
            return float(s) * 60  # bare number = minutes
        m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)\s*h(?:ours?|rs?)?)?\s*(?:(\d+(?:\.\d+)?)\s*m(?:in(?:ute)?s?)?)?\s*"
                         r"(?:(\d+(?:\.\d+)?)\s*s(?:ec(?:ond)?s?)?)?", s)
        if m and any(m.groups()):
            h, mi, se = (float(x) if x else 0.0 for x in m.groups())
            return h * 3600 + mi * 60 + se
        return None

    # ------------------------------------------------------------ icon rail
    RAIL = [
        ("chat", "Chat", "chat"), ("workspace-dashboard", "Learning Dashboard", "dashboard"),
        ("editor", "Editor - video, photo, audio, export presets", "editor"),
        ("create", "Create - images, video, 3D (local, no credits)", "type:/image "),
        ("cube", "3D Model - describe it, Blender builds it", "type:/model3d "),
        ("skins", "Skin Studio - CS2 weapon finishes", "skins"),
        ("music", "FL Companion - music helper", "/studio"), ("craft", "Craft Apps - FilmCraft, PhotoCraft...", "/craft"),
        ("doctor", "PC Doctor - find problems", "/doctor"), ("optimize", "Optimize - proven speed-ups", "/optimize"),
        ("clean", "Clean Up - temp files", "/clean"), ("sort", "Sort Downloads (preview first)", "/autosort now"),
        ("absorb", "Absorb - add inbox files to memory", "/absorb"), ("research", "Research the web", "type:/research "),
        ("undo", "Changes - see and undo what KaiYou changed", "/changes"),
    ]

    def _build_rail(self, r):
        from kaiyou import icons
        rail = self.rail = tk.Frame(r, bg=PANEL2, width=max(52, round(56 * UI_SCALE)))
        rail.grid(row=0, column=0, sticky="nsw")
        rail.grid_propagate(False)
        rail.pack_propagate(False)
        r.grid_columnconfigure(0, minsize=int(rail.cget("width")))
        self._rail_tip = None
        px = icons.size(24)

        keys = {"chat": "k", "dashboard": "d", "editor": "e", "settings": "comma"}

        def make(icon, tip, action, side="top"):
            button = FlatButton(rail, tip, lambda: (self._hide_tip(), self._rail_action(action)), "rail",
                                font=self.fonts["small_b"], icon=icon, icon_px=px, compound="none", padx=4, pady=4)
            button.pack(side=side, pady=1, padx=4, fill="x")
            self._button_tip(button, tip, key=keys.get(action))
            return button
        self._rail_bottom = make("settings", "Settings", "settings", side="bottom")  # first, so it keeps its place in a short window
        self._rail_top = [make(icon, tip, action) for icon, tip, action in self.RAIL]
        self._rail_shown = len(self._rail_top)
        rail.bind("<Configure>", self._fit_rail)

    def _fit_rail(self, event):
        """In a short window show as many rail buttons as fit (the rest stay reachable from the command palette)
        instead of letting the bottom ones be cut off."""
        room = event.height - (self._rail_bottom.winfo_reqheight() + 2) - 4
        fit = 0
        for button in self._rail_top:
            room -= button.winfo_reqheight() + 2
            if room < 0:
                break
            fit += 1
        if fit != self._rail_shown:
            self._rail_shown = fit
            for i, button in enumerate(self._rail_top):
                button.pack_forget()
            for button in self._rail_top[:fit]:
                button.pack(side="top", pady=1, padx=4, fill="x")

    def _button_tip(self, button, text, compact_only=False, key=None, shift=False):
        """Hover/focus tooltip with the action and its shortcut. With compact_only the tip shows only while the
        button has no visible label, unless it has a shortcut worth showing."""
        def show(_event):
            if not compact_only or key or button.cget("compound") == "none":
                self._show_tip(button, uikit.tip(text() if callable(text) else text, key, shift))

        for event in ("<Enter>", "<FocusIn>"):
            button.bind(event, show, add="+")
        for event in ("<Leave>", "<FocusOut>", "<Unmap>"):
            button.bind(event, lambda e: self._hide_tip(), add="+")

    def _rail_action(self, action):
        try:
            from kaiyou import learn
            learn.note("ui", "open", True, tool=action.replace("type:", "").strip("/ ")[:24])
        except Exception:
            pass
        if action == "chat":
            self.inp.focus_set()
        elif action == "dashboard":
            self.open_dashboard()
        elif action == "editor":
            self.open_editor(None)
        elif action == "skins":
            self.open_skins(None)
        elif action == "settings":
            self.open_settings()
        elif action.startswith("type:"):
            self._set_input(action[5:])
            self.inp.focus_set()
        else:
            self.send(action)

    def _show_tip(self, widget, text):
        self._hide_tip()
        tip = self._rail_tip = tk.Toplevel(self.root)
        tip.wm_overrideredirect(True)
        tip.configure(bg=BORDER)
        tk.Label(tip, text=text, bg=PANEL, fg=TEXT, font=self.fonts["small"], padx=8, pady=4).pack(padx=1, pady=1)
        tip.update_idletasks()
        x, y = widget.winfo_rootx() + widget.winfo_width() + 6, widget.winfo_rooty() + 6
        if x + tip.winfo_reqwidth() > widget.winfo_screenwidth():  # no room on the right: show below, kept on screen
            x = max(0, min(widget.winfo_rootx(), widget.winfo_screenwidth() - tip.winfo_reqwidth()))
            y = widget.winfo_rooty() + widget.winfo_height() + 4
        tip.geometry(f"+{x}+{y}")

    def _hide_tip(self):
        if self._rail_tip is not None:
            try:
                self._rail_tip.destroy()
            except tk.TclError:
                pass
            self._rail_tip = None

    def open_editor(self, path=None):
        if self.navigate is not None:
            return self.navigate("editor", path)
        try:
            from kaiyou.editor import QuickEditor
            return QuickEditor.show(self.root, path)
        except Exception as e:
            self.tr.add_sys(f"Couldn't open the editor: {e}", err=True)

    def open_skins(self, path=None):
        if self.navigate is not None:
            return self.navigate("skins", path)
        try:
            from kaiyou.skinstudio import SkinStudio
            return SkinStudio.show(self.root, path)
        except Exception as e:
            self.tr.add_sys(f"Couldn't open Skin Studio: {e}", err=True)

    def open_dashboard(self):
        if self.navigate is not None:
            return self.navigate("center")
        try:
            from kaiyou.dashboard import LearningDashboard
            return LearningDashboard.show(self.root, self.svc)
        except Exception as e:  # never let the dashboard break the chat window
            self.tr.add_sys(f"Couldn't open the dashboard: {e}", err=True)

    def timer_cmd(self, text: str):
        args = text.strip()[6:].strip()
        low = args.lower()
        if self._welcome:
            self.tr.clear()
            self._welcome = False
        if not args or low == "list":
            if not self.timers:
                self.tr.add_sys("No timers running. Start one with  /timer 10m tea  or  /timer 90s")
            else:
                now = time.time()
                lines = [f"Timer: {i + 1}. {self._fmt_left(t['end'] - now)}  {t['label']}" for i, t in enumerate(self.timers)]
                self.tr.add_sys("\n".join(lines) + "\n(/timer cancel [n|all])")
            self.tr.scroll_end()
            return
        if low.split()[0] in ("cancel", "stop"):
            what = low.split(maxsplit=1)[1].strip() if len(low.split()) > 1 else ""
            if not self.timers:
                self.tr.add_sys("No timers to cancel.")
            elif what == "all":
                self.timers.clear()
                self.tr.add_sys("All timers cancelled.")
            else:
                idx = int(what) - 1 if what.isdigit() else len(self.timers) - 1
                if 0 <= idx < len(self.timers):
                    t = self.timers.pop(idx)
                    self.tr.add_sys(f"Timer cancelled: {t['label']}")
            self._timer_tick()
            self.tr.scroll_end()
            return
        toks = args.split()
        dur, used = None, 0
        for k in (2, 1):
            if len(toks) >= k:
                d = self.parse_duration(" ".join(toks[:k]))
                if d:
                    dur, used = d, k
                    break
        if not dur or dur <= 0 or dur > 7 * 86400:
            self.tr.add_sys("Try /timer 10m [label], /timer 90s, /timer 1h30m, /timer list, /timer cancel", err=True)
            self.tr.scroll_end()
            return
        label = " ".join(toks[used:]) or "Timer"
        self.timers.append({"end": time.time() + dur, "label": label, "dur": dur})
        self.timers.sort(key=lambda t: t["end"])
        self.tr.add_sys(f"Timer set: {label} · {self._fmt_left(dur)}")
        self.tr.scroll_end()
        self._timer_tick()

    @staticmethod
    def _fmt_left(sec: float) -> str:
        sec = max(0, int(round(sec)))
        h, m, s = sec // 3600, sec % 3600 // 60, sec % 60
        return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"

    def _timer_tick(self):
        if self._timer_job:
            self.root.after_cancel(self._timer_job)
            self._timer_job = None
        now = time.time()
        for t in [t for t in self.timers if t["end"] <= now]:
            self.timers.remove(t)
            self._timer_done(t)
        if self.timers:
            t = self.timers[0]
            more = f"  +{len(self.timers) - 1}" if len(self.timers) > 1 else ""
            self.st_timer.configure(text=f"Timer: {self._fmt_left(t['end'] - now)} {t['label']}{more}")
            if not self.st_timer.winfo_manager():
                self.st_timer.pack(side="right", padx=4)
            frac = (t["end"] - now) % 1.0
            self._timer_job = self.root.after(int(max(50, min(1000, frac * 1000 + 5))), self._timer_tick)
        else:
            self.st_timer.pack_forget()
            self.st_timer.configure(text="")

    def _timer_done(self, t):
        self.tr.add_sys(f"Time's up: {t['label']}")
        self.tr.scroll_end()
        self.toast(f"Timer done: {t['label']}", ms=10000)
        self._timer_alert()

    def _timer_alert(self):
        """Audible and desktop notifications are separate from the timer state."""
        if IS_WIN:
            def beep():
                try:
                    import winsound
                    for hz, ms in ((880, 160), (1175, 160), (1568, 260)):
                        winsound.Beep(hz, ms)
                except Exception:
                    pass
            threading.Thread(target=beep, daemon=True).start()
        else:
            try:
                self.root.bell()
            except tk.TclError:
                pass
        self.summon(flash=True)

    # ------------------------------------------------------------ window
    def summon(self, flash=False):
        r = self.root
        try:
            if r.state() == "iconic" or not r.winfo_viewable():
                r.deiconify()
            r.lift()
            r.attributes("-topmost", True)
            r.after(300, lambda: r.attributes("-topmost", False))
            if IS_WIN:
                import ctypes
                hwnd = int(r.wm_frame(), 16)
                if flash:
                    ctypes.windll.user32.FlashWindow(hwnd, True)
                else:
                    ctypes.windll.user32.SetForegroundWindow(hwnd)
            if not flash:
                r.focus_force()
                self.inp.focus_set()
        except Exception:
            pass

    def _debounce(self, key, ms, fn):
        if self._deb.get(key):
            self.root.after_cancel(self._deb[key])
        self._deb[key] = self.root.after(ms, fn)

    def rescale(self, scale: float):
        """Apply a new text/UI size to every font live (fonts are shared objects)."""
        global UI_SCALE
        if abs(scale - UI_SCALE) < 0.01:
            return
        for font in self.fonts.values():
            base = font.cget("size") / UI_SCALE
            font.configure(size=max(5, round(base * scale)))
        UI_SCALE = scale

    def gui_state(self) -> dict:
        if self.hosted:
            state = dict(self.settings.get("gui") or {})
            state["sidebar"] = bool(self.sidebar_on or self._auto_hidden)
            state["right_panel"] = bool(self.right_panel_on or self._right_auto_hidden)
            if self.sidebar_w is not None:
                state["sidebar_w"] = int(self.sidebar_w)
            else:
                state.pop("sidebar_w", None)
            if self.right_panel_w is not None:
                state["right_panel_w"] = int(self.right_panel_w)
            else:
                state.pop("right_panel_w", None)
            return state
        try:
            zoomed = self.root.state() == "zoomed"
        except tk.TclError:
            zoomed = False
        geo = self._normal_geo if zoomed and self._normal_geo else self.root.geometry()
        state = {k: v for k, v in (self.settings.get("gui") or {}).items() if k in ("accent", "ui_scale", "theme")}
        state.update(geometry=geo, zoomed=zoomed, sidebar=bool(self.sidebar_on or self._auto_hidden),
                     right_panel=bool(self.right_panel_on or self._right_auto_hidden))
        if self.sidebar_w is not None:
            state["sidebar_w"] = int(self.sidebar_w)
        if self.right_panel_w is not None:
            state["right_panel_w"] = int(self.right_panel_w)
        return state

    def close(self):
        self._close(destroy=True)

    def _host_destroyed(self, event):
        if event.widget is self.root:
            self._close(destroy=False)

    def _close(self, destroy):
        if self._closed:
            return
        try:
            if self.streaming:
                self.svc.stop()
        except Exception:
            pass
        try:
            self.svc.update_settings({"gui": self.gui_state()})
        except Exception:
            pass
        self._closed = True
        self._tasks.put(None)
        if self.hosted:
            for job in [self._poll_id, self._status_job, self._timer_job, self._act_job,
                        self._toast_job, *self._deb.values()]:
                if job:
                    self.root.after_cancel(job)
        else:
            self._win_cleanup()
            try:
                self.svc.on_focus = None
            except Exception:
                pass
        if destroy:
            try:
                self.root.destroy()
            except tk.TclError:
                pass

    def run(self):
        self.root.mainloop()

    # ------------------------------------------------------------ Windows extras
    def _win_extras(self):
        try:
            from kaiyou import winstyle
            winstyle.apply(self.root, BG, BORDER, TEXT, dark=THEME_MODE == "dark")  # color-matched Windows 11 title bar
        except Exception:
            pass
        if os.environ.get("KAIYOU_TEST_SESSION") != "1":
            self._start_hotkey()
            self._enable_dnd()

    def _start_hotkey(self):
        """Ctrl+Alt+N anywhere brings KaiYou to the front (Windows only)."""
        if not IS_WIN:
            return

        def loop():
            try:
                import ctypes
                from ctypes import wintypes
                user32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
                self._hk_tid = k32.GetCurrentThreadId()
                MOD_ALT, MOD_CONTROL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
                if not user32.RegisterHotKey(None, 0x4E0A, MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("N")):
                    self.q.put(("toast", "Ctrl+Alt+N is used by another app; hotkey off"))
                    return
                msg = wintypes.MSG()
                while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                    if msg.message == 0x0312:  # WM_HOTKEY
                        self.q.put(("focus",))
                user32.UnregisterHotKey(None, 0x4E0A)
            except Exception:
                pass
        threading.Thread(target=loop, name="kaiyou-hotkey", daemon=True).start()

    def _enable_dnd(self):
        """Accept files dropped from Explorer (Windows only; silently off on failure).
        UNTESTED on Linux (needs the Win32 API). Windows also blocks drops from a normal
        Explorer into an app that runs as administrator."""
        if not IS_WIN:
            return
        try:
            import ctypes
            from ctypes import wintypes
            user32, shell32 = ctypes.windll.user32, ctypes.windll.shell32
            LRESULT = ctypes.c_ssize_t
            WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.CallWindowProcW.argtypes = [ctypes.c_void_p, wintypes.HWND, wintypes.UINT, wintypes.WPARAM,
                                               wintypes.LPARAM]
            user32.CallWindowProcW.restype = LRESULT
            setwl = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
            setwl.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_void_p]
            setwl.restype = ctypes.c_void_p
            shell32.DragQueryFileW.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_wchar_p, wintypes.UINT]
            shell32.DragQueryFileW.restype = wintypes.UINT
            shell32.DragFinish.argtypes = [ctypes.c_void_p]
            shell32.DragAcceptFiles.argtypes = [wintypes.HWND, wintypes.BOOL]
            self.root.update_idletasks()
            hwnds = {int(self.root.wm_frame(), 16), int(self.root.winfo_id())}
            GWLP_WNDPROC, WM_DROPFILES = -4, 0x0233
            for hwnd in hwnds:
                old = [None]

                def proc(h, msg, wp, lp, old=old):
                    if msg == getattr(self, "tray_event", -1):
                        if lp in (0x0202, 0x0405):  # left release or balloon click
                            self.q.put(("restore", None))
                        return 0
                    if msg == WM_DROPFILES:
                        try:
                            count = shell32.DragQueryFileW(wp, 0xFFFFFFFF, None, 0)
                            files = []
                            for i in range(count):
                                ln = shell32.DragQueryFileW(wp, i, None, 0)
                                buf = ctypes.create_unicode_buffer(ln + 1)
                                shell32.DragQueryFileW(wp, i, buf, ln + 1)
                                files.append(buf.value)
                            shell32.DragFinish(wp)
                            self.q.put(("drop", files))
                        except Exception:
                            pass
                        return 0
                    return user32.CallWindowProcW(old[0], h, msg, wp, lp)
                cb = WNDPROC(proc)  # must stay referenced (self._dnd) or Windows calls freed memory
                old[0] = setwl(hwnd, GWLP_WNDPROC, ctypes.cast(cb, ctypes.c_void_p).value)
                if not old[0]:
                    continue
                shell32.DragAcceptFiles(hwnd, True)
                self._dnd.append((hwnd, old[0], cb, setwl))
        except Exception:
            # Retain any callback that has already been registered with Windows.
            return

    def _win_cleanup(self):
        if not IS_WIN:
            return
        try:
            import ctypes
            if self._hk_tid:
                ctypes.windll.user32.PostThreadMessageW(self._hk_tid, 0x0012, 0, 0)  # WM_QUIT
            for hwnd, old, _cb, setwl in self._dnd:
                setwl(hwnd, -4, old)
        except Exception:
            pass


def mount_workspace(parent, svc, navigate):
    """Mount the chat workspace inside an existing native tab."""
    frame = tk.Frame(parent)
    workspace = KaiYouWindow(svc, root=frame, navigate=navigate)
    frame.pack(fill="both", expand=True)
    return workspace


_dpi_aware = winplace.dpi_aware


if __name__ == "__main__":  # pragma: no cover
    try:
        from kaiyou.service import KaiYouService  # type: ignore
        svc = KaiYouService()
    except Exception as e:  # noqa: BLE001
        print("Could not start KaiYouService:", e)
        raise SystemExit(1)
    KaiYouWindow(svc).run()
