"""Hub menu bar, Commands menu and left icon rail, tested with fake Tk widgets (no window is opened).

The rail tests are here, not in test_hub_desktop.py, because they exercise Hub navigation, which the menu
bar also uses. Test bodies avoid the GUI marker strings from conftest.py so the headless run keeps them.
"""
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from kaiyou import commands as commands_mod
from kaiyou import editor as editor_mod
from kaiyou import gui as gui_mod
from kaiyou import hub as hub_mod
from kaiyou import hub_desktop as desktop_mod
from kaiyou import hub_menu as menu_mod
from kaiyou import learn as learn_mod
from kaiyou import skinstudio as skin_mod
from kaiyou import uikit


class FakeMenu:
    """Records entries the way tk.Menu does, enough for the Commands menu rebuild."""

    def __init__(self, master=None, tearoff=False, name=None, **_):
        self.entries, self.children, self.postcommand, self.destroyed = [], [], None, False
        if isinstance(master, FakeMenu):
            master.children.append(self)

    def add_command(self, label=None, command=None, accelerator="", **_):
        self.entries.append({"type": "command", "label": label, "command": command, "accelerator": accelerator})

    def add_cascade(self, label=None, menu=None, **_):
        self.entries.append({"type": "cascade", "label": label, "menu": menu})

    def add_separator(self, **_):
        self.entries.append({"type": "separator"})

    def delete(self, first, last=None):
        assert last == "end"
        del self.entries[first:]

    def configure(self, **options):
        if "postcommand" in options:
            self.postcommand = options["postcommand"]

    def winfo_children(self):
        return [child for child in self.children if not child.destroyed]

    def destroy(self):
        self.destroyed = True


FAKE_TK = SimpleNamespace(Menu=FakeMenu)


class FakeStore:
    def __init__(self):
        self.values = {}

    def kv_get(self, key, default=None):
        return self.values.get(key, default)

    def kv_set(self, key, value):
        self.values[key] = value


COLORS = {"BG": "#101010", "PANEL2": "#181818", "TEXT": "#ffffff", "SOFT": "#cccccc", "MUTED": "#888888",
          "HOVER": "#303030", "ACCENT": "#3366ff", "ACCENT_HI": "#5f8cff", "ACCENT_BG": "#202a40",
          "ON_ACCENT": "#ffffff", "BAD": "#ff5555", "MODE": "dark"}


def make_chat(text=""):
    chat = Mock()
    chat._input_text.return_value = text
    return chat


@pytest.fixture
def menu_env(monkeypatch):
    """A Hub stand-in with the real menu install() running on fake widgets."""
    monkeypatch.setattr(menu_mod, "tk", FAKE_TK)
    monkeypatch.setattr(menu_mod, "messagebox", Mock(askyesno=Mock(return_value=True)))
    monkeypatch.setattr(uikit, "is_mac", lambda *a, **k: False)
    monkeypatch.setattr(desktop_mod, "install", Mock())

    chat = make_chat()
    hub = Mock()
    hub.win = MagicMock()
    hub.alt = "Alt"
    hub.buttons = {"center": (None, "Command Center", "CC"), "chat": (None, "Workspace", "AI")}
    hub.svc.commands.return_value = []
    hub.navigate.side_effect = lambda key, path=None: chat if key == "chat" else Mock()
    menu_mod.install(hub)
    return SimpleNamespace(hub=hub, chat=chat, bar=hub.menu, messagebox=menu_mod.messagebox)


def cascade(menu, label):
    matches = [entry["menu"] for entry in menu.entries if entry["type"] == "cascade" and entry["label"] == label]
    assert len(matches) == 1, f"expected one {label!r} menu"
    return matches[0]


def rebuild_commands(env):
    tools = cascade(env.bar, "Commands")
    assert tools.postcommand is not None
    tools.postcommand()
    return tools


