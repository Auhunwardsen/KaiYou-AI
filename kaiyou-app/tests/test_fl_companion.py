import importlib.machinery
import importlib.util
import io
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest


COMPANION = Path(__file__).resolve().parents[2] / "fl-companion"


def load_module(name, filename):
    loader = importlib.machinery.SourceFileLoader(name, str(COMPANION / filename))
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture
def companion(monkeypatch, tmp_path):
    pytest.importorskip("tkinter")
    monkeypatch.syspath_prepend(str(COMPANION))
    monkeypatch.setenv("KAIYOU_FL_HOME", str(tmp_path))
    return load_module("test_fl_window", "companion.pyw")


def test_simultaneous_exports_preserve_every_file(companion, tmp_path):
    payloads = [f"export {index}".encode() for index in range(8)]
    target = tmp_path / "Melody.mid"
    target.write_bytes(b"earlier melody")
    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(pool.map(lambda payload: companion.write_export(target, payload), payloads))
    assert target.read_bytes() == b"earlier melody"
    assert len(set(paths)) == len(payloads)
    assert [Path(path).read_bytes() for path in paths] == payloads


def test_beat_and_pack_names_keep_prior_exports(companion, tmp_path, monkeypatch):
    from datetime import datetime

    class FixedClock:
        @staticmethod
        def now():
            return datetime(2026, 1, 2, 15, 0)

    commands = companion.cmds
    monkeypatch.setattr(commands, "datetime", FixedClock)
    monkeypatch.setattr(commands.synth, "make", lambda *args, **kwargs: [0.2])
    state = {"export_dir": str(tmp_path)}

    import render

    monkeypatch.setattr(render, "render_beat", lambda *args, **kwargs: [0.3])
    first_beat, _, _ = commands.build_beat(state)
    original = Path(first_beat, "2 Melody.mid").read_bytes()
    second_beat, _, _ = commands.build_beat(state)
    assert first_beat != second_beat
    assert Path(first_beat, "2 Melody.mid").read_bytes() == original
    assert Path(second_beat, "0 Beat preview.wav").read_bytes().startswith(b"RIFF")
    first_pack = commands.build_pack(state, count=1)
    second_pack = commands.build_pack(state, count=1)
    assert first_pack != second_pack
    assert len(list(Path(first_pack).glob("*/*.wav"))) == len(commands.synth.SOUND_TYPES)


def test_settings_recover_bad_fields_and_keep_last_complete_copy(companion, monkeypatch):
    path = Path(companion.SETTINGS_FILE)
    path.write_text(json.dumps({"key": "H", "mood": [], "bpm": 145, "geometry": "bogus", "close_with_fl": False}),
                    encoding="utf-8")
    settings = companion.load_settings()
    assert settings["key"] == "A" and settings["mood"] == "Dark / Trap" and settings["geometry"] == ""
    assert settings["bpm"] == 145 and settings["close_with_fl"] is False
    original = path.read_text(encoding="utf-8")

    def fail_replace(*args):
        raise PermissionError("locked settings")

    monkeypatch.setattr(companion.os, "replace", fail_replace)
    with pytest.raises(PermissionError):
        companion.save_settings(settings)
    assert path.read_text(encoding="utf-8") == original
    assert list(path.parent.iterdir()) == [path]


def test_switching_session_saves_edits_and_loads_target(companion):
    class Notes:
        text = ""

        def get(self, *args):
            return self.text

    notes_dir = Path(companion.NOTES_DIR)
    notes_dir.mkdir()
    first = notes_dir / "First.md"
    second = notes_dir / "Second.md"
    first.write_text("First takes", encoding="utf-8")
    second.write_text("Second takes\n", encoding="utf-8")
    notes = Notes()
    win = SimpleNamespace(project="First", notes_box=notes, _active_notes_path=None, _active_notes_text="",
                          notes_status=SimpleNamespace(configure=lambda **kwargs: None),
                          _set_text=lambda widget, text: setattr(widget, "text", text))
    win.proj_var = SimpleNamespace(get=lambda: win.project)
    win._notes_path = lambda: companion.Companion._notes_path(win)
    win._save_notes = lambda: companion.Companion._save_notes(win)
    companion.Companion._switch_notes(win)
    assert notes.text == "First takes"
    notes.text = "First takes\nNew mix notes"
    win.project = "Second"
    companion.Companion._switch_notes(win)
    assert notes.text == "Second takes\n"
    assert first.read_text(encoding="utf-8") == "First takes\nNew mix notes"
    assert second.read_text(encoding="utf-8") == "Second takes\n"
    notes.text = ""
    assert win._save_notes()
    assert second.read_text(encoding="utf-8") == ""


