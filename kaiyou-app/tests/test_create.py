"""Create + hardware profiles: no GPU, no downloads. Pipelines, pip and detection are mocked."""
import json
import os
import re
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaiyou import create, hwprofile  # noqa: E402


def hw(vendor=None, name="", vram=None, ram=32, os_="windows", py="3.13", cpu="Intel Core i7-13700K"):
    gpus = [hwprofile._gpu(name, vram * 1024 ** 3 if vram else None, vendor, "test")] if vendor else []
    h = {"os": os_, "gpus": gpus, "ram_gb": ram, "python": py,
         "cpu": {"name": cpu, "vendor": "intel" if "Intel" in cpu else "amd", "threads": 24}}
    h["gpu"] = hwprofile.best_gpu(h)
    return h


class FakeCfg:
    def __init__(self, data=None):
        self.data = {"create": dict(data or {})}

    def get(self, k, d=None):
        return json.loads(json.dumps(self.data.get(k, d)))

    def update(self, p):
        self.data.update(json.loads(json.dumps(p)))


@pytest.fixture(autouse=True)
def home(monkeypatch):
    d = tempfile.mkdtemp()
    monkeypatch.setenv("KAIYOU_HOME", d)
    monkeypatch.setattr(create, "busy_reason", lambda: None)
    monkeypatch.setattr(create, "_free_llm", lambda prof: None)
    create._state["last_image"] = None
    return d


RTX3080 = hw("nvidia", "NVIDIA GeForce RTX 3080", 10)


# ------------------------------------------------------------------ hardware -> backend + profile
@pytest.mark.parametrize("h,backend,profile", [
    (RTX3080, "cuda", "mid"),
    (hw("nvidia", "NVIDIA GeForce RTX 4090", 24), "cuda", "high"),
    (hw("nvidia", "NVIDIA GeForce GTX 1660", 6), "cuda", "low"),
    (hw("nvidia", "NVIDIA GeForce GTX 1050", 2), "cuda", "cpu"),
    (hw("amd", "AMD Radeon RX 7800 XT", 16, py="3.12"), "rocm", "high"),
    (hw("amd", "AMD Radeon RX 6600", 8), "directml", "mid"),
    (hw("amd", "AMD Radeon RX 6700 XT", 12, os_="linux"), "rocm", "mid"),
    (hw("amd", "AMD Radeon(TM) Graphics", 0.5), "cpu", "cpu"),
    (hw("intel", "Intel(R) Arc(TM) A770 Graphics", 16), "xpu", "high"),
    (hw("intel", "Intel(R) Arc(TM) B580 Graphics", 12), "xpu", "mid"),
    (hw("intel", "Intel(R) UHD Graphics 770", 0.1), "cpu", "cpu"),
    (hw("apple", "Apple Silicon GPU", 16, ram=16, os_="mac"), "mps", "mid"),
    (hw(None), "cpu", "cpu"),
])
def test_backend_and_profile(h, backend, profile):
    assert hwprofile.pick_backend(h)["backend"] == backend
    assert hwprofile.pick_profile(h) == profile


def test_low_ram_caps_profile():
    assert hwprofile.pick_profile(hw("nvidia", "NVIDIA GeForce RTX 3080", 10, ram=8)) == "low"


def test_profile_settings_per_tier():
    p = hwprofile.get_profile(FakeCfg(), RTX3080)
    assert (p["name"], p["image_model"], p["dtype"], p["offload"], p["device"]) == \
        ("mid", "sdxl-turbo", "float16", "none", "cuda")
    cpu = hwprofile.get_profile(FakeCfg(), hw(None))
    assert cpu["dtype"] == "float32" and cpu["image_model"] == "sd-turbo" and cpu["device"] == "cpu"
    eight = hwprofile.get_profile(FakeCfg(), hw("nvidia", "NVIDIA GeForce RTX 3070", 8))
    assert eight["name"] == "mid" and eight["offload"] == "model"
    dml = hwprofile.get_profile(FakeCfg(), hw("amd", "AMD Radeon RX 6600", 8))
    assert dml["backend"] == "directml" and dml["offload"] == "none"


def test_overrides_and_pinned_profile():
    cfg = FakeCfg({"profile": "low", "overrides": {"drafts": 6, "refine": "off", "bogus": 1}})
    p = hwprofile.get_profile(cfg, RTX3080)
    assert p["name"] == "low" and p["pinned"] and p["drafts"] == 6 and p["refine"] is False
    with pytest.raises(ValueError):
        hwprofile.coerce("offload", "maybe")


