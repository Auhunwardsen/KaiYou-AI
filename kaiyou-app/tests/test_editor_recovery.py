import queue
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from kaiyou import editor


@pytest.fixture
def ed(tmp_path):
    window = object.__new__(editor.QuickEditor)
    window.tmp = str(tmp_path)
    window._closed = False
    return window


def test_fresh_child_recovers(ed, tmp_path):
    calls = []

    def render(args):
        calls.append(args)
        Path(args[-1]).write_bytes(b"partial" if len(calls) == 1 else b"fresh")
        return subprocess.CompletedProcess(args, -9 if len(calls) == 1 else 0)

    ed._ff = render
    out = ed._render_png(["-i", "clip"], "preview.png")
    assert Path(out).read_bytes() == b"fresh"
    assert len(calls) == 2
    assert calls[1][:2] == ["-threads", "1"]
    assert list(tmp_path.iterdir()) == [Path(out)]


@pytest.mark.parametrize("failure", [FileNotFoundError(), subprocess.TimeoutExpired("ffmpeg", 30), None])
def test_failed_render_preserves_previous_frame(ed, tmp_path, failure):
    old = tmp_path / "wave.png"
    old.write_bytes(b"old")
    ed._ff = Mock(side_effect=failure, return_value=subprocess.CompletedProcess([], 1))
    assert ed._render_png([], old.name) is None
    assert old.read_bytes() == b"old"
    assert ed._ff.call_count == (1 if failure else 2)


def test_missing_images_do_not_stop_polling(ed, monkeypatch):
    monkeypatch.setattr(editor.tk, "PhotoImage", Mock(side_effect=editor.tk.TclError()))
    ed.win = Mock()
    ed.strip = Mock()
    ed.strip.winfo_width.return_value = 50
    ed._draw_strip = Mock()
    ed.busy = True
    ed.q = queue.Queue()
    ed.q.put(("strip", [(0, "missing.png")]))
    ed.q.put(("wave", "missing.png"))
    ed.q.put(("done",))
    ed._poll()
    assert not ed.busy
    ed.win.after.assert_called_once()
