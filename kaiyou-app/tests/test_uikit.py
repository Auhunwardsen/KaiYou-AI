"""Shared UI helpers: shortcuts, dialog button order. Pure logic, no window is opened."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from kaiyou import uikit  # noqa: E402


def test_modifier_per_platform():
    assert uikit.mod_name("darwin") == "Command" and uikit.mod_label("darwin") == "Cmd"
    for p in ("win32", "linux"):
        assert uikit.mod_name(p) == "Control" and uikit.mod_label(p) == "Ctrl"


def test_sequences_and_labels():
    assert uikit.sequences("k", platform="win32") == ["<Control-k>", "<Control-K>"]
    assert uikit.sequences("k", platform="darwin") == ["<Command-k>", "<Command-K>"]
    assert uikit.sequences("p", shift=True, platform="linux") == ["<Control-Shift-p>", "<Control-Shift-P>"]
    assert uikit.sequences("comma", platform="win32") == ["<Control-comma>"]
    assert uikit.label("k", platform="win32") == "Ctrl+K"
    assert uikit.label("p", shift=True, platform="darwin") == "Cmd+Shift+P"
    assert uikit.label("comma", platform="linux") == "Ctrl+,"
    assert uikit.tip("Search", "K", platform="win32") == "Search (Ctrl+K)"
    assert uikit.tip("Export", "e", platform="darwin") == "Export (Cmd+E)"
    assert uikit.tip("Plain") == "Plain"


class FakeWidget:
    def __init__(self):
        self.bound = []

    def bind(self, seq, fn, add=None):
        self.bound.append((seq, add))


def test_accel_binds_every_sequence():
    w = FakeWidget()
    seqs = uikit.accel(w, "n", lambda e: None, add="+", platform="darwin")
    assert [b[0] for b in w.bound] == seqs == ["<Command-n>", "<Command-N>"]
    assert all(b[1] == "+" for b in w.bound)


def test_dialog_button_order():
    assert uikit.button_order("win32") == ("ok", "cancel")
    assert uikit.button_order("darwin") == ("cancel", "ok")
    assert uikit.button_order("linux") == ("cancel", "ok")


class FakeButton:
    def __init__(self, name, log):
        self.name, self.log = name, log

    def pack(self, **kw):
        self.log.append((self.name, kw))


def _visual_order(platform):
    log = []
    uikit.pack_buttons(FakeButton("ok", log), FakeButton("cancel", log), platform=platform)
    # packing side="right" first puts a button furthest right, so reverse the call order for left-to-right
    assert all(kw["side"] == "right" for _n, kw in log)
    return [n for n, _kw in reversed(log)]


def test_pack_buttons_visual_order():
    assert _visual_order("win32") == ["ok", "cancel"]
    assert _visual_order("darwin") == ["cancel", "ok"]
    assert _visual_order("linux") == ["cancel", "ok"]


def test_right_click_events_follow_the_platform():
    from kaiyou import uikit
    assert uikit.context_sequences("win32") == ["<Button-3>"] == uikit.context_sequences("linux")
    assert "<Button-2>" in uikit.context_sequences("darwin")
