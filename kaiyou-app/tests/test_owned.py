"""Closing KaiYou stops what it started, and nothing else. Uses real processes."""
import os
import subprocess
import sys
import time

import psutil
import pytest

from kaiyou import owned

SLEEP = [sys.executable, "-c", "import time; time.sleep(60)"]
PARENT = [sys.executable, "-c", "import subprocess, sys, time\n"
          "print(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']).pid, flush=True)\n"
          "time.sleep(60)"]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(owned, "_procs", [])
    monkeypatch.setattr(owned, "_ollama", [])
    yield
    for p in owned.running():
        owned.kill_tree(p)


def gone(pid):
    end = time.time() + 5
    while time.time() < end:
        if not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE:
            return True
        time.sleep(0.05)
    return False


def test_stop_all_ends_tracked_processes_and_their_children_only():
    other = subprocess.Popen(SLEEP)
    mine = owned.track(subprocess.Popen(PARENT, stdout=subprocess.PIPE, text=True))
    try:
        child = int(mine.stdout.readline())
        assert owned.stop_all() == 1
        assert gone(mine.pid) and gone(child)
        assert other.poll() is None  # not ours
    finally:
        other.kill()
        mine.stdout.close()


def started(monkeypatch):
    """start_ollama with a harmless stand-in for the server."""
    real = subprocess.Popen
    monkeypatch.setattr(owned.subprocess, "Popen", lambda cmd, **kw: real(SLEEP, **kw))
    proc = owned.start_ollama(sys.executable, dict(os.environ))
    monkeypatch.setattr(owned.subprocess, "Popen", real)
    return proc


def test_own_ollama_stops_when_nothing_is_loaded(monkeypatch):
    proc = started(monkeypatch)
    left = [["a:latest"], []]  # our model is still unloading on the first look
    assert owned.stop_ollama(lambda: left.pop(0)) and gone(proc.pid)


def test_own_ollama_stays_for_another_program(monkeypatch):
    proc = started(monkeypatch)
    assert not owned.stop_ollama(lambda: ["someone-elses-model"], wait=0.1)
    assert proc.poll() is None
    owned.kill_tree(proc)


def test_own_ollama_stays_when_its_state_is_unknown(monkeypatch):
    proc = started(monkeypatch)

    def broken():
        raise OSError("no answer")
    assert not owned.stop_ollama(broken) and proc.poll() is None
    owned.kill_tree(proc)


def test_ollama_that_was_already_running_is_never_touched():
    assert not owned.stop_ollama(lambda: pytest.fail("must not even ask"))


def test_service_shutdown_stops_everything(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    from kaiyou.service import KaiYouService
    svc = KaiYouService(start_workers=False)
    unloaded, loaded = [], [svc.cfg.active_model(), svc.cfg.get("embed_model") + ":latest"]
    monkeypatch.setattr(svc.llm, "is_up", lambda **kw: True)
    monkeypatch.setattr(svc.llm, "loaded_models", lambda: [] if unloaded else loaded)
    monkeypatch.setattr(svc.llm, "unload", unloaded.append)
    server = started(monkeypatch)
    worker = owned.track(subprocess.Popen(SLEEP))
    svc.shutdown()
    assert unloaded == [svc.cfg.active_model(), svc.cfg.get("embed_model")]
    assert gone(server.pid) and gone(worker.pid) and not owned.running()
