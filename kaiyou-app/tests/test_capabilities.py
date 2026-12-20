"""Capability registry (kaiyou/capabilities.py) and intent routing (kaiyou/intent.py). Headless, no models."""
import ast
import os
import time

import pytest

from kaiyou import capabilities as K
from kaiyou import commands as C
from kaiyou import intent as I


class FakePlugins:
    def __init__(self, commands):
        self.commands = commands


def cap(name="x", usage="/x", desc="does x", group="Tools", source="core", effect="unknown", hub="system", aliases=(), tier=None):
    return K.Capability(name, usage, desc, group, source, "m", tuple(aliases), effect, hub,
                        K.tier_of(effect) if tier is None else tier)


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


def legacy_list_commands(plugins=None):
    """The list_commands() of before the registry, kept here to prove the output did not change."""
    out = [{"cmd": "/" + n, "usage": c["usage"], "desc": c["desc"], "group": c["group"]} for n, c in C.REGISTRY.items()]
    for n, (_, spec) in C._builtin_commands().items():
        out.append({"cmd": "/" + n, "usage": spec.get("usage") or "/" + n, "desc": spec.get("desc", ""), "group": spec["group"]})
    names = {c["cmd"] for c in out}
    if "/timer" not in names:
        out.append({"cmd": "/timer", "usage": "/timer <minutes>", "desc": "Countdown timer in the KaiYou window", "group": "Tools"})
    if plugins is not None:
        for n, c in sorted(plugins.commands.items()):
            if "/" + n not in names:
                out.append({"cmd": "/" + n, "usage": c["usage"], "desc": c["desc"], "group": "Plugins"})
    rank = {g: i for i, g in enumerate(C.GROUP_ORDER)}
    out.sort(key=lambda c: rank.get(c["group"], len(C.GROUP_ORDER) - 1.5))
    return out


# ---------------------------------------------------------------- registry
def test_real_registry_is_valid_and_complete():
    reg = K.get_registry()
    assert reg.problems == []
    names = {c.name for c in reg}
    assert set(C.REGISTRY) <= names and set(C._builtin_commands()) <= names
    assert {"timer", "editor", "skinstudio", "center", "dashboard"} <= names
    assert all(c.hub in K.HUBS and c.effect in K.EFFECTS and c.source in K.SOURCES for c in reg)
    assert reg.get("h").name == "help" and reg.get("/MEM").name == "memories" and reg.get("nope") is None
    assert "h" in reg.get("help").aliases


def test_list_commands_all_names_reserved_names_unchanged():
    plugs = FakePlugins({"zeta": {"usage": "/zeta x", "desc": "Z", "plugin": "p"}, "alpha": {"usage": "/alpha", "desc": "A", "plugin": "p"},
                         "pc": {"usage": "/pc", "desc": "dup", "plugin": "q"}})
    assert C.list_commands() == legacy_list_commands()
    assert C.list_commands(plugs) == legacy_list_commands(plugs)
    assert C.all_names() == [c["cmd"][1:] for c in legacy_list_commands()] + list(C.ALIASES)
    assert C.reserved_names() == set(C.REGISTRY) | set(C.ALIASES) | set(K.WINDOW_NAMES) | set(C._builtin_commands())
    assert set(K.WINDOW_NAMES) <= C.reserved_names()


def test_window_commands_are_reserved_from_plugins():
    plugins = {name: {"usage": "/" + name, "desc": name, "plugin": "p"} for name in K.WINDOW_NAMES}
    for window in (False, True):
        caps, problems = K.collect({}, {}, plugins, {}, window=window)
        assert problems == []
        assert not any(c.source == "plugin" and c.name in K.WINDOW_NAMES for c in caps)
        assert len({c.name for c in caps}) == len(caps)
    timer = [c for c in C.list_commands(FakePlugins(plugins)) if c["cmd"] == "/timer"]
    assert len(timer) == 1 and timer[0]["usage"] == "/timer <minutes>"


def test_window_commands_match_the_gui_list():
    src = open(os.path.join(os.path.dirname(__file__), "..", "kaiyou", "gui.py"), encoding="utf-8").read()
    tree = ast.parse(src)
    local = next(n for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "LOCAL_COMMANDS")
    gui = {d["cmd"][1:]: d["group"] for d in ast.literal_eval(local.value)}
    mine = {n: g for n, _u, _d, g in K.WINDOW_COMMANDS}
    assert gui == mine
    assert K.get_registry().get("panel").source == "window"


def test_effects_come_from_facts_only():
    reg = K.get_registry()
    assert reg.get("stats").effect == "read" and reg.get("working").effect == "read"
    assert reg.get("remember").effect == "change"
    assert reg.get("optimize").effect == "system" and reg.get("clean").effect == "system"
    assert reg.get("calc").effect == "unknown" and reg.get("kill").effect == "system"
    assert K.effect_of("anything", "/anything") == "unknown"
    from kaiyou.agent_tools import READONLY_COMMANDS
    assert all(reg.get(n).effect == "read" for n in READONLY_COMMANDS if reg.get(n) and "yes" not in reg.get(n).usage)


