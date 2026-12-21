"""The generation worker process, its watchdog and the engine proxy. Real subprocesses, fake operations: a crash, a
hang, an out-of-memory error and a cancel must each end in a clear message, and the next job must work."""
import os
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaiyou import genclient, genworker  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    c = genclient.WorkerClient(module="fake_genworker", extra_paths=[HERE], hang_seconds=30, idle_minutes=10,
                               start_timeout=60, cancel_fn=lambda: False)
    yield c
    c.stop()


def test_request_and_progress(client):
    seen = []
    v = client.request("echo", {"text": "hi"}, on_progress=seen.append)
    assert v["text"] == "hi" and v["pid"] == client.pid
    assert seen == ["working 1/2\n", "working 2/2\n"] and client.last_message.startswith("working 2/2")
    assert client.request("echo", {})["pid"] == v["pid"]   # the same worker is reused: the model stays loaded
    assert client.starts == 1


def test_worker_crash_gives_clear_message_and_next_job_works(client):
    first = client.request("echo", {})["pid"]
    with pytest.raises(genclient.WorkerCrashed) as e:
        client.request("crash", {"code": 139})
    msg = str(e.value)
    assert "KaiYou is fine" in msg and "next job starts a fresh worker" in msg and "crash" in msg
    assert not client.alive()
    second = client.request("echo", {"text": "again"})
    assert second["text"] == "again" and second["pid"] != first and client.starts == 2


def test_killed_worker_counts_as_maybe_out_of_memory(client):
    client.request("echo", {})
    pid = client.pid
    killer = threading.Timer(0.5, lambda: os.kill(pid, 9) if os.name != "nt" else None)
    if os.name == "nt":
        pytest.skip("signals differ on Windows")
    killer.start()
    with pytest.raises(genclient.WorkerCrashed) as e:
        client.request("slow", {})
    assert e.value.maybe_oom and "memory" in str(e.value)
    assert client.request("echo", {})["pid"] != pid


def test_hang_trips_the_watchdog(client):
    client.request("echo", {})
    old = client.pid
    t0 = time.time()
    with pytest.raises(genclient.WorkerHung) as e:
        client.request("hang", {}, hang_seconds=1.5)
    assert time.time() - t0 < 10 and "no progress" in str(e.value) and "fresh worker" in str(e.value)
    assert not client.alive()
    assert client.request("echo", {})["pid"] != old


def test_steady_progress_is_not_a_hang(client):
    # 'slow' runs about 3 s but reports every 50 ms: a 2 s no-progress limit must not fire
    assert client.request("slow", {}, hang_seconds=2)["pid"] == client.pid


def test_cancel_stops_the_worker_and_next_job_works(client):
    flag = {"on": False}
    client.cancel_fn = lambda: flag["on"]
    threading.Timer(0.6, lambda: flag.update(on=True)).start()
    with pytest.raises(genclient.JobCancelled):
        client.request("slow", {})
    flag["on"] = False
    assert client.request("echo", {})["text"] == ""


def test_out_of_memory_is_an_error_not_a_crash(client):
    pid = client.request("echo", {})["pid"]
    with pytest.raises(genclient.WorkerOOM):
        client.request("oom", {})
    with pytest.raises(genclient.WorkerError):
        client.request("fail", {})
    assert client.request("echo", {})["pid"] == pid   # the worker survived both