def listed_groups(tools):
    """{group: [command labels]} for the submenus currently in the Commands menu."""
    return {entry["label"]: [sub["label"] for sub in entry["menu"].entries if sub["type"] == "command"]
            for entry in tools.entries if entry["type"] == "cascade"}


def all_command_labels(tools):
    return [name for names in listed_groups(tools).values() for name in names]


def command_entry(tools, group, label):
    section = cascade(tools, group)
    matches = [entry for entry in section.entries if entry["type"] == "command" and entry["label"] == label]
    assert len(matches) == 1
    return matches[0]


def test_commands_menu_lists_every_service_command_by_group(menu_env):
    menu_env.hub.svc.commands.return_value = [
        {"cmd": "/help", "group": "Chat"},
        {"cmd": "/search", "group": "Knowledge"},
        {"cmd": "/knowledge", "group": "Knowledge"},
        {"cmd": "/zz", "group": ""},
    ]
    tools = rebuild_commands(menu_env)
    assert listed_groups(tools) == {"Chat": ["/help"], "Knowledge": ["/knowledge", "/search"], "Other": ["/zz"]}


def test_commands_menu_matches_the_real_command_list(menu_env):
    real = commands_mod.list_commands()
    menu_env.hub.svc.commands.return_value = real
    labels = all_command_labels(rebuild_commands(menu_env))
    expected = {item["cmd"].strip() for item in real if item.get("cmd", "").strip()}
    assert expected, "the command list should not be empty"
    assert set(labels) == expected
    assert len(labels) == len(set(labels))


def test_commands_menu_rebuild_has_no_duplicates_or_stale_entries(menu_env):
    menu_env.hub.svc.commands.return_value = [{"cmd": "/help", "group": "Chat"}, {"cmd": "/help", "group": "Chat"}]
    tools = rebuild_commands(menu_env)
    menu_env.hub.svc.commands.return_value = [
        {"cmd": "/help", "group": "Chat"},
        {"cmd": "/search", "group": "Knowledge"},
        {"cmd": "/search", "group": "Knowledge"},
    ]
    rebuild_commands(menu_env)
    rebuild_commands(menu_env)
    assert listed_groups(tools) == {"Chat": ["/help"], "Knowledge": ["/search"]}
    assert all_command_labels(tools).count("/help") == 1
    assert len(tools.winfo_children()) == 2, "old group submenus should be destroyed on rebuild"


def test_choosing_a_command_fills_the_draft_and_never_runs_it(menu_env):
    menu_env.hub.svc.commands.return_value = [{"cmd": "/knowledge", "group": "Knowledge"}]
    tools = rebuild_commands(menu_env)
    command_entry(tools, "Knowledge", "/knowledge")["command"]()
    menu_env.chat.fill_input.assert_called_once_with("/knowledge ")
    menu_env.chat.send.assert_not_called()
    menu_env.chat.new_chat.assert_not_called()
    menu_env.messagebox.askyesno.assert_not_called()


@pytest.mark.parametrize("answer", [True, False])
def test_replacing_unsent_text_asks_first(menu_env, answer):
    menu_env.hub.svc.commands.return_value = [{"cmd": "/knowledge", "group": "Knowledge"}]
    menu_env.chat._input_text.return_value = "half written message"
    menu_env.messagebox.askyesno.return_value = answer
    tools = rebuild_commands(menu_env)
    command_entry(tools, "Knowledge", "/knowledge")["command"]()
    menu_env.messagebox.askyesno.assert_called_once()
    if answer:
        menu_env.chat.fill_input.assert_called_once_with("/knowledge ")
    else:
        menu_env.chat.fill_input.assert_not_called()
    menu_env.chat.send.assert_not_called()


# --------------------------------------------------------------------------- icon rail (hub.py)

RAIL_KEYS = ["center", "project", "chat", "fl", "editor", "skins", "library", "controls", "activity",
             "studio", "tree", "settings"]   # the STUDIO group: the Studio page and the World Tree


