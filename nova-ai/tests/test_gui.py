"""Drive the Tk GUI with FakeService and take screenshots.

Linux: xvfb-run -a -s "-screen 0 1400x900x24" /usr/bin/python3.12 tests/test_gui.py
(python3.13 here has no tkinter; under pytest this test is skipped when Tk/DISPLAY is missing.)
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
SHOTS = os.path.join(ROOT, "tests", "screens")


def _pump(win, cond, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        win.root.update()
        if cond():
            return True
        time.sleep(0.01)
    return False


def _shot(win, name, w, h):
    win.root.geometry(f"{w}x{h}+0+0")
    _pump(win, lambda: False, 0.6)
    os.makedirs(SHOTS, exist_ok=True)
    out = os.path.join(SHOTS, name)
    if shutil.which("import"):
        subprocess.run(["import", "-window", win.root.wm_frame(), out], check=False, timeout=20)
    return out


def run_gui_test(shots=True):
    import tkinter as tk  # noqa: F401
    from fake_service import FakeService
    from nova import gui

    svc = FakeService()
    win = gui.NovaWindow(svc)
    _pump(win, lambda: win.commands and len(win.commands) > 5 and win.convs, 5)
    assert len(win.convs) == 2, win.convs
    assert svc.on_focus is not None

    # welcome screen
    if shots:
        _shot(win, "gui_welcome_1100.png", 1100, 750)

    # chat streaming with markdown
    win.fill_input("Give me a beat idea")
    win.send()
    assert win.streaming
    assert _pump(win, lambda: not win.streaming, 20), "stream did not finish"
    body = win.tr.t.get("1.0", "end")
    assert "Here's a plan" in body and "bpm_to_ms" in body and "Intro" in body and "**" not in body
    assert win.conv_id is not None and win.msgs[-1].mid is not None
    if shots:
        _shot(win, "gui_chat_1100.png", 1100, 750)

    # rating + save
    win.rate(win.msgs[-1], 1)
    win.save_note(win.msgs[-1])
    _pump(win, lambda: svc.feedback_log and any(i["kind"] == "note" and "Here's a plan" in i["text"] for i in svc.items_db), 5)
    assert svc.feedback_log[-1][1] == 1
    gui.ask_text = lambda *a, **k: "too long"
    win.rate(win.msgs[-1], -1)
    _pump(win, lambda: svc.feedback_log[-1][1] == -1, 5)
    assert svc.feedback_log[-1] == (win.msgs[-1].mid, -1, "too long")

    # palette
    win.inp.focus_force()
    win._set_input("/")
    win._update_palette()
    _pump(win, lambda: False, 0.2)
    assert win._pal_open and len(win._pal_items) > 5
    win._set_input("/ti")
    win._update_palette()
    assert win._pal_items[0]["cmd"] == "/timer"
    win._on_arrow(1)
    win._pal_accept()
    assert win._input_text().startswith("/") and not win._pal_open
    win._set_input("/to")
    win._update_palette()
    if shots:
        _shot(win, "gui_palette_1100.png", 1100, 750)
    win._escape()
    assert not win._pal_open
    win._set_input("")

    # /timer (local)
    n_chats = len(svc.chats)
    win.send("/timer 1s tea")
    assert win.timers and "tea" in win.st_timer.cget("text")
    assert _pump(win, lambda: not win.timers, 4)
    assert "Time's up: tea" in win.tr.t.get("1.0", "end")
    assert len(svc.chats) == n_chats, "/timer must not reach the service"
    assert gui.NovaWindow.parse_duration("1h30m") == 5400 and gui.NovaWindow.parse_duration("90s") == 90

    # sidebar items: add / edit / toggle / delete
    win.show_tab("idea")
    _pump(win, lambda: len(win.items) == 2, 5)
    win.add_entry.set_value("Reverse cymbal into drop")
    win.add_item()
    _pump(win, lambda: len(win.items) == 3, 5)
    assert win.items[0]["text"] == "Reverse cymbal into drop"
    win.item_list.selection_set(0)
    gui.ask_text = lambda *a, **k: "Reverse cymbal into the drop"
    win.edit_item()
    _pump(win, lambda: win.items and win.items[0]["text"] == "Reverse cymbal into the drop", 5)
    win.item_list.selection_clear(0, "end")
    win.item_list.selection_set(0)
    win.delete_item()
    _pump(win, lambda: len(win.items) == 2, 5)
    win._toast_click()  # undo
    _pump(win, lambda: len(win.items) == 3, 5)
    win.show_tab("todo")
    _pump(win, lambda: win.kind == "todo" and len(win.items) == 2, 5)
    first = win.items[0]
    win.toggle_item(0)
    _pump(win, lambda: win.items and win.items[0]["done"] != first["done"], 5)
    if shots:
        _shot(win, "gui_todos_1100.png", 1100, 750)

    # activity + working_on + alerts
    win.show_tab("activity")
    _pump(win, lambda: "Indexed 34/120" in win.act_text.get("1.0", "end"), 5)
    win.refresh_status()
    _pump(win, lambda: "indexing" in win.st_work.cget("text") and win.st_alerts.winfo_ismapped(), 5)
    win.show_alerts()
    _pump(win, lambda: "92% full" in win.tr.t.get("1.0", "end"), 5)
    win.dismiss_alert(svc.alerts_db[0])
    _pump(win, lambda: not win.st_alerts.winfo_ismapped(), 5)
    if shots:
        _shot(win, "gui_activity_1100.png", 1100, 750)

    # load an old conversation, toggle sidebar, settings dialog
    win.show_tab(None)
    win.load_conversation(1)
    _pump(win, lambda: "portamento" in win.tr.t.get("1.0", "end"), 5)
    on = win.sidebar_on
    win.toggle_sidebar()
    assert win.sidebar_on != on
    win.toggle_sidebar()
    top = win.open_settings()
    _pump(win, lambda: False, 0.3)
    top._rows["num_ctx"].set_value("8192")
    top._save()
    _pump(win, lambda: svc.settings_db["num_ctx"] == 8192, 5)

    # file import -> /decompile
    with tempfile.NamedTemporaryFile("wb", suffix=".bin", delete=False) as fh:
        fh.write(b"MZ\x90\x00")
    win.import_files([fh.name])
    _pump(win, lambda: any(c.startswith("/decompile ") for c in svc.chats), 5)
    _pump(win, lambda: not win.streaming, 10)
    os.unlink(fh.name)

    # stop mid-stream
    svc.delay = 0.05
    win.send("long answer please")
    _pump(win, lambda: win.cur is not None and len(win.cur.raw) > 6, 5)
    win.stop()
    assert not win.streaming and "stopped" in win.tr.t.get("1.0", "end")
    svc.delay = 0.004

    # narrow layout: new chat with a reply, sidebar auto-hides
    win.new_chat()
    win.root.geometry("460x750")
    _pump(win, lambda: not win.sidebar_on, 3)
    assert not win.sidebar_on, "sidebar should auto-hide when narrow"
    win.send("/pc")
    _pump(win, lambda: not win.streaming, 15)
    if shots:
        _shot(win, "gui_chat_460.png", 460, 750)
        win.new_chat()
        _shot(win, "gui_welcome_460.png", 460, 750)

    win.close()
    assert svc.settings_db.get("gui", {}).get("geometry"), "window state saved"
    assert not win.errors, "Tk callback errors:\n" + "\n".join(win.errors)
    return True


def test_gui():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        import pytest
        pytest.skip("tkinter not available in this Python")
    if not os.environ.get("DISPLAY") and sys.platform != "win32":
        import pytest
        pytest.skip("no display (run under xvfb-run)")
    assert run_gui_test(shots=False)


if __name__ == "__main__":
    ok = run_gui_test(shots=True)
    print("GUI test passed" if ok else "GUI test FAILED")
    print("screens:", sorted(os.listdir(SHOTS)))