def test_tiers_come_from_effect_only():
    assert K.TIERS == (0, 1, 2, 3)
    assert K.tier_of("read") == 0 and K.tier_of("change") == 1 and K.tier_of("system") == 2
    assert K.tier_of("unknown") == 3 and K.tier_of("anything else") == 3
    reg = K.get_registry()
    assert reg.get("stats").tier == 0 and reg.get("remember").tier == 1
    assert reg.get("optimize").tier == 2 and reg.get("calc").tier == 3
    assert all(c.tier in K.TIERS for c in reg)
    assert all(c.tier == K.tier_of(c.effect) for c in reg)
    assert reg.needs_approval("calc") and not reg.needs_approval("stats")
    assert reg.tier_of("nope") == 3 and reg.needs_approval("nope")


def test_tier_is_preserved_by_collect_and_checked_by_validate():
    caps = [cap("ok", effect="read"), cap("bad", tier=9)]
    out, problems = K.collect(C.REGISTRY, C._builtin_commands(), {"ok": {"usage": "/ok", "desc": "fine", "plugin": "p"}},
                              C.ALIASES)
    assert all(c.tier in K.TIERS for c in out)
    assert any("bad tier" in p for p in K.validate(caps))
    assert not K.validate([cap("ok", effect="read")])


def test_plugins_are_unknown_and_broken_entries_are_skipped():
    plugs = {"good": {"usage": "/good", "desc": "fine", "plugin": "p"}, "BAD NAME": {"usage": "/b", "desc": "x", "plugin": "p"},
             "notdict": "oops", "nodesc": {"usage": "/nodesc", "plugin": "p"}}
    caps, problems = K.collect(C.REGISTRY, C._builtin_commands(), plugs, C.ALIASES)
    by = {c.name: c for c in caps}
    assert by["good"].effect == "unknown" and by["good"].source == "plugin" and by["good"].module == "plugin:p"
    assert "BAD NAME" not in by and "notdict" not in by
    assert any("BAD NAME" in p for p in problems) and any("notdict" in p for p in problems)
    assert any("/nodesc" in p and "missing description" in p for p in problems)
    C.list_commands(FakePlugins(plugs))  # does not raise


def test_validate_reports_each_kind_of_problem():
    caps = [cap("ok"), cap("ok", source="builtin"), cap("Bad!"), cap("nousage", usage=" "), cap("nodesc", desc=""),
            cap("grp", group="Nope"), cap("eff", effect="safe"), cap("hb", hub="zzz")]
    text = "\n".join(K.validate(caps, {"dead": "missing", "ok": "ok", "fine": "ok"}))
    for part in ("duplicate", "name must be", "missing usage", "missing description", "unknown group", "bad effect",
                 "bad hub", "does not exist", "shadows"):
        assert part in text
    assert "fine" not in text


# ---------------------------------------------------------------- intent
def test_route_finds_things_by_plain_words():
    reg = K.get_registry()
    assert I.route("optimise", reg).capability.name == "optimize"
    assert I.route("cleen temp files", reg).capability.name == "clean"
    assert I.route("pc", reg).score == 1.0
    r = I.route("check my internet speed", reg)
    assert r.capability.name in ("net", "speedtest") and len(r.alternatives) <= 3
    assert I.route("make a beat", reg).capability.name == "beat"


def test_route_returns_nothing_for_normal_chat():
    reg = K.get_registry()
    for text in ("hello how are you", "tell me a joke", "write me a poem about cats", "zzzz qqq", "", "   "):
        assert I.route(text, reg) is None


def test_route_never_auto_runs_unless_proven_read_only_and_clear():
    reg = K.get_registry()
    for text in ("optimize", "kill", "remember", "calc", "clean", "forget", "plugin"):
        r = I.route(text, reg)
        assert r is not None and not r.auto_runnable
    assert I.route("stats", reg).auto_runnable
    ambiguous = I.route("show todos", reg)
    assert ambiguous.ambiguous and not ambiguous.auto_runnable


def test_route_is_pure_and_fast():
    reg = K.get_registry()
    caps = tuple(reg)
    first = I.route("my pc is slow", caps)
    assert I.route("my pc is slow", caps) == first and tuple(reg) == caps
    I.route("warm", caps)
    t = time.perf_counter()
    for _ in range(20):
        I.route("free up disk space on my pc", caps)
    assert (time.perf_counter() - t) / 20 < 0.05


# ---------------------------------------------------------------- wiring
def ctx_without_plugins():
    return C.Ctx(None, None, None, None, None)


def text_of(out):
    return out if isinstance(out, str) else "".join(out)


