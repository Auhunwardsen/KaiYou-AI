"""Idle learning in the Hub and the learner that can stay after it closes. No tray icon or window is shown."""
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import Mock

import psutil
import pytest

from kaiyou import absorb, config, learner, owned, polite
from kaiyou.brain import Brain

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="the learner is Windows only")
APP = str(Path(learner.__file__).resolve().parents[1])


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    config.ensure_dirs()
    return tmp_path


def test_blackhole_is_part_of_idle_learning(monkeypatch):
    from kaiyou import explorer, study, web_index, webmind
    for module, name in ((study, "refresh_watched"), (web_index, "refresh"), (webmind, "on_idle"), (explorer, "on_idle")):
        monkeypatch.setattr(module, name, Mock())
    monkeypatch.setattr(absorb, "on_idle", Mock(return_value="Absorbed 1 new file(s)"))
    svc = SimpleNamespace(brain=Mock())
    for step in learner.idle_steps(svc):
        step()
    absorb.on_idle.assert_called_once_with(svc)
    svc.brain.log_activity.assert_called_once_with("blackhole", "Absorbed 1 new file(s)")
    webmind.on_idle.assert_not_called()  # web learning is off by default


def test_hub_and_learner_share_the_steps():
    source = Path(APP, "kaiyou", "live_center.py").read_text(encoding="utf-8")
    assert "idle_hooks = learner.idle_steps(svc)" in source


def test_nothing_stays_unless_switched_on(monkeypatch):
    popen = Mock()
    monkeypatch.setattr(learner.subprocess, "Popen", popen)
    assert learner.launch() is False
    popen.assert_not_called()
    config.Config().set(learner.SETTING, True)
    assert learner.launch() is (sys.platform == "win32")
    assert popen.called is (sys.platform == "win32")


def test_hub_is_recognized_only_while_it_lives(home):
    status = home / "data" / "center.status"
    assert not learner.hub_open()
    status.write_text(f"{os.getpid()} 0", encoding="ascii")
    assert learner.hub_open()
    assert not learner.hub_open(ignore_pid=os.getpid())  # the Hub that just closed and started the learner
    os.utime(status, (time.time() - 60,) * 2)
    assert not learner.hub_open()


def test_opening_hub_does_not_wait_without_a_learner(home):
    start = time.monotonic()
    assert learner.ask_to_leave()
    assert time.monotonic() - start < 1 and not (home / "data" / "learner.stop").exists()


def brain(**values):
    stop = SimpleNamespace(is_set=lambda: False)
    return SimpleNamespace(**{**dict(_stop=stop, paused=False, idle_after=0, _idle_for=lambda: 10,
                                     log_activity=Mock(), _polite_unload=Mock(), _step=None), **values})


def test_pause_and_games_stop_learning(monkeypatch):
    monkeypatch.setattr(polite, "ok_to_work", lambda: (True, "ok"))
    assert Brain._idle_ok(brain())
    assert not Brain._idle_ok(brain(paused=True))
    monkeypatch.setattr(polite, "ok_to_work", lambda: (False, "waiting - game is fullscreen"))
    waiting = brain()
    assert not Brain._idle_ok(waiting) and Brain.waiting_for.fget(waiting) == "waiting - game is fullscreen"


def test_blackhole_cycle_stops_when_a_game_starts(monkeypatch):
    real, started = subprocess.Popen, []

    def sleeper(_command, **options):
        started.append(real([sys.executable, "-c", "import time; time.sleep(60)"], **options))
        return started[-1]

    monkeypatch.setattr(polite, "ok_to_work", lambda: (True, "ok"))
    monkeypatch.setattr(polite, "user_needs_pc", lambda: "game is fullscreen")
    monkeypatch.setattr(absorb, "_cycle_inproc", Mock(side_effect=AssertionError("must not continue in KaiYou")))
    leftover = Path(absorb.root(), "tmpabcd1234")
    keep = Path(absorb.root(), "inbox")
    keep.mkdir(parents=True)
    monkeypatch.setattr(subprocess, "Popen", lambda command, **o: sleeper(command, **o) if command[1:2] == ["-c"]
                        and "absorb" in command[2] and not leftover.mkdir() else real(command, **o))
    assert absorb.cycle() == {"skipped": "game is fullscreen"}
    assert started[0].poll() is not None and not absorb._state["running"]
    assert keep.is_dir() and not leftover.exists()


