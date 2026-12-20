"""Standard menu bar (File, Edit, View, Commands, Help) built from the command registry.

Interface (a window wires this in; nothing here binds shortcuts or runs commands by itself):

    spec = appmenu.build_spec(registry, actions, platform=None)    # pure data, no tkinter
    for key, shift, command, text in appmenu.accelerators(spec):    # bind with uikit.accel(widget, key, command, shift)
        ...
    bar = appmenu.install(window, spec, palette, font, before=widget)
    bar.frame                       # themed row on Windows and Linux, None on macOS (a real tk.Menu is set instead)
    bar.refresh_commands(registry)  # rebuild the Commands menu after plugins or /tune change the registry
    bar.destroy()

`actions` is a dict the window supplies. Missing keys leave the entry out; empty menus and doubled separators are
removed. Keys (callables take no arguments unless noted):

    new_chat, open_file, import_notes, settings, quit     File (settings and quit go to the application menu on macOS)
    refresh, toggle_sidebar                               View
    pages: list of (label, callable, accelerator)         View; accelerator like "Ctrl+1" or "" (shown, bound by
                                                          accelerators() unless it starts with Alt)
    find_command, about                                   Commands (first entry) and Help
    fill_command(text)                                    Commands: choosing "/name  description" calls
                                                          fill_command("/name "). A command is NEVER run from a menu.

Edit (Cut, Copy, Paste, Select all) acts on the focused widget through the virtual events <<Cut>>, <<Copy>>,
<<Paste>> and <<SelectAll>>; Tk already binds those keys, so accelerators() leaves them out.

Colors come from the palette dict passed to install() (nova/theme.py active()); no color is written here.
Windows and Linux get a themed row of Menubutton widgets because a native Windows menu bar stays white in dark mode.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field

from . import uikit

MAX_MENU = 25          # entries in one menu before it is split
DESC_MAX = 56          # characters of description shown after the command name
MENU_ORDER = ("File", "Edit", "View", "Commands", "Help")
EDIT_EVENTS = (("Cut", "<<Cut>>", "X"), ("Copy", "<<Copy>>", "C"), ("Paste", "<<Paste>>", "V"),
               ("Select all", "<<SelectAll>>", "A"))


# --------------------------------------------------------------------------- #
# Spec (plain data)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class Item:
    """kind: "command" (action), "edit" (event), "separator" or "submenu" (items)."""
    kind: str
    label: str = ""
    action: object = None            # callable for kind "command"
    accel: str = ""                  # text shown, e.g. "Ctrl+N"
    key: str = ""                    # shortcut key for accelerators(), "" when not bound by the window
    shift: bool = False
    event: str = ""                  # virtual event for kind "edit"
    items: tuple = ()                # for kind "submenu"
    command: str = ""                # registry command name for Commands entries


@dataclass(frozen=True)
class Menu:
    label: str
    items: tuple
    underline: int = 0               # index of the Alt letter in label, -1 for none


@dataclass
class Spec:
    menus: tuple
    platform: str
    app: tuple = ()                  # macOS application menu: (key, label, callable) for about, settings, quit
    actions: dict = field(default_factory=dict, repr=False)

    def menu(self, label):
        return next((m for m in self.menus if m.label == label), None)


SEP = Item("separator")


def _is_mac(platform):
    return uikit.is_mac(platform)


def _short(text, limit=DESC_MAX):
    t = " ".join(str(text or "").split())
    for stop in (". ", "; "):
        i = t.find(stop)
        if i > 0:
            t = t[:i]
    t = t.rstrip(".")
    return t if len(t) <= limit else t[: limit - 3].rstrip() + "..."


def _parse_accel(text, platform):
    """Turn "Ctrl+Shift+K" or "Cmd+1" into (shown, key, shift). Alt and function-key accelerators are shown only."""
    parts = [p for p in str(text or "").split("+") if p]
    if not parts:
        return "", "", False
    key = parts[-1]
    mods = [p.lower() for p in parts[:-1]]
    if mods and mods[0] in ("ctrl", "cmd", "command", "control"):
        shift = "shift" in mods
        return uikit.label(key, shift, platform), key, shift
    return str(text), "", False


def _clean(items):
    """Drop leading, trailing and doubled separators, and empty submenus."""
    out = []
    for it in items:
        if it.kind == "submenu" and not it.items:
            continue
        if it.kind == "separator" and (not out or out[-1].kind == "separator"):
            continue
        out.append(it)
    while out and out[-1].kind == "separator":
        out.pop()
    return tuple(out)


def _cmd(actions, key, label, shortcut=None, platform=None, shift=False, bind=True):
    fn = actions.get(key)
    if not callable(fn):
        return None
    if shortcut:
        shown = uikit.label(shortcut, shift, platform)
        return Item("command", label, fn, shown, shortcut if bind else "", shift)
    return Item("command", label, fn)


def _group(*entries):
    return [e for e in entries if e is not None]


def assign_mnemonics(labels):
    """Underline index per label, each Alt letter used once. -1 when every letter is taken."""
    used, out = set(), []
    for text in labels:
        pick = -1
        for i, ch in enumerate(text):
            if ch.isalpha() and ch.lower() not in used:
                pick = i
                used.add(ch.lower())
                break
        out.append(pick)
    return out


def command_label(cap):
    return f"/{cap.name}  {_short(cap.description)}".rstrip()


def commands_items(registry, actions, platform=None):
    """The Commands menu: Find command, then one submenu per capability group (split above MAX_MENU)."""
    fill = actions.get("fill_command")
    find = actions.get("find_command")
    head = [Item("command", "Find command...", find, uikit.label("P", True, platform), "P", True)] \
        if callable(find) else []
    subs = []
    if callable(fill) and registry is not None:
        groups = {}
        for cap in registry:
            groups.setdefault(cap.group or "Other", []).append(cap)
        for name in sorted(groups, key=str.lower):
            caps = sorted(groups[name], key=lambda c: c.name)
            parts = _split(caps)
            if len(parts) == 1:
                subs.append(Item("submenu", name, items=tuple(_cap_item(c, fill) for c in caps)))
            else:
                subs.append(Item("submenu", name, items=tuple(
                    Item("submenu", f"{p[0].name[:2]} - {p[-1].name[:2]}",
                         items=tuple(_cap_item(c, fill) for c in p)) for p in parts)))
    return head, subs


def _split(caps):
    """Alphabetical parts of nearly equal size, none above MAX_MENU."""
    n = len(caps)
    if n <= MAX_MENU:
        return [caps]
    k = -(-n // MAX_MENU)
    size = -(-n // k)
    return [caps[i:i + size] for i in range(0, n, size)]


def _cap_item(cap, fill):
    text = f"/{cap.name} "
    return Item("command", command_label(cap), lambda t=text: fill(t), command=cap.name)


def build_spec(registry, actions, platform=None) -> Spec:
    platform = platform or sys.platform
    mac = _is_mac(platform)
    actions = dict(actions or {})
    P = platform

    file_items = _group(
        _cmd(actions, "new_chat", "New chat", "N", P),
        _cmd(actions, "open_file", "Open file...", "O", P),
        _cmd(actions, "import_notes", "Import notes..."),
        None if mac else SEP,
        None if mac else _cmd(actions, "settings", "Settings...", ",", P),
        None if mac else SEP,
        None if mac else _cmd(actions, "quit", "Quit", "Q", P),
    )

    edit_items = [Item("edit", label, accel=uikit.label(k, platform=P), event=ev) for label, ev, k in EDIT_EVENTS]

    page_items = []
    for entry in actions.get("pages") or ():
        try:
            label, fn, acc = entry
        except (TypeError, ValueError):
            continue
        if not callable(fn):
            continue
        shown, key, shift = _parse_accel(acc, P)
        page_items.append(Item("command", str(label), fn, shown, key, shift))
    view_items = _group(
        _cmd(actions, "toggle_sidebar", "Toggle sidebar", "B", P),
        _cmd(actions, "refresh", "Refresh", "R", P),
    )
    if page_items:
        view_items += [SEP] + page_items

    head, subs = commands_items(registry, actions, P)
    cmd_items = head + ([SEP] if head and subs else []) + subs

    help_items = _group(None if mac else _cmd(actions, "about", "About KaiYou"))

    raw = {"File": file_items, "Edit": edit_items, "View": view_items, "Commands": cmd_items, "Help": help_items}
    cleaned = {k: _clean(v) for k, v in raw.items()}
    labels = [k for k in MENU_ORDER if cleaned[k]]
    marks = assign_mnemonics(labels)
    menus = tuple(Menu(k, cleaned[k], u) for k, u in zip(labels, marks))

    app = ()
    if mac:
        app = tuple((k, lbl, actions[k]) for k, lbl in (("about", "About KaiYou"), ("settings", "Settings..."),
                                                        ("quit", "Quit")) if callable(actions.get(k)))
    return Spec(menus, platform, app, actions)


def accelerators(spec):
    """(key, shift, callable, shown_text) for every entry the window should bind with uikit.accel. Edit entries are
    left out (Tk binds them), as are entries with an empty key."""
    out, seen = [], set()

    def walk(items):
        for it in items:
            if it.kind == "submenu":
                walk(it.items)
            elif it.kind == "command" and it.key and callable(it.action):
                ident = (it.key.lower(), it.shift)
                if ident not in seen:
                    seen.add(ident)
                    out.append((it.key, it.shift, it.action, it.accel))
    for m in spec.menus:
        walk(m.items)
    if spec.platform and _is_mac(spec.platform):
        # Settings and Quit live in the application menu on macOS but keep their shortcuts.
        for key, k, shift in (("settings", ",", False), ("quit", "Q", False)):
            fn = spec.actions.get(key)
            if callable(fn) and (k.lower(), shift) not in seen:
                seen.add((k.lower(), shift))
                out.append((k, shift, fn, uikit.label(k, shift, spec.platform)))
    return out


def all_command_names(spec):
    """Registry command names that appear in the spec (for tests)."""
    names = []

    def walk(items):
        for it in items:
            if it.kind == "submenu":
                walk(it.items)
            elif it.command:
                names.append(it.command)
    for m in spec.menus:
        walk(m.items)
    return names


# --------------------------------------------------------------------------- #
# Tk part
# --------------------------------------------------------------------------- #
def _focus_event(window, event):
    try:
        w = window.focus_get()
    except Exception:
        w = None
    if w is not None:
        try:
            w.event_generate(event)
        except Exception:
            pass


def _style(palette):
    return dict(bg=palette["PANEL"], fg=palette["TEXT"], activebackground=palette["ACCENT_BG"],
                activeforeground=palette["TEXT"], disabledforeground=palette["MUTED"], bd=1, relief="flat",
                activeborderwidth=0)


def _fill_menu(tk, menu, items, window, palette, font):
    fk = {"font": font} if font else {}
    for it in items:
        if it.kind == "separator":
            menu.add_separator()
        elif it.kind == "edit":
            menu.add_command(label=it.label, accelerator=it.accel, command=lambda ev=it.event: _focus_event(window, ev), **fk)
        elif it.kind == "submenu":
            sub = tk.Menu(menu, tearoff=0, **fk, **_style(palette))
            _fill_menu(tk, sub, it.items, window, palette, font)
            menu.add_cascade(label=it.label, menu=sub, **fk)
        else:
            menu.add_command(label=it.label, accelerator=it.accel, command=it.action, **fk)


class MenuBar:
    """Handle returned by install()."""

    def __init__(self, window, spec, palette, font):
        import tkinter as tk
        self._tk = tk
        self.window, self.spec, self.palette, self.font = window, spec, palette, font
        self.frame = None
        self.buttons = []          # (label, Menubutton, Menu)
        self._menubar = None
        self._bound = []
        self._commands_menu = None
        self._commands_filled = False
        self._posted = None

    # ---- macOS ----
    def _build_mac(self):
        tk, w = self._tk, self.window
        bar = tk.Menu(w, tearoff=0)
        self._menubar = bar
        app = tk.Menu(bar, name="apple", tearoff=0)
        bar.add_cascade(label="KaiYou", menu=app)
        for key, label, fn in self.spec.app:
            if key == "about":
                app.add_command(label=label, command=fn)
        for label_ev, name in (("settings", "::tk::mac::ShowPreferences"), ("quit", "::tk::mac::Quit")):
            fn = self.spec.actions.get(label_ev)
            if callable(fn):
                w.tk.createcommand(name, fn)
        for m in self.spec.menus:
            sub = tk.Menu(bar, tearoff=0)
            bar.add_cascade(label=m.label, menu=sub)
            if m.label == "Commands":
                self._commands_menu = sub
                sub.configure(postcommand=self._fill_commands)
            else:
                _fill_menu(tk, sub, m.items, w, self.palette, None)
        try:
            win_menu = tk.Menu(bar, name="window", tearoff=0)
            bar.add_cascade(label="Window", menu=win_menu)
        except Exception:
            pass
        w.configure(menu=bar)

    # ---- Windows and Linux ----
    def _build_row(self, before):
        tk, p, font = self._tk, self.palette, self.font
        frame = tk.Frame(self.window, bg=p["PANEL2"], highlightthickness=0, bd=0)
        self.frame = frame
        for m in self.spec.menus:
            kw = dict(text=m.label, underline=m.underline if m.underline >= 0 else None, bg=p["PANEL2"], fg=p["SOFT"],
                      activebackground=p["HOVER"], activeforeground=p["TEXT"], bd=0, relief="flat",
                      highlightthickness=0, padx=10, pady=3, takefocus=0)
            if font:
                kw["font"] = font
            kw = {k: v for k, v in kw.items() if v is not None}
            mb = tk.Menubutton(frame, **kw)
            menu = tk.Menu(mb, tearoff=0, font=font, **_style(p)) if font else tk.Menu(mb, tearoff=0, **_style(p))
            mb.configure(menu=menu)
            mb.pack(side="left")
            if m.label == "Commands":
                self._commands_menu = menu
                menu.configure(postcommand=self._fill_commands)
            else:
                _fill_menu(tk, menu, m.items, self.window, p, font)
            mb.bind("<Enter>", lambda e, b=mb: b.configure(bg=p["HOVER"], fg=p["TEXT"]), add="+")
            mb.bind("<Leave>", lambda e, b=mb: b.configure(bg=p["PANEL2"], fg=p["SOFT"]), add="+")
            menu.bind("<Left>", lambda e, i=len(self.buttons): self._step(i, -1), add="+")
            menu.bind("<Right>", lambda e, i=len(self.buttons), mn=menu: self._right(e, i, mn), add="+")
            self.buttons.append((m.label, mb, menu))
            if m.underline >= 0:
                ch = m.label[m.underline]
                for c in dict.fromkeys((ch.lower(), ch.upper())):
                    seq = f"<Alt-{c}>"
                    self.window.bind(seq, lambda e, i=len(self.buttons) - 1: self._open(i), add="+")
                    self._bound.append(seq)
        tk.Frame(frame, bg=p["BORDER"], height=1).pack(side="bottom", fill="x")
        if before is not None:
            frame.pack(side="top", fill="x", before=before)
        else:
            frame.pack(side="top", fill="x")

    def _right(self, event, index, menu):
        """Right arrow opens a submenu on a cascade entry, otherwise moves to the next menu."""
        try:
            active = menu.index("active")
            if active is not None and menu.type(active) == "cascade":
                return None
        except Exception:
            pass
        return self._step(index, 1)

    def _post(self, index):
        _label, mb, _menu = self.buttons[index]
        self._posted = index
        self.window.tk.call("tk::MbPost", str(mb))

    def _open(self, index):
        self._post(index)
        return "break"

    def _step(self, index, delta):
        n = len(self.buttons)
        if not n:
            return "break"
        nxt = (index + delta) % n
        try:
            self.window.tk.call("tk::MenuUnpost", str(self.buttons[index][2]))
        except Exception:
            pass
        self._post(nxt)
        return "break"

    # ---- Commands menu, filled on first open ----
    def _fill_commands(self):
        if self._commands_filled or self._commands_menu is None:
            return
        self._commands_filled = True
        menu = self._commands_menu
        m = self.spec.menu("Commands")
        if m is not None:
            _fill_menu(self._tk, menu, m.items, self.window, self.palette, self.font)

    def refresh_commands(self, registry):
        """Rebuild the Commands data from a new registry; the Tk menu refills the next time it opens."""
        old = self.spec.menu("Commands")
        if old is None:
            return  # the menu did not exist at install time; a rebuild needs a new install
        head, subs = commands_items(registry, self.spec.actions, self.spec.platform)
        items = _clean(head + ([SEP] if head and subs else []) + subs)
        menus = [Menu(m.label, items, m.underline) if m.label == "Commands" else m for m in self.spec.menus]
        self.spec.menus = tuple(menus)
        if self._commands_menu is not None:
            try:
                self._commands_menu.delete(0, "end")
            except Exception:
                pass
            self._commands_filled = False

    def destroy(self):
        for seq in self._bound:
            try:
                self.window.unbind(seq)
            except Exception:
                pass
        self._bound = []
        if self.frame is not None:
            try:
                self.frame.destroy()
            except Exception:
                pass
            self.frame = None
        if self._menubar is not None:
            try:
                self.window.configure(menu="")
                self._menubar.destroy()
            except Exception:
                pass
            self._menubar = None
        self.buttons = []


def install(window, spec, palette, font, before=None):
    """Put the menu on `window`. Returns a MenuBar (frame is None on macOS)."""
    bar = MenuBar(window, spec, palette, font)
    if _is_mac(spec.platform):
        bar._build_mac()
    else:
        bar._build_row(before)
    return bar
