"""KaiYou for anyone: neutral defaults, first-run setup, hardware fixtures and chat failure handling.

Uses tests/mock_ollama.py with its failure switches. Nothing touches the network or a real ~/KaiYou.
"""
import importlib
import json
import os
import pkgutil
import socket
import sys
import threading
import time

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

import mock_ollama  # noqa: E402
from kaiyou import config, llm as llm_mod, model_setup  # noqa: E402


@pytest.fixture(scope="module")
def mock():
    srv = mock_ollama.start(0)
    yield srv
    srv.shutdown()


@pytest.fixture
def svc(tmp_path, mock, monkeypatch):
    mock_ollama.reset()
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setenv("KAIYOU_LEARN_DELAY", "0.3")
    os.makedirs(tmp_path / "data")
    with open(tmp_path / "data" / "config.json", "w") as f:
        json.dump({"ollama_url": f"http://127.0.0.1:{mock.server_address[1]}", "setup_done": True}, f)
    from kaiyou.service import KaiYouService
    s = KaiYouService(start_workers=False)
    yield s
    s.shutdown()
    mock_ollama.reset()


def chat(svc, text, conv=None):
    events = list(svc.chat(conv, text))
    return events, "".join(e["text"] for e in events if e["type"] == "token")


def last_error(events):
    errs = [e for e in events if e["type"] == "error"]
    assert errs, events
    return errs[-1]["text"]


def no_traceback(text):
    assert "Traceback" not in text and "File \"" not in text