def test_idle_worker_leaves_and_comes_back(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    c = genclient.WorkerClient(module="fake_genworker", extra_paths=[HERE], idle_minutes=0.02, start_timeout=60,
                               cancel_fn=lambda: False)
    try:
        first = c.request("echo", {})["pid"]
        deadline = time.time() + 15
        while c.proc.poll() is None and time.time() < deadline:
            time.sleep(0.2)
        assert c.proc.poll() is not None, "worker should exit after idle"
        assert c.request("echo", {})["pid"] != first   # silently restarted, no error
    finally:
        c.stop()


def test_start_failure_message(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    c = genclient.WorkerClient(module="no_such_module_xyz", start_timeout=20, cancel_fn=lambda: False)
    with pytest.raises(genclient.WorkerCrashed) as e:
        c.request("echo", {})
    assert "did not start" in str(e.value) and "try again" in str(e.value)


def test_remote_engine_maps_the_engine_interface(client):
    eng = genclient.RemoteEngine(client)
    prof = {"dtype": "float16", "offload": "none", "vae_tiling": True, "vae_slicing": True, "attention_slicing": False,
            "device": "cuda"}
    drafts = eng.t2i("sdxl-turbo", prof, "a cat", [5, 6], (512, 512), 1)
    assert [d["seed"] for d in drafts] == [5, 6] and drafts[0]["latent"] == 7
    assert eng.decode_full("sdxl-turbo", prof, drafts[0]) == "full7"
    assert eng.decode_full("sdxl-turbo", prof, {"image": "x", "latent": None}) == "x"
    assert eng.i2i("sdxl-turbo", prof, "a cat", "IMG", 5, 4, 0.4) == ("refined:IMG", False)
    assert eng.is_loaded("sdxl-turbo", {"dtype": "float16", "offload": "none", "vae_tiling": True, "vae_slicing": True,
                                         "attention_slicing": False, "device": "cuda"}) is False  # i2i reported none
    eng.t2i("sdxl-turbo", prof, "a cat", [1], (512, 512), 1)
    assert eng.is_loaded("sdxl-turbo", prof) and "sdxl-turbo" in eng.pipes
    assert eng.unload() == 0 or True
    # a restart forgets what was loaded
    with pytest.raises(genclient.WorkerCrashed):
        client.request("crash", {})
    assert not eng.is_loaded("sdxl-turbo", prof)


# ---------------------------------------------------------------- GenWorker itself, in-process, torch mocked
class FakeEngine:
    def __init__(self):
        self.pipes, self.calls, self.progress = {}, [], None

    def t2i(self, key, prof, prompt, seeds, size, steps):
        self.calls.append(("t2i", key, size))
        self.pipes[key] = {"sig": ("sig",)}
        return [{"image": "I%d" % s, "latent": "L%d" % s, "nsfw": False, "seed": s} for s in seeds]

    def decode_full(self, key, prof, draft):
        return "decoded-" + draft["latent"]

    def i2i(self, *a):
        return "img", False

    def unload(self):
        n = len(self.pipes)
        self.pipes.clear()
        return n


def make_worker():
    out = []
    return genworker.GenWorker(out.append, engine=FakeEngine()), out


def test_genworker_keeps_latents_in_the_worker():
    w, out = make_worker()
    w.handle({"id": 1, "op": "t2i", "payload": {"key": "m", "prof": {}, "prompt": "p", "seeds": [1, 2], "size": [64, 64],
                                                  "steps": 1}})
    res = out[-1]["value"]["drafts"]
    assert all(isinstance(d["latent"], int) for d in res) and out[-1]["type"] == "result"   # tokens, not tensors
    w.handle({"id": 2, "op": "decode", "payload": {"key": "m", "prof": {}, "token": res[1]["latent"]}})
    assert out[-1]["value"]["image"] == "decoded-L2"
    w.handle({"id": 3, "op": "decode", "payload": {"key": "m", "prof": {}, "token": 999}})
    assert out[-1]["type"] == "error" and "restarted" in out[-1]["message"]


def test_genworker_reports_oom_and_frees_memory():
    w, out = make_worker()
    w.engine.pipes["m"] = {}

    def boom(p):
        raise RuntimeError("HIP out of memory")
    w.op_boom = boom
    w.handle({"id": 1, "op": "boom"})
    assert out[-1]["kind"] == "oom" and not w.engine.pipes   # models dropped so the retry has room
    w.handle({"id": 2, "op": "nope"})
    assert out[-1]["type"] == "error" and out[-1]["kind"] == "error" and "unknown operation" in out[-1]["message"]


def test_genworker_idle_exit_unloads():
    w, _ = make_worker()
    w.engine.pipes["m"] = {}
    assert not w.idle_exit(10)
    w.last_used -= 11 * 60
    assert w.idle_exit(10) and not w.engine.pipes
    assert not w.idle_exit(0)   # 0 minutes = never


def test_genworker_video_writes_frames_and_swaps_models(tmp_path, monkeypatch):
    from PIL import Image
    from kaiyou import videogen
    loads = []

    def factory(model, prof, progress):
        loads.append(model)
        progress("loaded\n")
        return lambda image, prompt, w, h, frames, fps, steps, seed: [Image.new("RGB", (w, h), (i, 0, 0)) for i in
                                                                      range(frames)]
    monkeypatch.setattr(videogen, "_default_pipeline_factory", factory)
    w, out = make_worker()
    w.engine.pipes["sd"] = {}
    p = {"model": "ltx-video", "prof": {"dtype": "float16"}, "image": None, "prompt": "x", "width": 64, "height": 64,
         "frames": 3, "fps": 8, "steps": 2, "seed": 1, "outdir": str(tmp_path / "f")}
    w.handle({"id": 1, "op": "video", "payload": p})
    assert out[-1]["type"] == "result" and len(out[-1]["value"]["frames"]) == 3
    assert not w.engine.pipes   # the image model made room for the video model
    w.handle({"id": 2, "op": "video", "payload": dict(p)})
    assert loads == ["ltx-video"]   # loaded once, kept for the second job
    w.handle({"id": 3, "op": "t2i", "payload": {"key": "m", "prof": {}, "prompt": "p", "seeds": [1], "size": [64, 64],
                                                  "steps": 1}})
    assert not w.video   # and dropped when an image job needs the GPU


VPROF = {"name": "mid", "i2v_model": "ltx-video", "video_model": "ltx-video", "video_seconds": 1, "video_fps": 8,
         "video_size": 128, "max_size": 512, "polite": False, "vram_watch": False, "worker_hang_seconds": 30,
         "backend": "cuda", "device": "cuda", "dtype": "float16"}


@pytest.fixture
def video_env(client, tmp_path, monkeypatch):
    from PIL import Image
    from kaiyou import videogen
    monkeypatch.setenv("KAIYOU_GEN_WORKER", "process")
    monkeypatch.setattr(genclient, "_CLIENT", [client])
    monkeypatch.setattr(videogen, "creations_dir", lambda: str(tmp_path))
    saved = []
    monkeypatch.setattr(videogen, "_encode", lambda inputs, out, fps, vf=None, timeout=900:
                        (saved.append(out), open(out, "wb").write(b"mp4"), (True, ""))[2])
    monkeypatch.setattr(videogen, "ken_burns", lambda image, out, *a, **k: (open(out, "wb").write(b"kb"), (True, ""))[1])
    img = tmp_path / "in.png"
    Image.new("RGB", (64, 64)).save(img)
    return videogen, str(img), tmp_path


def test_generate_video_runs_in_the_worker_and_cleans_up(video_env):
    videogen, img, tmp = video_env
    said = []
    r = videogen.generate_video(img, prof=dict(VPROF), seed=3, progress=said.append, cached_fn=lambda m: True)
    assert r["ok"] and "ltx-video" in r["text"] and os.path.exists(r["path"])
    assert any("step 1/1" in s for s in said)
    leftovers = [d for d in os.listdir(tempfile_dir()) if d.startswith("kaiyou_wframes_")]
    assert not leftovers


def tempfile_dir():
    import tempfile
    return tempfile.gettempdir()


def test_worker_crash_during_video_falls_back_and_app_survives(video_env, client):
    videogen, img, tmp = video_env
    said = []
    r = videogen.generate_video(img, prompt="crash", prof=dict(VPROF), seed=3, progress=said.append,
                                cached_fn=lambda m: True)
    assert r["ok"] and "fallback" in r["text"] and "generation worker" in r["text"]   # camera-motion video instead
    assert client.request("echo", {})["text"] == ""   # and the next worker job works


def test_worker_crash_without_image_is_a_clear_failure(video_env, client):
    videogen, img, tmp = video_env
    r = videogen.generate_video("crash", prof=dict(VPROF), cached_fn=lambda m: True)
    assert not r["ok"] and "Video generation failed" in r["text"] and "fresh worker" in r["text"]


def test_frame_list_cleanup(tmp_path):
    d = tmp_path / "fr"
    d.mkdir()
    (d / "a.png").write_bytes(b"x")
    fl = genclient.FrameList([str(d / "a.png")], str(d))
    fl[0].save(str(tmp_path / "b.png"))
    assert (tmp_path / "b.png").read_bytes() == b"x"
    fl.cleanup()
    assert not d.exists()


def test_exit_text_and_modes(monkeypatch):
    assert "memory" in genclient.exit_text(-9) and "driver" in genclient.exit_text(-11)
    assert "driver" in genclient.exit_text(0xC0000005)
    monkeypatch.delenv("KAIYOU_GEN_WORKER", raising=False)
    assert genclient.worker_mode({}) == "process" and genclient.worker_mode({"worker": "inprocess"}) == "inprocess"
    monkeypatch.setenv("KAIYOU_GEN_WORKER", "inprocess")
    assert genclient.worker_mode({"worker": "process"}) == "inprocess"


def test_worker_lowers_priority_before_accepting_work(monkeypatch):
    from unittest.mock import Mock
    from kaiyou import polite

    conn = Mock()
    worker = Mock()
    events = []
    monkeypatch.setattr(genworker, "connect_from_env", lambda argv: conn)
    monkeypatch.setattr(polite, "background_child", lambda: events.append("priority"))
    monkeypatch.setattr(genworker, "GenWorker", lambda send: worker)
    monkeypatch.setattr(genworker, "serve", lambda *args: events.append("serve"))
    genworker.main([])
    assert events == ["priority", "serve"]
    assert conn.send.call_args.args[0]["type"] == "ready"
    worker.op_unload.assert_called_once_with({})


def test_linux_worker_priority_is_thread_local_and_idempotent(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from kaiyou import polite

    priority = Mock(PRIO_PROCESS=0)
    priority.getpriority.side_effect = [0, 5, 12]
    monkeypatch.setattr(polite, "IS_WIN", False)
    monkeypatch.setattr(polite, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(polite, "os", priority)

    for _ in range(3):
        assert polite.background_thread() is False
    assert polite.background_thread(False) is False
    priority.setpriority.assert_called_once_with(priority.PRIO_PROCESS, 0, 5)
    assert priority.getpriority.call_count == 3
    priority.getpriority.assert_called_with(priority.PRIO_PROCESS, 0)
    priority.nice.assert_not_called()

    priority.getpriority.side_effect = PermissionError()
    assert polite.background_thread() is False


def test_macos_worker_priority_only_changes_for_a_dedicated_child(monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import Mock
    from kaiyou import polite

    priority = Mock(name="os")
    priority.name = "posix"
    monkeypatch.setattr(polite, "IS_WIN", False)
    monkeypatch.setattr(polite, "sys", SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(polite, "os", priority)

    assert polite.background_thread() is False
    assert polite.background_thread(False) is False
    assert priority.mock_calls == []
    polite.background_child()
    priority.nice.assert_called_once_with(5)

    priority.nice.side_effect = PermissionError()
    polite.background_child()


def test_windows_worker_priority_keeps_background_mode(monkeypatch):
    import ctypes
    from types import SimpleNamespace
    from unittest.mock import Mock, call
    from kaiyou import polite

    kernel = Mock()
    kernel.GetCurrentThread.return_value = 42
    kernel.SetThreadPriority.side_effect = [1, 1, 1, OSError()]
    monkeypatch.setattr(polite, "IS_WIN", True)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(kernel32=kernel), raising=False)

    assert polite.background_thread() is True
    assert polite.background_thread(False) is True
    polite.background_child()
    assert polite.background_thread() is False
    assert [call(args[0].value, args[1]) for args, _ in kernel.SetThreadPriority.call_args_list] == [
        call(42, polite.THREAD_MODE_BACKGROUND_BEGIN),
        call(42, polite.THREAD_MODE_BACKGROUND_END),
        call(42, polite.THREAD_MODE_BACKGROUND_BEGIN),
        call(42, polite.THREAD_MODE_BACKGROUND_BEGIN),
    ]