def test_freeform_commands_keep_apostrophes_and_invalid_options_report_errors(companion, tmp_path):
    output = []
    state = {"export_dir": str(tmp_path / "Exports"), "bpm": 140, "key": "A"}
    win = SimpleNamespace(nb=SimpleNamespace(select=lambda tab: None), tabs={"Assistant": None},
                          _out=lambda text, *args: output.append(text), _state=lambda: state)
    companion.Companion.run_command(win, "/idea Don't mute the intro")
    assert "Don't mute the intro" in (tmp_path / "Ideas.md").read_text(encoding="utf-8")
    companion.Companion.run_command(win, '/beat "drill')
    assert output[-1].startswith("Error:")


@pytest.mark.parametrize("should_close", [True, False])
def test_watcher_requests_graceful_close_and_tracks_existing_companion(monkeypatch, should_close):
    watcher = load_module("test_fl_watcher", "watcher.pyw")
    stdin = io.BytesIO()
    launches = []
    running_sequence = iter([True, False, True])

    def launch(*args, **kwargs):
        launches.append(kwargs)
        return SimpleNamespace(poll=lambda: None, stdin=stdin)

    monkeypatch.setattr(watcher, "single_instance", object)
    monkeypatch.setattr(watcher, "fl_running", lambda: next(running_sequence))
    monkeypatch.setattr(watcher, "close_with_fl", lambda: should_close)
    monkeypatch.setattr(watcher.subprocess, "Popen", launch)
    monkeypatch.setattr(watcher.time, "sleep", lambda seconds: None)
    with pytest.raises(StopIteration):
        watcher.main()
    assert len(launches) == 1
    assert launches[0]["stdin"] == watcher.subprocess.PIPE
    assert launches[0]["env"]["KAIYOU_FL_WATCHER_PIPE"] == "1"
    assert stdin.closed == should_close


def test_disconnected_monitor_recovers_within_remaining_display(companion, monkeypatch):
    monkeypatch.setattr(companion.desktop, "monitor_work_areas", lambda root: [(0, 0, 1920, 1040)])
    monkeypatch.setattr(companion.desktop, "ui_scale", lambda root: 1.5)
    geometry = []
    window = SimpleNamespace(s={"geometry": "600x790+-1600+60", "maximized": False},
                             minsize=lambda *size: None, geometry=geometry.append,
                             bind=lambda *args, **kwargs: None, _remember_placement=None)
    assert companion.desktop.parse_geometry(window.s["geometry"])[2] == -1600

    companion.Companion._restore_placement(window)

    width, height, x, y = companion.desktop.parse_geometry(geometry[0])
    assert x == 0 and 0 <= y < 1040
    assert (width, height) == (780, 968)
    assert y + height <= 1040
    assert window._normal_geometry == geometry[0]


def test_maximizing_preserves_normal_window_placement(companion):
    window = SimpleNamespace(s={"maximized": False}, _normal_geometry="600x790+100+100",
                             state=lambda: "zoomed", geometry=lambda: "1920x1040+0+0",
                             tk=SimpleNamespace(call=lambda *args: "win32"))

    companion.Companion._remember_placement(window)

    assert window.s["maximized"]
    assert window._normal_geometry == "600x790+100+100"
    window.state = lambda: "iconic"
    companion.Companion._remember_placement(window)
    assert window.s["maximized"]

    window.state = lambda: "normal"
    window.geometry = lambda: "650x795+150+150"
    companion.Companion._remember_placement(window)
    assert not window.s["maximized"]
    assert window._normal_geometry == "650x795+150+150"