# ------------------------------------------------------------------ neutral defaults and profile
def test_defaults_name_no_hobby_or_hardware(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    cfg = config.Config()
    text = json.dumps(cfg.as_dict()).lower()
    for word in ("producer", "fl studio", "beat", "3080"):
        assert word not in text
    assert cfg.get("setup_done") is False


def test_profile_shapes_personality(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    cfg = config.Config()
    cfg.update({"user_name": "Sam", "user_interests": "gardening", "tone": "short and direct"})
    p = cfg.get("personality")
    assert "Sam" in p and "gardening" in p and "short and direct" in p
    assert cfg.as_dict()["personality"] == config.DEFAULTS["personality"]  # stored text stays plain


def test_old_config_is_migrated_not_asked(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    os.makedirs(tmp_path / "data")
    with open(tmp_path / "data" / "config.json", "w") as f:
        json.dump({"personality": config._OLD_PERSONALITY, "model": "qwen3.5:9b"}, f)
    cfg = config.Config()
    assert "producer" not in cfg.as_dict()["personality"]
    assert "music production" in cfg.get("user_interests")
    assert cfg.get("setup_done") is True  # an existing install is not interviewed


# ------------------------------------------------------------------ hardware fixtures
def gpu(vendor, name, vram, integrated=False):
    return {"vendor": vendor, "name": name, "vram_gb": vram, "integrated": integrated}


HW = {
    "nvidia_3080": ({"gpus": [gpu("nvidia", "NVIDIA GeForce RTX 3080", 10)], "ram_gb": 32}, "qwen3.5:9b"),
    "nvidia_4090": ({"gpus": [gpu("nvidia", "NVIDIA GeForce RTX 4090", 24)], "ram_gb": 64}, "qwen3:14b"),
    "nvidia_1650": ({"gpus": [gpu("nvidia", "NVIDIA GeForce GTX 1650", 4)], "ram_gb": 16}, "qwen3.5:4b"),
    "amd_rx6800": ({"gpus": [gpu("amd", "AMD Radeon RX 6800", 16)], "ram_gb": 32}, "qwen3:14b"),
    "amd_rx580": ({"gpus": [gpu("amd", "AMD Radeon RX 580", 8)], "ram_gb": 16}, "qwen3.5:9b"),
    "intel_arc": ({"gpus": [gpu("intel", "Intel Arc A770", 16)], "ram_gb": 32}, "qwen3:14b"),
    "intel_igpu": ({"gpus": [gpu("intel", "Intel UHD Graphics 770", 0, True)], "ram_gb": 16}, "qwen3.5:2b"),
    "apple_m2_16": ({"gpus": [gpu("apple", "Apple M2", 16)], "ram_gb": 16}, "qwen3.5:9b"),
    "apple_m1_8": ({"gpus": [gpu("apple", "Apple M1", 8)], "ram_gb": 8}, None),
    "cpu_16": ({"gpus": [], "ram_gb": 16}, "qwen3.5:2b"),
    "cpu_4": ({"gpus": [], "ram_gb": 4}, "qwen3.5:0.8b"),
}


@pytest.mark.parametrize("key", sorted(HW))
def test_model_fits_hardware(key):
    hw, want = HW[key]
    rec = model_setup.recommend(hw)
    if want:
        assert rec["base"] == want, rec
    assert rec["num_ctx"] >= 4096
    assert model_setup.size_gb(rec["base"])  # every pick has a size to show before download
    text = model_setup.download_text(rec)
    assert rec["base"] in text and "GB" in text


def test_hardware_unknown_still_gives_a_model():
    assert model_setup.recommend({})["base"]


# ------------------------------------------------------------------ first-run setup
def test_first_run_flow_skippable_and_never_downloads_without_yes(svc, mock):
    svc.cfg.update({"setup_done": False})
    svc.setup.offered = False
    assert svc.needs_setup() is True
    ev, text = chat(svc, "/setup")
    assert "what should I call you" in text and "skip" in text
    ev, text = chat(svc, "my name is Sam", ev[0]["conv_id"])
    cid = ev[0]["conv_id"]
    assert svc.cfg.get("user_name") == "Sam"
    ev, text = chat(svc, "hiking and python", cid)
    assert svc.cfg.get("user_interests") == "hiking and python"
    ev, text = chat(svc, "2", cid)
    assert svc.cfg.get("tone") == "friendly and detailed"
    assert "Download now?" in text and "GB" in text
    assert mock_ollama.PULLED == []  # explained, nothing downloaded yet
    ev, text = chat(svc, "no", cid)
    assert mock_ollama.PULLED == []
    assert svc.cfg.get("setup_done") is True and svc.needs_setup() is False
    assert "Sam" in svc.cfg.get("personality")


def test_first_run_yes_downloads_and_applies(svc):
    svc.cfg.update({"setup_done": False, "model": "qwen3.5:9b"})
    svc.setup._detect = lambda: HW["cpu_16"][0]
    for msg in ("/setup", "skip", "skip", "skip"):
        ev, _ = chat(svc, msg)
    ev, text = chat(svc, "yes")
    assert "qwen3.5:2b" in mock_ollama.PULLED
    assert svc.cfg.get("model") == "qwen3.5-2b-agent"
    assert "all set" in text
    assert svc.cfg.get("setup_done") is True


def test_setup_skip_command(svc):
    svc.cfg.update({"setup_done": False})
    ev, text = chat(svc, "/setup skip")
    assert svc.cfg.get("setup_done") is True and "skipped" in text.lower()


def test_real_question_mid_setup_is_answered(svc):
    svc.cfg.update({"setup_done": False})
    chat(svc, "/setup")
    ev, text = chat(svc, "How do I compress a folder on my desktop?")
    assert "Mock answer" in text  # went to the model, not treated as a name
    assert svc.cfg.get("user_name") == ""


def test_setup_without_ollama_installed_explains(svc, monkeypatch):
    svc.cfg.update({"setup_done": False, "ollama_url": "http://127.0.0.1:%d" % _closed_port()})
    svc.llm._up = (0, False)
    monkeypatch.setattr(model_setup, "ollama_installed", lambda: False)
    for msg in ("/setup", "skip", "skip"):
        ev, _ = chat(svc, msg)
    ev, text = chat(svc, "skip")
    assert "not installed" in text and "ollama.com" in text
    assert svc.cfg.get("setup_done") is True


def test_profile_editable_by_command(svc):
    chat(svc, "/setup name Robin")
    chat(svc, "/setup interests chess")
    ev, text = chat(svc, "/setup show")
    assert "Robin" in text and "chess" in text


# ------------------------------------------------------------------ prompt responses: failures
def _closed_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def test_ollama_not_running(svc, monkeypatch):
    monkeypatch.setattr(model_setup, "ollama_installed", lambda: True)
    svc.cfg.update({"ollama_url": f"http://127.0.0.1:{_closed_port()}"})
    svc.llm._up = (0, False)
    ev, _ = chat(svc, "hello there")
    msg = last_error(ev)
    assert "isn't running" in msg and "Start it" in msg
    no_traceback(msg)


def test_ollama_not_installed(svc, monkeypatch):
    monkeypatch.setattr(model_setup, "ollama_installed", lambda: False)
    svc.cfg.update({"ollama_url": f"http://127.0.0.1:{_closed_port()}"})
    svc.llm._up = (0, False)
    ev, _ = chat(svc, "hello there")
    msg = last_error(ev)
    assert "isn't installed" in msg and "ollama.com" in msg


def test_model_missing_offers_pull_and_waits_for_yes(svc):
    svc.cfg.update({"model": "llama9:99b"})
    ev, _ = chat(svc, "hi")
    msg = last_error(ev)
    assert "isn't installed" in msg and "yes" in msg
    assert mock_ollama.PULLED == []
    cid = ev[0]["conv_id"]
    ev, text = chat(svc, "yes", cid)
    assert mock_ollama.PULLED == ["llama9:99b"] and "Installed" in text
    ev, text = chat(svc, "hi again", cid)
    assert "Mock answer" in text  # now it works


def test_model_missing_then_other_message_cancels_offer(svc):
    svc.cfg.update({"model": "llama9:99b"})
    chat(svc, "hi")
    svc.cfg.update({"model": "qwen3.5:9b"})
    chat(svc, "what is 2+2")
    ev, _ = chat(svc, "yes")
    assert mock_ollama.PULLED == []


def test_load_timeout_is_a_short_message_not_a_hang(svc):
    svc.llm.stream_timeout = 0.4
    mock_ollama.FAIL["delay"] = 2.0
    t0 = time.time()
    ev, _ = chat(svc, "hello")
    assert time.time() - t0 < 5
    msg = last_error(ev)
    assert "too long" in msg and "/lite" in msg
    no_traceback(msg)


def test_server_reports_load_timeout(svc):
    mock_ollama.FAIL["chat_error"] = {"qwen3.5:9b": (500, "timed out waiting for llama runner to start")}
    ev, _ = chat(svc, "hello")
    assert "too long to load" in last_error(ev)


def test_stream_cut_midway_keeps_partial_and_says_so(svc):
    mock_ollama.FAIL["reply"] = "one two three four five six seven eight"
    mock_ollama.FAIL["cut_after"] = 3
    ev, text = chat(svc, "count for me")
    assert text.startswith("one two three")
    msg = last_error(ev)
    assert "cut off" in msg
    cid = ev[0]["conv_id"]
    saved = svc.conversation(cid)["messages"][-1]["content"]
    assert saved.startswith("one two three") and "cut off" in saved


def test_stream_error_before_text(svc):
    mock_ollama.FAIL["stream_error"] = {"qwen3.5:9b": "something broke inside the runner"}
    ev, _ = chat(svc, "hello")
    msg = last_error(ev)
    assert "something broke" in msg
    no_traceback(msg)


def test_very_long_input_is_trimmed_to_num_ctx(svc):
    svc.cfg.update({"num_ctx": 2048})
    big = "word " * 60000  # about 300k characters
    ev, text = chat(svc, big)
    assert "Mock answer" in text
    sent = mock_ollama.LAST["messages"]
    assert llm_mod.estimate_tokens(sent) <= 2048
    assert "earlier messages were left out" in text or "left out" in text
    assert [e for e in ev if e["type"] == "error"] == []


def test_fit_messages_keeps_system_and_newest_user():
    msgs = [{"role": "system", "content": "SYS"}]
    for i in range(40):
        msgs += [{"role": "user", "content": f"q{i} " + "x" * 800}, {"role": "assistant", "content": "a" * 800}]
    msgs.append({"role": "user", "content": "the newest question"})
    out, trimmed = llm_mod.fit_messages(msgs, 2048)
    assert trimmed and out[0]["content"] == "SYS" and out[-1]["content"] == "the newest question"
    assert llm_mod.estimate_tokens(out) <= 2048
    same, trimmed = llm_mod.fit_messages(msgs[:3], 8192)
    assert not trimmed and same == msgs[:3]


def test_empty_reply_gets_a_message(svc):
    mock_ollama.FAIL["empty"] = True
    ev, _ = chat(svc, "say nothing")
    msg = last_error(ev)
    assert "empty answer" in msg


def test_non_utf8_output_does_not_crash(svc):
    mock_ollama.FAIL["bad_bytes"] = True
    ev, text = chat(svc, "tell me something")
    assert [e for e in ev if e["type"] == "error"] == []
    assert "answer about" in text and "\ufffd" in text


def test_stop_during_model_load_returns_quickly(svc):
    mock_ollama.FAIL["delay"] = 5.0
    out = {}

    def run():
        out["ev"] = list(svc.chat(None, "slow question"))

    t = threading.Thread(target=run)
    t0 = time.time()
    t.start()
    time.sleep(0.5)
    svc.stop()
    t.join(4)
    assert not t.is_alive() and time.time() - t0 < 4.5
    text = "".join(e.get("text", "") for e in out["ev"])
    assert "stopped" in text
    assert out["ev"][-1]["type"] == "done"


def test_stop_midway_keeps_partial(svc):
    mock_ollama.FAIL["reply"] = " ".join(f"w{i}" for i in range(400))
    events = []
    gen = svc.chat(None, "long answer please")
    for e in gen:
        events.append(e)
        if e["type"] == "token" and len(events) > 3:
            svc.stop()
    text = "".join(e.get("text", "") for e in events)
    assert "stopped" in text and events[-1]["type"] == "done"


def test_memory_failure_falls_back_to_lite(svc):
    mock_ollama.FAIL["chat_error"] = {"qwen3.5:9b": (500, "model requires more system memory (9.1 GiB) than is available (3.2 GiB)")}
    ev, text = chat(svc, "hello")
    assert [e for e in ev if e["type"] == "error"] == []
    assert "Mock answer" in text and "lite model 'qwen3.5:4b'" in text
    assert mock_ollama.LAST["model"] == "qwen3.5:4b"
    # the next message goes straight to the lite model instead of failing again
    ev, text = chat(svc, "and again", ev[0]["conv_id"])
    assert mock_ollama.LAST["model"] == "qwen3.5:4b"


def test_memory_failure_without_lite_model_is_clear(svc):
    mock_ollama.FAIL["chat_error"] = {"qwen3.5:9b": (500, "model requires more system memory (9.1 GiB) than is available (3.2 GiB)")}
    svc.cfg.update({"lite_model": "tiny:0.1b"})
    ev, _ = chat(svc, "hello")
    msg = last_error(ev)
    assert "needs more memory" in msg and "tiny:0.1b" in msg


def test_ask_api_also_falls_back(svc):
    mock_ollama.FAIL["chat_error"] = {"qwen3.5:9b": (500, "out of memory")}
    assert "Mock answer" in svc.ask("quick one")


# ------------------------------------------------------------------ OS portability
def test_every_module_imports_here():
    import kaiyou
    skipped = []
    for mod in pkgutil.walk_packages(kaiyou.__path__, "kaiyou."):
        name = mod.name
        if ".engines" in name or name.endswith("__main__"):
            continue
        try:
            importlib.import_module(name)
        except ImportError as e:
            if getattr(e, "name", "") in ("tkinter", "_tkinter") or "tkinter" in str(e):
                skipped.append(name)  # no Tk in this Python; the GUI tests cover these
                continue
            raise
    assert len(skipped) < 12


def test_windows_only_calls_fail_politely_off_windows(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    if sys.platform == "win32":
        pytest.skip("this test is about non-Windows systems")
    from kaiyou import model_setup as ms, polite, winstyle, hwprofile
    assert "OLLAMA_KEEP_ALIVE" in ms.set_keep_alive_env("10m")
    assert isinstance(polite.ok_to_work(), (tuple, bool, str, type(None), list))
    assert winstyle.apply(object()) in (None, False, True)
    assert polite.on_battery() in (True, False, None)
    assert isinstance(hwprofile.detect(refresh=True), dict)


def test_fl_companion_watcher_and_files_load_off_windows():
    import importlib.machinery
    import importlib.util
    import py_compile
    fl = os.path.join(os.path.dirname(ROOT), "fl-companion")
    loader = importlib.machinery.SourceFileLoader("fl_watcher", os.path.join(fl, "watcher.pyw"))
    spec = importlib.util.spec_from_loader("fl_watcher", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    if sys.platform != "win32":
        assert mod.CREATE_NO_WINDOW == 0
        assert mod.fl_running() is False  # no FL Studio here, and no tasklist call
    py_compile.compile(os.path.join(fl, "companion.pyw"), doraise=True)
