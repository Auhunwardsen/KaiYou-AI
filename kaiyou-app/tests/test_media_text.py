"""Video and audio as text: stand-in processes, no network, no real tools."""
import json
import os
import subprocess
import sys
import tempfile
import time
import types

import psutil
import pytest

from kaiyou import media_text as mt
from kaiyou import owned

FAKE = r'''
import json, os, sys, time
a = sys.argv[1:]
env = os.environ
if env.get("FAKE_PIDFILE"):
    open(env["FAKE_PIDFILE"], "w").write(str(os.getpid()))
if env.get("FAKE_HANG"):
    time.sleep(60)
if "pip" in a:
    if env.get("FAKE_FAIL") == "pip":
        sys.exit(1)
    t = a[a.index("--target") + 1]
    for d in ("yt_dlp", "faster_whisper"):
        os.makedirs(os.path.join(t, d))
    open(os.path.join(t, "yt_dlp", "__init__.py"), "w").close()
elif "yt_dlp" in a:
    if env.get("FAKE_FAIL") == "ytdlp":
        print("ERROR: Sign in to confirm your age")
        sys.exit(1)
    if "-J" in a:
        print(env["FAKE_INFO"])
    elif "--write-subs" in a or "--write-auto-subs" in a:
        open("sub.en.vtt", "w").write("WEBVTT\n\n00:00.000 --> 00:02.000\nhello captions\n")
    elif "-f" in a:
        open("audio.m4a", "wb").write(b"x" * 1000)
else:
    job = json.load(open(a[-2]))
    if a[-3] == "_model":
        if env.get("FAKE_FAIL") == "model":
            json.dump({"error": "The speech tool failed (OSError)."}, open(a[-1], "w"))
            sys.exit(0)
        os.makedirs(job["dest"])
        open(os.path.join(job["dest"], "model.bin"), "w").close()
        json.dump({}, open(a[-1], "w"))
    else:
        out = {"error": "That recording is longer than 4 hours."} if env.get("FAKE_LONG") else \
            {"text": "[0:00] spoken words", "seconds": 5.0, "language": "en"}
        json.dump(out, open(a[-1], "w"))
'''


@pytest.fixture
def box(monkeypatch, tmp_path):
    home, tmpd = tmp_path / "home", tmp_path / "tmp"
    tmpd.mkdir()
    monkeypatch.setenv("KAIYOU_HOME", str(home))
    monkeypatch.setattr(tempfile, "tempdir", str(tmpd))
    monkeypatch.setattr(owned, "_procs", [])
    script = tmp_path / "fake.py"
    script.write_text(FAKE)
    calls = []

    def launch(args, extra, cwd, log):
        calls.append(args)
        return owned.track(subprocess.Popen([sys.executable, str(script)] + args, cwd=cwd, stdout=log,
                                            stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL))

    monkeypatch.setattr(mt, "_launch", launch)
    monkeypatch.setitem(sys.modules, "kaiyou.readers", types.SimpleNamespace(
        subtitle_text=lambda raw: " ".join(x for x in raw.splitlines() if x and "-->" not in x and x != "WEBVTT")))
    monkeypatch.setattr("kaiyou.readers", sys.modules["kaiyou.readers"], raising=False)
    info = {"title": "T; rm -rf", "duration": 60, "language": "en", "subtitles": {"en": [{}]},
            "formats": [{"format_id": "140", "vcodec": "none", "acodec": "aac", "abr": 128, "filesize": 5000},
                        {"format_id": "139", "vcodec": "none", "acodec": "aac", "abr": 48, "filesize": 900},
                        {"format_id": "18", "vcodec": "avc1", "acodec": "aac", "filesize": 10}]}
    monkeypatch.setenv("FAKE_INFO", json.dumps(info))
    box.info, box.calls, box.tmpd, box.home = info, calls, tmpd, home
    yield box
    for p in owned.running():
        owned.kill_tree(p)


def setup_ready(home):
    d = home / "tools" / "media"
    (d / "yt_dlp").mkdir(parents=True)
    (d / "yt_dlp" / "__init__.py").write_text("")
    (d / "faster_whisper").mkdir()
    (d / "models" / "base").mkdir(parents=True)
    (d / "models" / "base" / "model.bin").write_text("")
    (d / "ready.json").write_text(json.dumps({"video_links": True, "speech": True}))


def test_not_set_up(box):
    assert mt.ready() == {"video_links": False, "speech": False}
    with pytest.raises(mt.MediaError):
        mt.transcribe(__file__)
    with pytest.raises(mt.MediaError):
        mt.fetch_video("https://example.com/v", 10**6, 0)
    assert str(box.home) in mt.setup_text() and "MB" in mt.setup_text()


def test_captions(box):
    setup_ready(box.home)
    r = mt.fetch_video("https://example.com/v", 10**6, 500000)
    assert r["kind"] == "captions" and "hello captions" in r["text"] and r["title"] == "T; rm -rf"
    for c in box.calls:
        assert "--ignore-config" in c and "--no-playlist" in c and c[-2] == "--" and c[-1] == "https://example.com/v"
        assert "T; rm -rf" not in " ".join(c)
    assert not os.listdir(box.tmpd)