def test_parsers():
    assert hwprofile.parse_nvidia_smi("NVIDIA GeForce RTX 3080, 10240, 9000\n")[0]["vram_gb"] == 10.0
    wmi = json.dumps([{"Name": "AMD Radeon RX 7900 XTX", "AdapterRAM": 4293918720,
                       "PNPDeviceID": "PCI\\VEN_1002&DEV_744C"},
                      {"Name": "Microsoft Basic Display Adapter", "AdapterRAM": 0}])
    g = hwprofile.parse_wmi_json(wmi)
    assert len(g) == 1 and g[0]["vendor"] == "amd" and g[0]["capped"]
    csv = "Node,AdapterRAM,Name,PNPDeviceID\nPC,1073741824,Intel(R) Arc(TM) A380 Graphics,PCI\\VEN_8086&DEV_56A5\n"
    assert hwprofile.parse_wmic_csv(csv)[0]["vendor"] == "intel"
    rocm = json.dumps({"card0": {"Card Series": "Radeon RX 7900 XTX", "VRAM Total Memory (B)": str(24 * 1024 ** 3)}})
    assert hwprofile.parse_rocm_smi(rocm)[0]["vram_gb"] == 24.0
    merged = hwprofile._merge([g, [hwprofile._gpu("AMD Radeon RX 7900 XTX", 24 * 1024 ** 3, "amd", "registry")]])
    assert merged[0]["vram_gb"] == 24.0  # the registry beats WMI's 4 GB cap


def test_detect_uses_probe(monkeypatch):
    monkeypatch.setattr(hwprofile, "_probe", lambda: hw("intel", "Intel(R) Arc(TM) A770 Graphics", 16))
    try:
        assert hwprofile.detect(refresh=True)["gpu"]["vendor"] == "intel"
    finally:
        hwprofile._cache.clear()


def test_hardware_change_notice_once_and_overrides():
    cfg = FakeCfg()
    assert hwprofile.check_hardware_change(cfg, RTX3080) is None  # first run: remembered silently
    assert hwprofile.check_hardware_change(cfg, RTX3080) is None
    hwprofile.save_settings({"profile": "mid", "overrides": {"drafts": 3, "refine_size": 1536, "backend": "cuda"}}, cfg)
    smaller = hw("amd", "AMD Radeon RX 6500 XT", 4)
    msg = hwprofile.check_hardware_change(cfg, smaller)
    assert "New GPU detected: AMD Radeon RX 6500 XT" in msg and "low profile" in msg
    s = hwprofile.settings(cfg)
    assert s["profile"] == "auto" and s["overrides"] == {"drafts": 3}
    assert hwprofile.check_hardware_change(cfg, smaller) is None  # told once
    assert "high profile" in hwprofile.check_hardware_change(cfg, hw("nvidia", "NVIDIA GeForce RTX 5090", 32))


def test_encoder_hint_uses_hwenc(monkeypatch):
    from kaiyou import hwenc
    seen = {}
    monkeypatch.setattr(hwenc, "preference", lambda: "auto")
    monkeypatch.setattr(hwenc, "pick", lambda fam, pref=None: (seen.update(pref=pref), ("h264_amf", "amd"))[1])
    assert hwprofile.encoder_hint(hw("amd", "AMD Radeon RX 7800 XT", 16)) == ["h264_amf", "libx264"]
    assert seen["pref"] == "amd"


# ------------------------------------------------------------------ naming + sidecar + flags
def test_naming_and_sidecar(home):
    p = create.out_path("image", "A red Fox, in the SNOW!! at night", "png", stamp="20261218-101500")
    assert os.path.basename(p) == "image_20261218-101500_a-red-fox-in-the.png"
    open(p, "w").close()
    assert create.out_path("image", "A red Fox, in the SNOW!! at night", "png", stamp="20261218-101500").endswith("-2.png")
    data = json.load(open(create.write_sidecar(p, {"prompt": "x", "seed": 5})))
    assert data["seed"] == 5 and data["file"] == os.path.basename(p)
    assert create.output_root().startswith(home)


def test_parse_args():
    text, o = create.parse_args("a cat --size 1024x576 --seed 7 --no-refine --drafts 2 --x", create.IMAGE_FLAGS)
    assert text == "a cat --x" and o == {"size": (1024, 576), "seed": 7, "refine": False, "drafts": 2}
    with pytest.raises(ValueError):
        create.parse_args("a --steps many", create.IMAGE_FLAGS)
    assert create.refine_steps(4, 0.2) == (5, 1)  # steps * strength must reach 1