def fake_widget(*_, **__):
    widget = MagicMock()
    widget.winfo_children.return_value = []
    return widget


class FakeRailWidgets:
    """tk.Button stand-in that keeps each button's command so a test can click it."""

    def __init__(self):
        self.buttons = []

    def Button(self, *_, **options):
        widget = fake_widget()
        widget.command = options.get("command")
        self.buttons.append(widget)
        return widget


@pytest.fixture
def rail(monkeypatch):
    widgets = FakeRailWidgets()
    monkeypatch.setattr(hub_mod, "tk", SimpleNamespace(Frame=fake_widget, Label=fake_widget,
                                                      Button=widgets.Button, Toplevel=fake_widget))
    monkeypatch.setattr(hub_mod, "ttk", SimpleNamespace(Style=MagicMock()))
    monkeypatch.setattr(hub_mod, "symbol", lambda *a, **k: None)
    monkeypatch.setattr(menu_mod, "install", Mock())
    monkeypatch.setattr(learn_mod, "note", Mock())
    handlers = {name: Mock() for name in ("projects", "settings", "launch_fl")}
    for name, handler in handlers.items():
        monkeypatch.setattr(hub_mod.Hub, name, handler)
    mounted = {"chat": Mock(name="chat_app"), "editor": Mock(name="editor"), "skins": Mock(name="skins")}
    mounted["skins"].side_panes = (MagicMock(), MagicMock(), MagicMock())
    monkeypatch.setattr(gui_mod, "mount_workspace", Mock(return_value=mounted["chat"]))
    monkeypatch.setattr(editor_mod.QuickEditor, "mount", Mock(return_value=mounted["editor"]))
    monkeypatch.setattr(skin_mod.SkinStudio, "mount", Mock(return_value=mounted["skins"]))

    board = MagicMock()
    board.colors = COLORS
    board.font_family = "Segoe UI"
    board.px = lambda value: value
    board.metrics = []
    board.accent_widgets = []
    board.logo.find_all.return_value = []
    win = MagicMock()
    win.winfo_width.return_value = 1400
    store = FakeStore()
    board.svc = SimpleNamespace(store=store)
    board.win = win
    hub = hub_mod.Hub(board, fake_widget())
    return SimpleNamespace(hub=hub, board=board, handlers=handlers, mounted=mounted, widgets=widgets)


def test_rail_has_one_icon_per_page(rail):
    assert list(rail.hub.buttons) == RAIL_KEYS
    assert len(rail.widgets.buttons) == len(RAIL_KEYS)


@pytest.mark.parametrize("key", RAIL_KEYS)
def test_rail_icon_navigates_to_its_own_page(rail, key):
    hub = rail.hub
    spy = Mock(wraps=hub.navigate)
    hub.navigate = spy
    hub.buttons[key][0].command()
    spy.assert_called_once_with(key)
    assert hub.current == key


@pytest.mark.parametrize("key, check", [
    ("center", lambda r: r.board.tabs.select.assert_called_with(r.board.center)),
    ("library", lambda r: r.board.tabs.select.assert_called_with(r.board._library)),
    ("controls", lambda r: r.board.tabs.select.assert_called_with(r.board.controls)),
    ("activity", lambda r: r.board.tabs.select.assert_called_with(r.board.history)),
    ("project", lambda r: r.handlers["projects"].assert_called_once()),
    ("settings", lambda r: r.handlers["settings"].assert_called_once()),
    ("fl", lambda r: r.handlers["launch_fl"].assert_called_once()),
    ("chat", lambda r: r.hub.apps["chat"] is r.mounted["chat"]),
    ("editor", lambda r: r.hub.apps["editor"] is r.mounted["editor"]),
    ("skins", lambda r: r.hub.apps["skins"] is r.mounted["skins"]),
])
def test_rail_icon_opens_the_matching_surface(rail, key, check):
    rail.hub.buttons[key][0].command()
    assert rail.hub.current == key
    check(rail)
