"""Menu bar spec (pure) and the invisible Tk row. Window tests are skipped in headless runs."""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from nova import appmenu, capabilities, uikit  # noqa: E402


def _reg(names_by_group):
    caps = [capabilities.Capability(n, f"/{n}", f"Does {n}. More text.", g, "core")
            for g, names in names_by_group.items() for n in names]
    return capabilities.Registry(caps, [], {})


def _acts(**extra):
    base = {k: (lambda: None) for k in ("new_chat", "open_file", "import_notes", "settings", "quit", "refresh",
                                         "toggle_sidebar", "find_command", "about")}
    base["fill_command"] = lambda text: None
    base["pages"] = [("Chat", lambda: None, "Ctrl+1"), ("Hub", lambda: None, "Alt+2"), ("Files", lambda: None, "")]
    base.update(extra)
    return base


def _labels(menu):
    return [i.label for i in menu.items if i.kind != "separator"]


def test_windows_and_linux_spec():
    reg = _reg({"Chat": ["new", "stop"], "PC": ["disk"]})
    for plat in ("win32", "linux"):
        spec = appmenu.build_spec(reg, _acts(), plat)
        assert [m.label for m in spec.menus] == ["File", "Edit", "View", "Commands", "Help"]
        file_ = spec.menu("File")
        assert "Settings..." in _labels(file_) and "Quit" in _labels(file_)
        assert spec.menu("File").items[0].accel == "Ctrl+N"
        assert "About KaiYou" in _labels(spec.menu("Help"))
        assert spec.app == ()


def test_mac_spec_moves_settings_quit_and_about():
    spec = appmenu.build_spec(_reg({"Chat": ["new"]}), _acts(), "darwin")
    file_ = _labels(spec.menu("File"))
    assert "Settings..." not in file_ and "Quit" not in file_
    assert spec.menu("File").items[0].accel == "Cmd+N"
    assert spec.menu("Help") is None
    assert [k for k, _l, _f in spec.app] == ["about", "settings", "quit"]
    keys = {(k, s) for k, s, _f, _t in appmenu.accelerators(spec)}
    assert (",", False) in keys and ("Q", False) in keys


def test_missing_actions_and_cleanup():
    spec = appmenu.build_spec(_reg({"Chat": ["new"]}), {"quit": lambda: None}, "win32")
    assert [m.label for m in spec.menus] == ["File", "Edit"]
    items = spec.menu("File").items
    assert [i.label for i in items] == ["Quit"]            # separators around it were removed
    spec = appmenu.build_spec(_reg({}), {}, "linux")
    assert [m.label for m in spec.menus] == ["Edit"]
    for m in appmenu.build_spec(_reg({"Chat": ["a"]}), _acts(), "linux").menus:
        kinds = [i.kind for i in m.items]
        assert not kinds or kinds[0] != "separator" and kinds[-1] != "separator"
        assert not any(a == b == "separator" for a, b in zip(kinds, kinds[1:]))


def test_commands_menu_groups_sorted_and_labels():
    reg = _reg({"PC": ["disk", "apps"], "Chat": ["new"]})
    cm = appmenu.build_spec(reg, _acts(), "win32").menu("Commands")
    subs = [i for i in cm.items if i.kind == "submenu"]
    assert [s.label for s in subs] == ["Chat", "PC"]
    assert [i.label for i in subs[1].items] == ["/apps  Does apps", "/disk  Does disk"]
    assert cm.items[0].label == "Find command..." and cm.items[0].accel == "Ctrl+Shift+P"


def test_split_large_group_and_every_command_once():
    names = [f"{c}{n:02d}" for c in "abcdefghij" for n in range(8)]      # 80 commands in one group
    reg = _reg({"Big": names, "Small": ["zzz"]})
    spec = appmenu.build_spec(reg, _acts(), "linux")
    big = next(i for i in spec.menu("Commands").items if i.label == "Big")
    assert all(p.kind == "submenu" and len(p.items) <= appmenu.MAX_MENU for p in big.items)
    assert len(big.items) == 4
    flat = [i.command for p in big.items for i in p.items]
    assert flat == sorted(names)
    assert sorted(appmenu.all_command_names(spec)) == sorted(names + ["zzz"])
    one = appmenu.build_spec(_reg({"G": [f"c{i:02d}" for i in range(25)]}), _acts(), "linux")
    assert all(i.kind == "command" for i in next(x for x in one.menu("Commands").items if x.label == "G").items)


def test_real_registry_every_command_exactly_once():
    os.environ["NOVA_HOME"] = tempfile.mkdtemp(prefix="kaiyou_menu_")
    reg = capabilities.get_registry()
    names = appmenu.all_command_names(appmenu.build_spec(reg, _acts(), "win32"))
    assert len(names) == len(set(names)) == len(reg)
    assert set(names) == {c.name for c in reg}


def test_choosing_command_only_fills():
    seen, ran = [], []
    reg = _reg({"Chat": ["new"]})
    spec = appmenu.build_spec(reg, _acts(fill_command=seen.append, new_chat=lambda: ran.append(1)), "win32")
    item = next(i for i in spec.menu("Commands").items if i.kind == "submenu").items[0]
    item.action()
    assert seen == ["/new "] and ran == []
    assert appmenu.build_spec(reg, {}, "win32").menu("Commands") is None     # no fill_command, no entries


