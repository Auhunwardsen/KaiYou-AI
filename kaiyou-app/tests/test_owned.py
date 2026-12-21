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
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))  # start_ollama writes a small file there
    monkeypatch.setattr(owned, "_procs", [])
    monkeypatch.setattr(owned, "_ollama", [])
    yield
    for p in owned.running():
        owned.kill_tree(p)


def ended(pid):
    try:
        return psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    except psutil.NoSuchProcess:
        return True


def gone(pid):
    end = time.time() + 5
    while time.time() < end:
        if ended(pid):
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


CRASHER = ("import subprocess, sys, time\n"
           "from kaiyou import owned\n"
           "p = owned.track(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']))\n"
           "print(p.pid, flush=True)\n"
           "time.sleep(60)")


def test_tracked_process_ends_when_kaiyou_is_killed_hard():
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.dirname(owned.__file__)))
    parent = subprocess.Popen([sys.executable, "-c", CRASHER], stdout=subprocess.PIPE, text=True, env=env)
    child = None
    try:
        child = int(parent.stdout.readline())
        assert psutil.pid_exists(child)
        parent.kill()  # no cleanup code runs
        parent.wait(10)
        assert gone(child)
    finally:
        parent.stdout.close()
        if child and psutil.pid_exists(child):
            psutil.Process(child).kill()


@pytest.fixture
def ours(tmp_path, monkeypatch):
    """A stand-in server whose process name contains "ollama", and a state file in a temporary profile."""
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    exe = tmp_path / ("ollama-standin.exe" if sys.platform == "win32" else "ollama-standin")
    try:
        if sys.platform == "win32":
            import shutil
            shutil.copy(sys.executable, exe)
            for dll in ("python3.dll", f"python{sys.version_info[0]}{sys.version_info[1]}.dll",
                        "vcruntime140.dll", "vcruntime140_1.dll"):
                src = os.path.join(os.path.dirname(sys.executable), dll)
                if os.path.exists(src):
                    shutil.copy(src, tmp_path / dll)
        else:
            os.symlink(sys.executable, exe)
        proc = subprocess.Popen([str(exe), "-c", "import time; time.sleep(60)"],
                                env=dict(os.environ, PYTHONHOME=sys.base_prefix))
    except OSError:
        pytest.skip("cannot make a stand-in process with this name")
    time.sleep(0.5)
    if "ollama" not in psutil.Process(proc.pid).name().lower():
        proc.kill()
        pytest.skip("stand-in process name does not contain ollama here")
    yield proc
    proc.kill()


def test_earlier_ollama_of_ours_is_adopted_and_stopped(ours):
    owned._write_ours(ours.pid, psutil.Process(ours.pid).create_time())
    assert owned.adopt_ollama()
    assert owned.stop_ollama(lambda: []) and gone(ours.pid)
    assert not os.path.exists(owned._ours_file())


def test_adoption_refuses_wrong_creation_time(ours):
    owned._write_ours(ours.pid, psutil.Process(ours.pid).create_time() - 100)
    assert not owned.adopt_ollama() and not owned.running()


def test_adoption_refuses_reused_pid(ours):
    stranger = subprocess.Popen(SLEEP)  # a process that is not ollama
    try:
        owned._write_ours(stranger.pid, psutil.Process(stranger.pid).create_time())
        assert not owned.adopt_ollama() and not owned.running()
        assert stranger.poll() is None
    finally:
        stranger.kill()


def test_adoption_refuses_when_nothing_was_recorded(ours):
    assert not owned.adopt_ollama()


def test_service_exit_never_queries_an_external_model_server(monkeypatch):
    from kaiyou.service import KaiYouService
    svc = KaiYouService(start_workers=False)
    monkeypatch.setattr(svc.llm, "_open", lambda *a, **kw: pytest.fail("foreign server"))
    svc.shutdown()


def test_service_shares_one_injected_provider_and_closes_it_once():
    from unittest.mock import create_autospec
    from kaiyou.inference import InferenceProvider
    from kaiyou.service import KaiYouService

    provider = create_autospec(InferenceProvider, instance=True, spec_set=True)
    svc = KaiYouService(start_workers=False, provider=provider)
    try:
        assert svc.brain.llm is svc.team.pool.model is svc.setup.llm is provider
        assert list(svc.chat(None, "/new"))[-1]["type"] == "done"
        provider.chat.assert_not_called()
        provider.chat_stream.assert_not_called()
    finally:
        svc.shutdown()
        svc.shutdown()
    provider.cancel_all.assert_called_once_with()
    provider.close.assert_called_once_with()
    provider.unload.assert_not_called()