def test_unknown_command_keeps_the_spelling_hint_and_adds_meaning_hints(home):
    ctx = ctx_without_plugins()
    assert "`/remember`" in C._unknown("remembr", ctx)
    out = C._unknown("optimise", ctx, "")
    assert "`/optimize`" in out and out.startswith("Unknown command `/optimise`.")
    assert C._unknown("zzqq", ctx) == "Unknown command `/zzqq`. Type `/help` to see everything I can do."


def test_help_still_shows_exact_commands_and_now_finds_by_words(home):
    ctx = ctx_without_plugins()
    assert C.cmd_help("remember", ctx).startswith("**/remember")
    assert C.cmd_help("h", ctx).startswith("**/help")
    found = C.cmd_help("make a beat", ctx)
    assert "`/beat" in found and "nothing was run" in found
    assert C.cmd_help("qqzz xxyy", ctx).startswith("Unknown command")
    assert "# KaiYou commands" in C.cmd_help("", ctx)


def test_hub_commands_are_thin_views(home):
    ctx = ctx_without_plugins()
    for hub in ("ask", "status", "system"):
        assert hub in C.REGISTRY and K.get_registry().get(hub).source == "core"
    assert "`/optimize" in text_of(C.cmd_system("", ctx))
    assert "`/stats" in text_of(C.cmd_status("my pc is slow", ctx)) or "`/optimize" in text_of(C.cmd_status("my pc is slow", ctx))
    assert "Just type normally" in text_of(C.cmd_ask("zzqq xxyy", ctx))
    assert "`/help" in text_of(C.cmd_ask("", ctx)) or "`/save" in text_of(C.cmd_ask("", ctx))


def test_the_example_in_help_works():
    import re
    example = re.search(r"`/help ([^`]+)`", "".join(C.dispatch("/help", ctx_without_plugins())).split("for example", 1)[1]).group(1)
    found = [c.name for c, _ in I.suggestions(example, K.get_registry(), 4)]
    assert "clean" in found
    assert I.route("undo", K.get_registry()).capability.name == "revert"


def test_status_alone_shows_the_summary_and_counts_as_one_command(tmp_path, monkeypatch):
    from kaiyou import evolve
    used = []
    monkeypatch.setattr(evolve, "record_usage", lambda name, *a: used.append(name))
    monkeypatch.setitem(C.REGISTRY, "stats", dict(C.REGISTRY["stats"], fn=lambda a, c: "STATS"))
    monkeypatch.setitem(C.REGISTRY, "working", dict(C.REGISTRY["working"], fn=lambda a, c: "WORKING"))
    text = "".join(C.dispatch("/status", ctx_without_plugins()))
    assert text.index("STATS") < text.index("WORKING") < text.index("all status commands") and used == ["status"]


def test_window_routes_bypass_streaming_queue():
    from unittest.mock import Mock
    from kaiyou import gui, capabilities

    routes = {
        "/timer 5": ("timer_cmd", ("/timer 5",)),
        "/center": ("open_dashboard", ()),
        "/dashboard": ("open_dashboard", ()),
        "/tree": ("open_dashboard", ()),
        "/studio": ("open_dashboard", ()),
        "/editor": ("open_editor", (None,)),
        "/skinstudio": ("open_skins", (None,)),
        "/panel": ("toggle_right_panel", ()),
    }
    assert {text.split()[0][1:] for text in routes} == capabilities.WINDOW_NAMES
    for text, (handler, args) in routes.items():
        win = Mock(history=[], navigate=None, streaming=True, pending=[])
        gui.KaiYouWindow.send(win, text)
        getattr(win, handler).assert_called_once_with(*args)
        assert win.pending == [], text
    win = Mock(history=[], navigate=None, streaming=True, pending=[])
    gui.KaiYouWindow.send(win, "/studio tools")
    win.open_dashboard.assert_not_called()
    assert win.pending == ["/studio tools"]


def test_module_recovers_after_transient_import_failure(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock

    now = Mock(return_value=10)
    mod = SimpleNamespace(COMMANDS={"sample": {}}, run=lambda name, args: None)
    loader = Mock(side_effect=[ImportError("missing dependency"), mod])
    monkeypatch.setattr(C, "time", SimpleNamespace(monotonic=now))
    monkeypatch.setattr(C, "importlib", SimpleNamespace(import_module=loader))
    monkeypatch.setattr(C, "_mod_cache", {})
    monkeypatch.setattr(C, "_import_retry_at", {})
    monkeypatch.setattr(C, "BUILTIN_MODULES", ["sample_module"])
    monkeypatch.setattr(C, "disabled_modules", lambda: set())
    for _ in range(10):
        assert "sample" not in C._builtin_commands()
    assert loader.call_count == 1
    now.return_value += C._IMPORT_RETRY_SECONDS
    assert C._builtin_commands()["sample"][0] is mod
    assert C._load("sample_module") is mod
    assert loader.call_count == 2 and not C._import_retry_at