def test_audio(box, tmp_path):
    setup_ready(box.home)
    del box.info["subtitles"]
    os.environ["FAKE_INFO"] = json.dumps(box.info)
    asked = []
    r = mt.fetch_video("https://example.com/v", 10**6, 500000, reserve=lambda n: asked.append(n) or True)
    assert r["kind"] == "speech" and r["text"] == "[0:00] spoken words" and r["bytes"] == 1000
    assert asked == [900]
    dl = [c for c in box.calls if "-f" in c][0]
    assert dl[dl.index("-f") + 1] == "139" and "--limit-rate" in dl and "--max-filesize" in dl
    assert not os.listdir(box.tmpd)


def test_reserve_refused(box):
    setup_ready(box.home)
    del box.info["subtitles"]
    os.environ["FAKE_INFO"] = json.dumps(box.info)
    with pytest.raises(mt.Stopped, match="daily download limit"):
        mt.fetch_video("https://example.com/v", 10**6, 0, reserve=lambda n: False)
    assert not any("-f" in c for c in box.calls) and not os.listdir(box.tmpd)


def test_stop_kills_and_cleans(box, monkeypatch, tmp_path):
    setup_ready(box.home)
    pidfile = tmp_path / "pid"
    monkeypatch.setenv("FAKE_HANG", "1")
    monkeypatch.setenv("FAKE_PIDFILE", str(pidfile))
    src = tmp_path / "a.wav"
    src.write_bytes(b"x")
    ticks = []

    def stop():
        ticks.append(1)
        return "a game started" if os.path.exists(pidfile) else None

    with pytest.raises(mt.Stopped, match="a game started"):
        mt.transcribe(str(src), stop)
    pid = int(pidfile.read_text())
    end = time.time() + 5
    while psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE and time.time() < end:
        time.sleep(0.05)
    assert not psutil.pid_exists(pid) or psutil.Process(pid).status() == psutil.STATUS_ZOMBIE
    assert not os.listdir(box.tmpd)


def test_transcribe_and_too_long(box, monkeypatch, tmp_path):
    setup_ready(box.home)
    src = tmp_path / "a.wav"
    src.write_bytes(b"x")
    r = mt.transcribe(str(src))
    assert r == {"title": "a", "text": "[0:00] spoken words", "seconds": 5.0, "language": "en"}
    monkeypatch.setenv("FAKE_LONG", "1")
    with pytest.raises(mt.MediaError, match="4 hours"):
        mt.transcribe(str(src))
    with pytest.raises(mt.MediaError, match="not found"):
        mt.transcribe(str(tmp_path / "nope.wav"))
    assert not os.listdir(box.tmpd)


def test_live_long_and_bad_url(box):
    setup_ready(box.home)
    for patch, msg in (({"is_live": True}, "Live"), ({"duration": 5 * 3600}, "4 hours")):
        os.environ["FAKE_INFO"] = json.dumps(dict(box.info, **patch))
        with pytest.raises(mt.MediaError, match=msg):
            mt.fetch_video("https://example.com/v", 10**6, 0)
    for bad in ("--exec=calc", "file:///etc/passwd", "https://a b", "", None):
        with pytest.raises(mt.MediaError):
            mt.fetch_video(bad, 10**6, 0)
    os.environ["FAKE_FAIL"] = "ytdlp"
    try:
        with pytest.raises(mt.MediaError, match="login or an age check"):
            mt.fetch_video("https://example.com/v", 10**6, 0)
    finally:
        del os.environ["FAKE_FAIL"]
    assert not os.listdir(box.tmpd)


def test_install_ok_and_failures(box, monkeypatch):
    out = "".join(mt.install())
    assert "Done" in out and mt.ready() == {"video_links": True, "speech": True}
    assert not os.path.exists(mt.tools_dir() + ".new")
    import shutil
    shutil.rmtree(mt.tools_dir())
    for where in ("pip", "model"):
        monkeypatch.setenv("FAKE_FAIL", where)
        out = "".join(mt.install())
        assert "Setup failed" in out
        assert mt.ready() == {"video_links": False, "speech": False}
        assert not os.path.exists(mt.tools_dir()) and not os.path.exists(mt.tools_dir() + ".new")


def test_process_flags(monkeypatch, tmp_path):
    seen = {}

    class P:
        pid = 1

        def poll(self):
            return 0

    def popen(cmd, **kw):
        seen.update(cmd=cmd, **kw)
        return P()

    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(owned, "track", lambda p: p)
    monkeypatch.setattr(sys, "executable", sys.executable)
    mt._launch(["-m", "kaiyou.media_text"], str(tmp_path), str(tmp_path), None)
    assert seen["cmd"][1] == "-B" and seen["cmd"][2:] == ["-m", "kaiyou.media_text"]
    assert seen["creationflags"] == mt.FLAGS and seen["env"]["PYTHONNOUSERSITE"] == "1"
    if sys.platform == "win32":
        assert mt.FLAGS == 0x08000000 | 0x00004000
    assert str(tmp_path) in seen["env"]["PYTHONPATH"]
    assert ".mp3" in mt.MEDIA_EXT and ".exe" not in mt.MEDIA_EXT


def test_marks():
    assert mt._mark(5) == "[0:05]" and mt._mark(61) == "[1:01]" and mt._mark(3725) == "[1:02:05]"
