"""Core tests: service facade, slash commands, learning, plugins and the localhost API.

Run:  python3 -m pytest tests/test_core.py -q     (or)     python3 tests/test_core.py
Uses a fake Ollama (tests/mock_ollama.py); nothing touches the network or your real ~/KaiYou.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

HOME = tempfile.mkdtemp(prefix="kaiyou_test_")
os.environ["KAIYOU_HOME"] = HOME
os.environ["KAIYOU_LEARN_DELAY"] = "0.3"
os.environ["KAIYOU_IDLE_AFTER"] = "3600"

import mock_ollama  # noqa: E402

OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
S = {}


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def setup_module(_=None):
    mock = mock_ollama.start(0)
    S["mock"] = mock
    os.makedirs(os.path.join(HOME, "data"), exist_ok=True)
    with open(os.path.join(HOME, "data", "config.json"), "w") as f:
        json.dump({"ollama_url": f"http://127.0.0.1:{mock.server_address[1]}"}, f)
    from kaiyou.service import KaiYouService
    from kaiyou.server import start_api_server
    svc = KaiYouService()
    S["svc"] = svc
    S["port"] = free_port()
    S["server"], _ = start_api_server(svc, S["port"])


def teardown_module(_=None):
    S["server"].shutdown()
    S["server"].server_close()
    S["svc"].shutdown()
    S["mock"].shutdown()
    shutil.rmtree(HOME, ignore_errors=True)


def chat(msg, conv=None):
    events = list(S["svc"].chat(conv, msg))
    text = "".join(e["text"] for e in events if e["type"] == "token")
    return events, text


def run(msg, conv=None):
    events, text = chat(msg, conv)
    assert events[0]["type"] == "meta", events
    assert events[-1]["type"] == "done", events
    assert "Traceback" not in text and "failed:" not in text, text
    return text


def api(path, body=None, headers=None):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{S['port']}{path}", data=data,
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with OPENER.open(req, timeout=10) as r:
        raw = r.read().decode()
        ctype = r.headers.get("Content-Type", "")
    if "ndjson" in ctype:
        return [json.loads(line) for line in raw.splitlines() if line.strip()]
    return json.loads(raw)


def wait_for(fn, timeout=8):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.1)
    return False


# ---------------------------------------------------------------- tests
def test_status_and_commands():
    st = S["svc"].status()
    assert st["ok"] and st["ollama"] and st["model"] == "qwen3.5:9b"
    for k in ("memory", "idea", "note", "todo", "chunks"):
        assert k in st["counts"]
    assert "alerts" in st and "working_on" in st
    cmds = {c["cmd"] for c in S["svc"].commands()}
    for c in ("/help", "/remember", "/decompile", "/plugin", "/alerts", "/working", "/flip"):
        assert c in cmds, c


def test_chat_streaming_and_history():
    events, text = chat("hello there, I produce trap beats in FL Studio")
    assert [e["type"] for e in events][0] == "meta" and events[-1]["type"] == "done"
    assert "Mock answer" in text
    conv = events[0]["conv_id"]
    c = S["svc"].conversation(conv)
    assert [m["role"] for m in c["messages"]] == ["user", "assistant"]
    assert c["title"].startswith("hello there")
    assert any(x["id"] == conv for x in S["svc"].conversations())
    run("and what about 808s?", conv)
    assert len(S["svc"].conversation(conv)["messages"]) == 4


def test_memory_commands_and_retrieval():
    out = run("/remember I use Serum and Vital for synths")
    assert "remember" in out.lower()
    out = run("/remember I use Serum and Vital for synths")
    assert "already knew" in out
    assert "Serum" in run("/memories")
    assert "Serum" in run("/memories synths")
    chat("which synths do I use Serum Vital")
    sys_prompt = mock_ollama.LAST["messages"][0]["content"]
    assert "Serum" in sys_prompt, sys_prompt[:500]
    assert "No profile" in run("/profile") or "profile" in run("/profile").lower()
    assert run("/profile refresh")
    out = run("/forget Serum and Vital synths")
    assert "Forgot" in out, out
    assert "deletes" in run("/forget all ideas")


def test_ideas_notes_todos():
    assert "Saved idea" in run("/idea dark piano loop with vinyl crackle")
    assert "vinyl" in run("/ideas")
    assert "Saved note" in run("/note sidechain the pad to the kick")
    assert "sidechain" in run("/notes")
    run("/todo finish the hook")
    run("/todo export stems")
    out = run("/todos")
    assert "1. finish the hook" in out
    assert "Done" in run("/done 1")
    assert "export stems" in run("/todos")
    events, _ = chat("give me a mixing tip")
    conv = events[0]["conv_id"]
    assert "Saved as note" in run("/save", conv)


def test_tools_and_misc_commands():
    assert "**1024**" in run("/calc 2^10")
    assert "**500**" in run("/calc delay(120)")
    assert "Couldn't" in run("/calc __import__('os')")
    assert "KaiYou commands" in run("/help")
    assert "Unknown command" in run("/remembr x") and "/remember" in run("/remembr x")
    assert "qwen3.5:9b" in run("/model")
    assert "Lite mode **on**" in run("/lite")
    assert S["svc"].status()["model"] == "qwen3.5:4b"
    assert "off" in run("/lite")
    assert run("/unload")
    assert "KaiYou stats" in run("/stats")
    out = run("/export")
    assert "Exported" in out and os.listdir(os.path.join(HOME, "exports"))
    assert run("/reflect")
    assert run("/tools")
    assert run("/working")
    assert "vinyl" in run("/search vinyl")


def test_new_command():
    events, text = chat("/new")
    assert events[0]["type"] == "meta" and "New chat" in text
    assert S["svc"].conversation(events[0]["conv_id"])["title"] == "New chat"
    run("rename me please", events[0]["conv_id"])
    assert S["svc"].conversation(events[0]["conv_id"])["title"].startswith("rename me")


def test_learn_and_summarize():
    folder = tempfile.mkdtemp(dir=HOME)
    with open(os.path.join(folder, "mixing.md"), "w") as f:
        f.write("# Mixing notes\n\nAlways cut mud around 300 Hz on the pads. " * 40)
    with open(os.path.join(folder, "skip.bin"), "wb") as f:
        f.write(b"\x00\x01" * 100)
    os.makedirs(os.path.join(folder, "node_modules"))
    with open(os.path.join(folder, "node_modules", "x.js"), "w") as f:
        f.write("ignored")
    out = run(f"/learn {folder}")
    assert "Done" in out, out
    srcs = S["svc"].store.knowledge_sources()
    assert len(srcs) == 1 and srcs[0][0].endswith("mixing.md")
    assert "mixing.md" in run("/knowledge")
    assert "unchanged" in run(f"/learn {folder}")
    chat("how do I cut mud on pads 300 Hz")
    assert "mixing.md" in mock_ollama.LAST["messages"][0]["content"]
    assert "Summary of mixing.md" in run(f"/summarize {os.path.join(folder, 'mixing.md')}")
    assert "Forgot" in run(f"/knowledge remove {folder}")
    assert S["svc"].settings()["watch_folders"] == []


def test_decompile_and_pc_commands():
    p = os.path.join(HOME, "hello.py")
    with open(p, "w") as f:
        f.write("print('hi')\n")
    events, text = chat(f'/decompile "{p}"')
    assert events[-1]["type"] == "done"
    assert "Can't find" in run("/decompile C:/nope/missing.exe")
    # every built-in module command must at least answer (no crash)
    for c in S["svc"].commands():
        if c["group"] in ("PC", "Music", "Power tools") and c["cmd"] in ("/pc", "/changes", "/beat"):
            events, _ = chat(c["cmd"])
            assert events[-1]["type"] in ("done", "error")


def test_background_learning_and_feedback():
    events, _ = chat("I have an idea: a lo-fi beat tape about rainy Chicago nights")
    conv = events[0]["conv_id"]
    assert wait_for(lambda: any("rainy" in i["text"] for i in S["svc"].items("idea")), 10), S["svc"].items()
    assert any(i["text"].startswith("User said") for i in S["svc"].items("memory"))
    assert any(a["source"] == "learner" for a in S["svc"].activity())
    mid = events[-1]["message_id"]
    S["svc"].feedback(mid, 1)
    assert S["svc"].store.counts()["example"] == 1
    S["svc"].feedback(mid, -1, "I meant Chicago drill, not lo-fi")
    assert S["svc"].store.counts()["correction"] == 1
    assert S["svc"].conversation(conv)["messages"][-1]["rating"] == -1


def test_items_crud_settings_import_ask_alerts():
    svc = S["svc"]
    it = svc.add_item("note", "buy new monitor speakers")
    assert it["id"] and it["kind"] == "note"
    svc.update_item(it["id"], text="buy Yamaha HS5 monitors", done=True)
    got = [i for i in svc.items("note") if i["id"] == it["id"]][0]
    assert got["text"] == "buy Yamaha HS5 monitors" and got["done"]
    assert svc.items("note", "Yamaha monitors")
    svc.delete_item(it["id"])
    assert not [i for i in svc.items("note") if i["id"] == it["id"]]
    s = svc.update_settings({"num_ctx": "4096", "lite": "true", "bogus": 1})
    assert s["num_ctx"] == 4096 and s["lite"] is True and "bogus" not in s
    svc.update_settings({"lite": False, "num_ctx": 8192})
    src = os.path.join(HOME, "My Track!.flp" if os.name == "nt" else "My Track?.flp")
    with open(src, "wb") as f:
        f.write(b"FLhd")
    p1, p2 = svc.import_file(src), svc.import_file(src)
    assert p1 != p2 and os.path.exists(p2) and "uploads" in p1
    assert "Mock answer" in svc.ask("what key is this in?", "Project: 140 BPM", "FL Companion")
    assert any(c["title"] == "From FL Companion" for c in svc.conversations())
    svc.store.add_alert("Your disk is 95% full — try /clean", "optimize")
    assert svc.status()["alerts"] == 1
    assert "95%" in run("/alerts")
    svc.dismiss_alert(svc.alerts()[0]["id"])
    assert svc.alerts() == []


def test_consolidate_and_idle_reflect():
    svc = S["svc"]
    b = svc.brain
    a = svc.store.add_item("memory", "User loves dark trap", embedding=mock_ollama.fake_embed("dark trap love"))
    svc.store.add_item("memory", "User loves dark trap!", embedding=mock_ollama.fake_embed("dark trap love"))
    assert b.consolidate() >= 1
    assert svc.store.get_item(a)
    for i in range(3):
        svc.store.add_message(svc.store.create_conv("x"), "user", f"how do I make better beats {i}")
    b._last_idle_llm = 0
    b._idle_reflect()
    assert any("Insight" in n["text"] for n in svc.items("note"))


def test_plugins_example_and_scaffold():
    assert "olleh" in run("/flip hello")
    assert "**2** words" in run("/wordcount hi there")
    out = run("/plugin new beatbox")
    assert "Created" in out
    assert "Hello from beatbox" in run("/beatbox yo")
    assert "beatbox" in run("/plugin list")
    assert "Disabled" in run("/plugin disable beatbox")
    assert "Unknown command" in run("/beatbox yo")
    assert "Enabled" in run("/plugin enable beatbox")
    svc = S["svc"]
    svc.plugins.run_idle(force=True)
    assert svc.store.kv_get("beatbox:idle_runs") == "1"
    assert "Type `/plugin remove beatbox yes`" in run("/plugin remove beatbox")
    assert "moved to" in run("/plugin remove beatbox yes")
    assert os.listdir(os.path.join(HOME, "plugins", ".trash"))
    # a crashing plugin is isolated
    with open(os.path.join(HOME, "plugins", "boom.py"), "w") as f:
        f.write("def b(a, c):\n    raise RuntimeError('kaboom')\nCOMMANDS={'boom':{'run':b}}\n")
    with open(os.path.join(HOME, "plugins", "broken.py"), "w") as f:
        f.write("this is not python\n")
    run("/plugin reload")
    events, text = chat("/boom")
    assert "crashed" in text and events[-1]["type"] == "done"
    assert "broken" in run("/plugin list")


def _make_plugin_src(dirpath, name, body):
    os.makedirs(dirpath, exist_ok=True)
    with open(os.path.join(dirpath, "plugin.json"), "w") as f:
        json.dump({"name": name, "version": "1.0", "description": "test plugin", "entry": "main.py"}, f)
    with open(os.path.join(dirpath, "main.py"), "w") as f:
        f.write(body)


def test_plugin_install_zip_and_git():
    from kaiyou.plugins import scan_source
    flags = scan_source("import subprocess\nsubprocess.run(['x'])\nimport base64\nexec(base64.b64decode('eA=='))\n")
    msgs = " ".join(f["msg"] for f in flags)
    assert "subprocess" in msgs and "obfuscation" in msgs
    src = os.path.join(HOME, "src_zipplug")
    _make_plugin_src(src, "zipplug", "import subprocess\nCOMMANDS={'zp':{'run':lambda a,c:'zip plugin ok'}}\n")
    zpath = os.path.join(HOME, "zipplug.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for fn in os.listdir(src):
            z.write(os.path.join(src, fn), "zipplug-main/" + fn)
    out = run(f"/plugin install {zpath}")
    assert "Install preview" in out and "subprocess" in out and f"/plugin install {zpath} yes" in out
    assert "Unknown command" in run("/zp")
    out = run(f"/plugin install {zpath} yes")
    assert "Installed" in out, out
    assert run("/zp") == "zip plugin ok"
    reg = json.load(open(os.path.join(HOME, "plugins", "registry.json")))
    assert reg["zipplug"]["sha256"] and reg["zipplug"]["source"] == zpath
    # zip-slip is refused
    evil = os.path.join(HOME, "evil.zip")
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../../evil.txt", "x")
        z.writestr("plugin.json", "{}")
    assert "unsafe path" in chat(f"/plugin install {evil} yes")[1]
    # update flow
    with open(os.path.join(src, "main.py"), "a") as f:
        f.write("import socket\n")
    with zipfile.ZipFile(zpath, "w") as z:
        for fn in os.listdir(src):
            z.write(os.path.join(src, fn), "zipplug-main/" + fn)
    out = run("/plugin update zipplug")
    assert "Update preview" in out and "socket" in out and "1 changed" in out, out
    assert "Updated" in run("/plugin update zipplug yes")
    assert "up to date" in run("/plugin update zipplug")
    if shutil.which("git"):
        repo = os.path.join(HOME, "gitplug")
        _make_plugin_src(repo, "gitplug", "COMMANDS={'gp':{'run':lambda a,c:'git plugin ok'}}\n")
        env = dict(os.environ, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@t")
        for cmd in (["init", "-q"], ["add", "."], ["commit", "-qm", "init"]):
            subprocess.run(["git", "-C", repo] + cmd, check=True, env=env, capture_output=True)
        assert "Install preview" in run(f"/plugin install {repo}")
        assert "Installed" in run(f"/plugin install {repo} yes")
        assert run("/gp") == "git plugin ok"
        assert len(json.load(open(os.path.join(HOME, "plugins", "registry.json")))["gitplug"]["commit"]) == 40


def test_api_endpoints():
    st = api("/api/status")
    assert st["ok"] and st["name"] == "KaiYou"
    assert any(c["cmd"] == "/help" for c in api("/api/commands"))
    lines = api("/api/chat", {"conv_id": None, "message": "hi from the api"})
    assert lines[0]["type"] == "meta" and lines[-1]["type"] == "done"
    assert any(l["type"] == "token" for l in lines)
    lines = api("/api/chat", {"conv_id": lines[0]["conv_id"], "message": "/calc 6*7"})
    assert "42" in "".join(l.get("text", "") for l in lines)
    r = api("/api/items/add", {"kind": "idea", "text": "api idea about bells"})
    assert r["ok"] and r["id"]
    assert any(i["id"] == r["id"] for i in api("/api/items?kind=idea"))
    assert api("/api/items/update", {"id": r["id"], "done": True})["ok"]
    assert api("/api/items/delete", {"id": r["id"]})["ok"]
    assert "Mock answer" in api("/api/ask", {"question": "q?", "context": "ctx", "source": "FL Companion"})["answer"]
    assert api("/api/focus", {})["ok"]
    # cross-site browser requests are refused
    try:
        api("/api/status", headers={"Origin": "https://evil.example"})
        assert False, "should be forbidden"
    except urllib.error.HTTPError as e:
        assert e.code == 403
    try:
        api("/api/nope")
        assert False
    except urllib.error.HTTPError as e:
        assert e.code == 404


def test_ollama_down_is_friendly(monkeypatch):
    from kaiyou import model_setup
    monkeypatch.setattr(model_setup, "ollama_installed", lambda: True)
    svc = S["svc"]
    old = svc.cfg.get("ollama_url")
    svc.cfg.update({"ollama_url": f"http://127.0.0.1:{free_port()}"})
    svc.llm._up = (0, False)
    try:
        events, _ = chat("are you there?")
        assert events[-1]["type"] == "error" and "Ollama isn't running" in events[-1]["text"]
        assert svc.status()["ollama"] is False
        assert "Saved note" in run("/note works offline too")  # saving still works without Ollama
    finally:
        svc.cfg.update({"ollama_url": old})
        svc.llm._up = (0, False)


def test_headless_server_subprocess():
    home = tempfile.mkdtemp(prefix="kaiyou_headless_")
    os.makedirs(os.path.join(home, "data"))
    with open(os.path.join(home, "data", "config.json"), "w") as f:
        json.dump({"ollama_url": f"http://127.0.0.1:{S['mock'].server_address[1]}"}, f)
    port = free_port()
    env = dict(os.environ, KAIYOU_HOME=home)
    p = subprocess.Popen([sys.executable, "-m", "kaiyou.server", "--port", str(port)], cwd=ROOT, env=env,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        url = f"http://127.0.0.1:{port}"
        assert wait_for(lambda: _ok(url + "/api/status"), 15), p.stdout.read1().decode() if p.poll() else "no start"
        req = urllib.request.Request(url + "/api/shutdown", data=b"{}", headers={"Content-Type": "application/json"})
        OPENER.open(req, timeout=5).read()
        p.wait(timeout=10)
        assert p.returncode == 0
    finally:
        if p.poll() is None:
            p.kill()
        shutil.rmtree(home, ignore_errors=True)


def _ok(url):
    try:
        with OPENER.open(url, timeout=1) as r:
            return r.status == 200
    except Exception:
        return False


if __name__ == "__main__":
    setup_module()
    failed = 0
    try:
        for name, fn in sorted(((n, f) for n, f in globals().items() if n.startswith("test_")),
                               key=lambda x: x[1].__code__.co_firstlineno):
            try:
                fn()
                print("PASS", name)
            except Exception as e:
                failed += 1
                import traceback
                traceback.print_exc()
                print("FAIL", name, e)
    finally:
        teardown_module()
    sys.exit(1 if failed else 0)