@pytest.mark.parametrize("folder_scan_first", [True, False])
def test_web_pages_in_the_inbox_are_indexed_once(home, folder_scan_first):
    """The Hub indexes inbox/web itself and now also watches the inbox, so the two must store the same copy."""
    from kaiyou.service import KaiYouService
    from kaiyou import web_index
    from kaiyou.store import trust_level
    web = Path(absorb.inbox(), "web")
    web.mkdir(parents=True)
    (web / "page.txt").write_text(web_index.HEADER + "\nSource: https://example.org/a\nLearned: 2026-12-19\n\n"
                                  + "Compression evens out the level of a song. " * 60, encoding="utf-8")
    svc = KaiYouService(start_workers=False)
    svc.brain.embed_docs = lambda texts: None
    try:
        rows = lambda: svc.store.query("SELECT path, text FROM chunks ORDER BY id")
        job = {"path": absorb.inbox(), "state": "running", "files_total": 0, "files_done": 0, "skipped": 0,
               "chunks": 0, "error": "", "started": time.time(), "quiet": True}
        steps = [lambda: web_index.refresh(svc),
                 lambda: svc.brain._ingest(svc.brain.norm_path(absorb.inbox()), job, quiet=True)]
        if folder_scan_first:
            steps.reverse()
        steps[0]()
        first = [tuple(r) for r in rows()]
        steps[1]()
        assert len(first) > 1 and [tuple(r) for r in rows()] == first
        for path, text in first:
            assert text.startswith("UNTRUSTED WEB REFERENCE\nSource: https://example.org/a")
            assert trust_level({"path": path, "text": text}) == "web"
    finally:
        svc.shutdown()


STAND_IN = """
import sys
from kaiyou import hub_desktop, learner
class Icon:
    def __init__(self, hwnd, tip): pass
    def add(self): return True
    def set_tip(self, text): pass
    def notify(self, *a): pass
    def close(self): pass
if sys.argv[1] == "fail":
    def Icon(hwnd, tip): raise OSError("no icon")
hub_desktop.Tray = Icon
sys.exit(learner.main())
"""


def start(mode="ok"):
    return subprocess.Popen([sys.executable, "-B", "-c", STAND_IN, mode], cwd=APP, env=dict(os.environ),
                            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                            creationflags=learner.NO_WINDOW)


def wait_for_lease(proc):
    end = time.monotonic() + 30
    while time.monotonic() < end and proc.poll() is None:
        with learner._lease() as free:
            if not free:
                return True
        time.sleep(0.1)
    return False


@windows_only
def test_real_learner_leaves_when_a_hub_opens(home):
    proc = start()
    try:
        assert wait_for_lease(proc)
        time.sleep(3)
        assert proc.poll() is None
        info = psutil.Process(proc.pid)
        memory = info.memory_full_info().uss / 1024 ** 2
        print(f"learner memory {memory:.0f} MB, processor time {sum(info.cpu_times()[:2]):.1f} s")
        assert memory < 150
        second = start()
        assert second.wait(20) == 0  # only one per profile
        assert proc.poll() is None
        assert learner.ask_to_leave(20)
        assert proc.wait(10) == 0
        assert not (home / "data" / "learner.stop").exists()
    finally:
        owned.kill_tree(proc)


@windows_only
def test_learner_without_an_icon_does_not_run():
    proc = start("fail")
    try:
        assert proc.wait(30) != 0
    finally:
        owned.kill_tree(proc)


@windows_only
def test_tray_menu_choices():
    window = learner.TrayWindow.__new__(learner.TrayWindow)
    window.brain, window.user, opened = SimpleNamespace(paused=False), Mock(), Mock()
    window.choose(0, opened)  # menu closed without a choice
    window.choose(1, opened)
    opened.assert_called_once()
    window.choose(2, opened)
    assert window.brain.paused
    window.choose(2, opened)
    assert not window.brain.paused
    window.user.PostQuitMessage.assert_not_called()
    window.choose(3, opened)
    window.user.PostQuitMessage.assert_called_once_with(0)