def test_console_reclaims_old_links_and_yields_between_batches(companion):
    from queue import Queue
    from unittest.mock import Mock

    app = object.__new__(companion.Companion)
    app._links = {"link1": "old", "link2": "current"}
    app._link_serial = 2
    app.console = Mock()
    app.console.index.return_value = "2202.0"
    app.console.tag_ranges.side_effect = lambda tag: () if tag == "link1" else ("2.0", "2.4")
    app._out_path("next", "new")
    app.console.delete.assert_called_once_with("1.0", "202.0")
    app.console.tag_delete.assert_called_once_with("link1")
    assert app._links == {"link2": "current", "link3": "new"}
    app._q, app.after, app._closing = Queue(), Mock(), False
    seen = []
    for n in range(70):
        app._q.put(lambda n=n: seen.append(n))
    app._poll_q()
    assert seen == list(range(64)) and app.after.call_count == 1
    app._q.put(lambda: setattr(app, "_closing", True))
    app._poll_q()
    assert seen == list(range(70)) and app.after.call_count == 1


def test_companion_rail_dispatch_is_distinct_from_studio(tmp_path, monkeypatch):
    from unittest.mock import Mock
    from kaiyou import commands, gui, music, capabilities, agent_tools

    route = next(target for icon, _, target in gui.KaiYouWindow.RAIL if icon == "music")
    assert route == "/flcompanion"
    registry = capabilities.get_registry()
    assert registry.get(route).module == "kaiyou.music"
    assert registry.get("studio").source == "core"
    assert agent_tools.check_command(route) is None
    launch = Mock()
    monkeypatch.setattr(music, "FLC_DIR", str(tmp_path))
    monkeypatch.setattr(music, "subprocess", SimpleNamespace(Popen=launch))
    ctx = SimpleNamespace(plugins=None, tier_gate=True)
    assert "unavailable" in "".join(commands._dispatch(route, ctx))
    launch.assert_not_called()
    entry = tmp_path / "companion.pyw"
    entry.touch()
    assert "Opening FL Companion" in "".join(commands._dispatch(route, ctx))
    launch.assert_called_once()
    assert Path(launch.call_args.args[0][-1]) == entry
    assert Path(launch.call_args.kwargs["cwd"]) == tmp_path


@pytest.mark.parametrize("standalone", [False, True])
def test_icon_cache_lifetime_and_recency(standalone, monkeypatch):
    import gc
    import weakref

    tk = pytest.importorskip("tkinter")
    if standalone:
        icons = load_module("fl_icon_cache", "icons.py")
    else:
        from kaiyou import icons

    class Root:
        def __init__(self):
            self.tk = object()

        def _root(self):
            return self

    class Image:
        def __init__(self, master, width, height):
            self.tk = master.tk
            assert width == height == 16

        def put(self, data):
            assert data.count("#") == 256

    monkeypatch.setattr(tk, "PhotoImage", Image)
    root = Root()
    widget = SimpleNamespace(tk=root.tk, _root=root._root)

    def get(number):
        return icons.icon(widget, "chat", 16, fg=f"#{number:06x}")

    pinned = get(0)
    assert icons.icon(root, "chat", 16, fg="#000000") is pinned
    assert icons.icon(Root(), "chat", 16, fg="#000000") is not pinned
    assert icons.icon(root, "unknown-name", 16) is None
    refs = [weakref.ref(get(i)) for i in range(1, 128)]
    assert get(0) is pinned
    last = weakref.ref(get(128))
    gc.collect()
    assert refs[0]() is None and all(ref() is not None for ref in refs[1:])
    assert get(0) is pinned and last() is not None
    icons.clear_cache()
    assert get(0) is not pinned
    final = weakref.ref(get(2))
    del widget, root
    gc.collect()
    assert final() is None


def test_action_keeps_normal_and_hover_images(companion, monkeypatch):
    import gc
    import weakref

    class Image:
        pass

    class Button:
        def configure(self, image, compound):
            assert image[1] == "active" and compound == "left"

    refs = []

    def image(*args):
        item = Image()
        refs.append(weakref.ref(item))
        return item

    monkeypatch.setattr(companion.ttk, "Button", lambda *args, **kwargs: Button())
    monkeypatch.setattr(companion.ui_icons, "icon", image)
    window = SimpleNamespace(tk=SimpleNamespace(call=lambda *args: 1.0))
    button = companion.Companion._action(window, None, "Play", "play", lambda: None)
    gc.collect()
    assert len(refs) == 2 and all(ref() is not None for ref in refs)
    del button
    gc.collect()
    assert all(ref() is None for ref in refs)