# ------------------------------------------------------------------ draft-then-refine
class FakeEngine:
    def __init__(self, nsfw=()):
        self.calls, self.nsfw = [], set(nsfw)

    def t2i(self, key, prof, prompt, seeds, size, steps):
        from PIL import Image, ImageDraw
        self.calls.append(("t2i", key, tuple(seeds), size, steps))
        out = []
        for s in seeds:
            im = Image.new("RGB", size, (40, 40, 40))
            if s % 2 == 0:  # even seeds get detail, so they score higher
                d = ImageDraw.Draw(im)
                for x in range(0, size[0], 8):
                    d.line([(x, 0), (x, size[1])], fill=(230, 230, 230))
            out.append({"image": im, "latent": None, "nsfw": s in self.nsfw, "seed": s})
        return out

    def i2i(self, key, prof, prompt, image, seed, steps, strength):
        self.calls.append(("i2i", key, image.size, seed, steps, strength))
        return image, False

    def decode_full(self, key, prof, draft):
        self.calls.append(("decode", key))
        return draft["image"]


def run_gen(gen):
    pieces = list(gen)
    return [p for p in pieces if isinstance(p, str)], pieces[-1]


def test_draft_then_refine_mid_profile(home):
    prof = hwprofile.get_profile(FakeCfg(), RTX3080)
    eng = FakeEngine()
    _, res = run_gen(create.draft_then_refine("a lighthouse at dusk", prof, {"seed": 11}, eng))
    t2i = [c for c in eng.calls if c[0] == "t2i"]
    assert [c[2] for c in t2i] == [(11, 12), (13, 14)]  # 4 drafts in batches of 2, seed + i
    assert all(c[3] == (512, 512) and c[4] == 1 for c in t2i)
    i2i = [c for c in eng.calls if c[0] == "i2i"][0]
    assert i2i[2] == (1024, 1024) and i2i[3] in (12, 14) and i2i[5] == 0.4 and i2i[4] * i2i[5] >= 1
    assert res["ok"] and os.path.basename(res["path"]).startswith("image_")
    side = json.load(open(os.path.splitext(res["path"])[0] + ".json"))
    assert side["method"] == "draft-then-refine" and side["profile"] == "mid" and "--seed" in side["reproduce"]
    assert len(os.listdir(os.path.join(home, "creations", "drafts"))) == 4


def test_draft_then_refine_cpu_and_low(home):
    cpu = hwprofile.get_profile(FakeCfg(), hw(None))
    eng = FakeEngine()
    _, res = run_gen(create.draft_then_refine("a cat", cpu, {"seed": 1}, eng))
    assert res["ok"] and not any(c[0] == "i2i" for c in eng.calls)  # CPU: no refine pass
    assert [c[3] for c in eng.calls if c[0] == "t2i"] == [(384, 384)] * 2
    low = hwprofile.get_profile(FakeCfg(), hw("nvidia", "NVIDIA GeForce GTX 1660", 6))
    eng = FakeEngine()
    _, res = run_gen(create.draft_then_refine("a cat", low, {"seed": 1, "size": (768, 512)}, eng))
    assert [c[3] for c in eng.calls if c[0] == "t2i"][0] == (448, 320)  # aspect kept, long side = draft size
    assert [c for c in eng.calls if c[0] == "i2i"][0][2] == (768, 512)


def test_draft_then_refine_pause_and_safety(home, monkeypatch):
    prof = hwprofile.get_profile(FakeCfg(), RTX3080)
    calls = iter([None, "fl64.exe is open (protecting your audio)"])
    monkeypatch.setattr(create, "busy_reason", lambda: next(calls))
    text, res = run_gen(create.draft_then_refine("a cat", prof, {"seed": 2}, FakeEngine()))
    assert any("Paused before draft 3" in t for t in text) and res["ok"]  # finished with the 2 drafts it had
    monkeypatch.setattr(create, "busy_reason", lambda: None)
    eng = FakeEngine(nsfw={2, 3, 4, 5})
    _, res = run_gen(create.draft_then_refine("a cat", prof, {"seed": 2}, eng))
    assert res.get("blocked") and not any(c[0] == "i2i" for c in eng.calls)


def test_pick_draft_skips_flagged():
    from PIL import Image
    plain, busy = Image.new("RGB", (64, 64), (128, 128, 128)), Image.effect_noise((64, 64), 80).convert("RGB")
    best, _ = create.pick_draft([{"image": plain}, {"image": busy}, {"image": busy, "nsfw": True}], "x")
    assert best == 1


def test_prompt_gate():
    assert create.check_prompt("a cozy cabin in the snow") is None
    assert create.check_prompt("portrait of an astronaut in Van Gogh style") is None
    assert "minors" in create.check_prompt("sexy 15 year old girl")
    assert "real" in create.check_prompt("nude photo of Taylor Swift")
    assert "real" in create.check_prompt("famous actor arrested, mugshot")
    assert create.check_prompt("a fictional knight drunk at a tavern") is None