def test_accelerators_follow_platform_and_skip_edit_and_alt():
    spec = appmenu.build_spec(_reg({}), _acts(), "win32")
    acc = appmenu.accelerators(spec)
    texts = {t for *_x, t in acc}
    assert {"Ctrl+N", "Ctrl+Q", "Ctrl+,", "Ctrl+1", "Ctrl+Shift+P"} <= texts
    assert not any(t in ("Ctrl+C", "Ctrl+X", "Ctrl+V") for t in texts)
    assert "Alt+2" not in texts                     # shown on the entry, never bound
    assert any(i.accel == "Alt+2" for i in spec.menu("View").items)
    mac = {t for *_x, t in appmenu.accelerators(appmenu.build_spec(_reg({}), _acts(), "darwin"))}
    assert "Cmd+N" in mac and "Ctrl+N" not in mac
    assert len({(k.lower(), s) for k, s, *_r in acc}) == len(acc)


def test_edit_menu_uses_virtual_events():
    edit = appmenu.build_spec(_reg({}), {}, "linux").menu("Edit")
    assert [i.event for i in edit.items] == ["<<Cut>>", "<<Copy>>", "<<Paste>>", "<<SelectAll>>"]
    assert [i.label for i in edit.items] == ["Cut", "Copy", "Paste", "Select all"]


def test_mnemonics_unique():
    assert appmenu.assign_mnemonics(["File", "Edit", "View", "Commands", "Help"]) == [0, 0, 0, 0, 0]
    marks = appmenu.assign_mnemonics(["File", "Format", "Fix", "Go"])
    letters = [t[i].lower() for t, i in zip(["File", "Format", "Fix", "Go"], marks)]
    assert len(set(letters)) == 4 and marks[0] == 0
    assert appmenu.assign_mnemonics(["aa", "a"]) == [0, -1]
    spec = appmenu.build_spec(_reg({}), _acts(), "linux")
    assert len({m.label[m.underline].lower() for m in spec.menus}) == len(spec.menus)


# ---- invisible window tests (skipped when KAIYOU_HEADLESS_TESTS=1) ----
def _root():
    try:
        import tkinter as tk
    except ImportError:
        import pytest
        pytest.skip("tkinter not available")
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display")
    root = tk.Tk()
    root.attributes("-alpha", 0)
    root.overrideredirect(True)
    root.geometry("600x300+40+40")
    return root


def _pal():
    from nova import theme
    return theme.palette("dark")


def test_tk_row_builds_fills_lazily_and_destroys():
    """Opens an invisible tkinter window (alpha 0), so conftest skips it in headless runs."""
    root = _root()
    try:
        import tkinter as tk
        spec = appmenu.build_spec(_reg({"Chat": ["new", "stop"]}), _acts(), "win32")
        body = tk.Frame(root)
        body.pack(fill="both", expand=True)
        bar = appmenu.install(root, spec, _pal(), None, before=body)
        root.update()
        assert bar.frame is not None and bar.frame.pack_info()["side"] == "top"
        assert [b[0] for b in bar.buttons] == ["File", "Edit", "View", "Commands", "Help"]
        assert str(bar.buttons[0][1].cget("underline")) == "0"
        cmenu = bar.buttons[3][2]
        assert cmenu.index("end") is None            # empty until opened
        cmenu.cget("postcommand") and root.tk.call(cmenu.cget("postcommand"))
        assert cmenu.index("end") is not None and cmenu.entrycget(0, "label") == "Find command..."
        bar.refresh_commands(_reg({"Chat": ["only"]}))
        assert cmenu.index("end") is None
        root.tk.call(cmenu.cget("postcommand"))
        sub = cmenu.nametowidget(cmenu.entrycget(2, "menu"))
        assert sub.entrycget(0, "label").startswith("/only")
        sub.invoke(0)
        bar.destroy()
        assert bar.frame is None
    finally:
        root.destroy()


def test_tk_edit_menu_acts_on_focused_entry():
    """Opens an invisible tkinter window (alpha 0), so conftest skips it in headless runs."""
    root = _root()
    try:
        import tkinter as tk
        e = tk.Entry(root)
        e.pack()
        e.insert(0, "hello")
        spec = appmenu.build_spec(_reg({}), _acts(), "linux")
        bar = appmenu.install(root, spec, _pal(), None)
        e.focus_force()
        root.update()
        edit = bar.buttons[1][2]
        e.select_range(0, "end")
        edit.invoke(1)                                # Copy
        root.update()
        assert root.clipboard_get() == "hello"
        edit.invoke(0)                                # Cut
        root.update()
        assert e.get() == ""
        edit.invoke(2)                                # Paste
        root.update()
        assert e.get() == "hello"
        bar.destroy()
    finally:
        root.destroy()


def test_tk_arrow_and_alt_navigation_without_posting():
    """Opens an invisible tkinter window (alpha 0), so conftest skips it in headless runs."""
    root = _root()
    try:
        spec = appmenu.build_spec(_reg({}), _acts(), "linux")
        bar = appmenu.install(root, spec, _pal(), None)
        posted = []
        bar._post = posted.append
        bar._step(0, 1)
        bar._step(0, -1)
        assert posted == [1, len(bar.buttons) - 1]
        root.event_generate("<Alt-f>")
        bar._open(2)
        assert posted[-1] == 2
        assert "<Alt-f>" in bar._bound and not any(f"<Alt-{d}>" in bar._bound for d in "123456789")
        bar.destroy()
    finally:
        root.destroy()


def test_tk_mac_menu_and_commands():
    """Opens an invisible tkinter window (alpha 0), so conftest skips it in headless runs."""
    root = _root()
    try:
        calls = []
        spec = appmenu.build_spec(_reg({"Chat": ["new"]}), _acts(settings=lambda: calls.append("s"),
                                                                   quit=lambda: calls.append("q")), "darwin")
        bar = appmenu.install(root, spec, _pal(), None)
        assert bar.frame is None
        root.tk.eval("::tk::mac::ShowPreferences")
        root.tk.eval("::tk::mac::Quit")
        assert calls == ["s", "q"]
        bar.destroy()
    finally:
        root.destroy()