# ------------------------------------------------------------------ commands: missing deps, setup confirm
def test_missing_deps_message(monkeypatch):
    monkeypatch.setattr(create, "_have", lambda m: m == "PIL")
    monkeypatch.setattr(create, "current_profile", lambda: hwprofile.get_profile(FakeCfg(), RTX3080))
    r = create.run("image", "a cat")
    assert "isn't set up yet" in r["text"] and "torch" in r["text"] and "/create setup" in r["text"]
    assert "minors" in create.run("image", "naked child")["text"]


def test_setup_plan_per_vendor():
    def first_cmd(h):
        return " ".join(create.setup_plan(hwprofile.get_profile(FakeCfg(), h), h)["steps"][0]["cmd"])
    assert "whl/cu128" in first_cmd(RTX3080)
    assert "whl/xpu" in first_cmd(hw("intel", "Intel(R) Arc(TM) A770 Graphics", 16))
    assert "torch-directml" in first_cmd(hw("amd", "AMD Radeon RX 6600", 8))
    assert "repo.radeon.com" in first_cmd(hw("amd", "AMD Radeon RX 7800 XT", 16, py="3.12"))
    assert "whl/rocm" in first_cmd(hw("amd", "AMD Radeon RX 6700 XT", 12, os_="linux"))
    assert "whl/cpu" in first_cmd(hw(None))
    cpu = create.setup_plan(hwprofile.get_profile(FakeCfg(), hw(None)), hw(None))
    assert any(m["repo"] == "stabilityai/sd-turbo" for m in cpu["models"])


def test_setup_needs_yes(monkeypatch):
    ran = []
    monkeypatch.setattr(create, "_run_step", lambda cmd, timeout=3600: (ran.append(cmd), (0, "ok"))[1])
    monkeypatch.setattr(create, "current_profile", lambda: hwprofile.get_profile(FakeCfg(), RTX3080))
    monkeypatch.setattr(hwprofile, "detect", lambda refresh=False: RTX3080)
    monkeypatch.setattr(create, "_installed", lambda d: False)
    r = create.run("create", "setup")
    assert r["needs_confirm"] and r["confirm_cmd"] == "/create setup yes" and "GB" in r["text"] and not ran
    out = "".join(create.run("create", "setup yes"))
    assert ran and "Setup finished" in out
    from kaiyou import journal
    assert any("Installed" in e["desc"] for e in journal.listing())


def test_settings_and_hardware_commands(monkeypatch):
    monkeypatch.setattr(hwprofile, "detect", lambda refresh=False: RTX3080)
    monkeypatch.setattr(hwprofile, "encoder_hint", lambda hw=None: ["libx264"])
    assert "Set **drafts**" in create.run("create", "settings set drafts 6")["text"]
    assert "Can't set that" in create.run("create", "settings set offload maybe")["text"]
    create.run("create", "settings profile low")
    assert "profile **low** (pinned)" in create.run("create", "settings")["text"]
    create.run("create", "settings reset")
    assert hwprofile.settings().get("overrides") == {}
    assert "## Hardware" in create.run("hardware", "")["text"]


def test_no_emojis():
    for mod in (create, hwprofile):
        src = open(mod.__file__, encoding="utf-8").read()
        assert not re.search("[\U0001F300-\U0001FAFF\u2600-\u27BF]", src)


def test_perf_helpers_and_idle_timer_safe():
    import contextlib
    import threading
    from kaiyou import create
    assert isinstance(create._infer(), contextlib.AbstractContextManager)
    eng = create.Engine()
    eng.pipes["x"] = object()
    fired = []
    eng._timer = threading.Timer(60, lambda: fired.append(1))
    eng._timer.daemon = True
    eng._timer.start()
    assert eng.unload() == 1 and eng._timer is None and not fired
    assert create._bf16_ok({"backend": "cpu"}) is False and create._bf16_ok({"backend": "xpu"}) is True


def test_speedups_are_guarded_and_compile_is_opt_in():
    pytest.importorskip("torch")
    from kaiyou import create, hwprofile

    class Net:
        def to(self, **kw):
            raise RuntimeError("no channels_last here")

    class Pipe:
        unet = Net()

    pipe = Pipe()
    create.Engine()._speedups(pipe, {"torch_compile": False})  # never raises
    assert pipe.unet.__class__ is Net  # not compiled unless asked
    assert hwprofile.GENERAL_DEFAULTS["torch_compile"] is False
