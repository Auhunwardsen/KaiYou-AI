"""VRAM watchdog: reading free memory per vendor, the step-down ladder, out-of-memory retry, learning. No GPU here:
every reading and every engine is a stand-in."""
import json
import os
import sys
import tempfile
import types

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from kaiyou import genclient, hwprofile, learn, vramwatch  # noqa: E402


class Cfg:
    def __init__(self):
        self.data = {"create": {}}

    def get(self, k, d=None):
        return json.loads(json.dumps(self.data.get(k, d)))

    def update(self, p):
        self.data.update(json.loads(json.dumps(p)))


def hw(vendor, name, vram, os_="windows", ram=32):
    gpus = [hwprofile._gpu(name, vram * 1024 ** 3, vendor, "test")] if vendor else []
    h = {"os": os_, "gpus": gpus, "ram_gb": ram, "python": "3.12",
         "cpu": {"name": "Intel Core i7", "vendor": "intel", "threads": 16}}
    h["gpu"] = hwprofile.best_gpu(h)
    return h


def profile(vendor, name, vram, os_="windows"):
    return hwprofile.get_profile(Cfg(), hw(vendor, name, vram, os_))


@pytest.fixture(autouse=True)
def home(monkeypatch):
    d = tempfile.mkdtemp()
    monkeypatch.setenv("KAIYOU_HOME", d)
    yield d
    learn.close()


NVIDIA = lambda: profile("nvidia", "NVIDIA GeForce RTX 3080", 10)            # noqa: E731
AMD = lambda: profile("amd", "AMD Radeon RX 7800 XT", 16, "linux")           # noqa: E731
INTEL = lambda: profile("intel", "Intel(R) Arc(TM) B580 Graphics", 12)        # noqa: E731
APPLE = lambda: profile("apple", "Apple Silicon GPU", 16, "mac")             # noqa: E731
CPU = lambda: profile(None, "", 0)                                           # noqa: E731
SIZE = (1024, 1024)


# ---------------------------------------------------------------- reading free memory
def test_parsers():
    assert vramwatch.parse_nvidia_free("9216\n2048\n") == 9.0
    assert vramwatch.parse_nvidia_free("") is None
    smi = json.dumps({"card0": {"VRAM Total Memory (B)": str(16 * 1024 ** 3),
                                "VRAM Total Used Memory (B)": str(4 * 1024 ** 3)}})
    assert vramwatch.parse_rocm_free(smi) == 12.0
    assert vramwatch.parse_rocm_free("not json") is None


def fake_torch(kind, free_gb):
    mod = types.SimpleNamespace(is_available=lambda: True, mem_get_info=lambda: (int(free_gb * 1024 ** 3), 1))
    return types.SimpleNamespace(**{kind: mod})


def test_free_vram_per_vendor(monkeypatch):
    monkeypatch.setattr(vramwatch.shutil, "which", lambda n: None)
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    assert vramwatch.free_vram_gb(NVIDIA()) is None            # no torch, no nvidia-smi: unknown
    assert vramwatch.free_vram_gb(CPU()) is None
    assert vramwatch.free_vram_gb({"backend": "directml"}) is None
    monkeypatch.setitem(sys.modules, "torch", fake_torch("cuda", 7.5))
    assert vramwatch.free_vram_gb(NVIDIA()) == 7.5
    assert vramwatch.free_vram_gb(AMD()) == 7.5                # ROCm builds of torch answer through torch.cuda
    monkeypatch.setitem(sys.modules, "torch", fake_torch("xpu", 5.0))
    assert vramwatch.free_vram_gb(INTEL()) == 5.0              # Intel Arc through torch.xpu
    monkeypatch.delitem(sys.modules, "torch")
    monkeypatch.setattr(vramwatch, "free_ram_gb", lambda: 11.0)
    assert vramwatch.free_vram_gb(APPLE()) == 11.0             # Apple: unified memory is the free RAM
    assert vramwatch.free_vram_gb(INTEL()) is None             # Intel without torch loaded: unknown


def test_nvidia_smi_and_rocm_smi_paths(monkeypatch):
    monkeypatch.delitem(sys.modules, "torch", raising=False)
    monkeypatch.setattr(vramwatch.shutil, "which", lambda n: "/usr/bin/" + n)
    seen = []

    def run(cmd, timeout=6):
        seen.append(cmd[0])
        if cmd[0] == "nvidia-smi":
            return "6144\n"
        return json.dumps({"card0": {"VRAM Total Memory (B)": str(8 * 1024 ** 3), "VRAM Total Used Memory (B)": "0"}})
    monkeypatch.setattr(vramwatch, "_run", run)
    assert vramwatch.free_vram_gb(NVIDIA()) == 6.0
    assert vramwatch.free_vram_gb(AMD()) == 8.0 and seen == ["nvidia-smi", "rocm-smi"]


# ---------------------------------------------------------------- the ladder
def test_plenty_of_memory_changes_nothing():
    d = vramwatch.plan(NVIDIA(), "image", "sdxl-turbo", SIZE, 12.0)
    assert d.fits and d.steps == [] and d.size == SIZE and vramwatch.describe(d, SIZE) == ""


def test_unknown_memory_trusts_the_profile():
    for p in (NVIDIA(), AMD(), INTEL(), APPLE(), CPU()):
        d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, None)
        assert d.fits and d.steps == [] and d.prof == p


def test_nvidia_steps_down_in_order():
    p = dict(NVIDIA(), offload="none", vae_tiling=False, vae_slicing=False)
    d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 8.9)
    assert d.fits and d.steps == ["tiling"]                   # a little short: only VAE tiling
    d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 5.0)
    assert d.steps == ["tiling", "offload"] and d.prof["offload"] == "model" and d.size == SIZE
    d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 3.0)
    assert d.steps == ["tiling", "offload", "offload_seq"] and d.prof["offload"] == "sequential"
    assert "CPU offload" in vramwatch.describe(d, SIZE)
    d = vramwatch.plan(p, "image", "flux-schnell", SIZE, 3.0)    # a big model: the picture has to shrink as well
    assert d.steps[:3] == ["tiling", "offload", "offload_seq"] or not d.fits


def test_float32_goes_to_fp16_first():
    p = dict(NVIDIA(), dtype="float32", offload="none", vae_tiling=False, vae_slicing=False)
    d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 15.0)
    assert d.steps and d.steps[0] == "fp16" and d.prof["dtype"] == "float16"


def test_smaller_size_comes_last_and_nothing_fits_gives_a_message():
    p = dict(NVIDIA(), offload="none", vae_tiling=False, vae_slicing=False)
    d = vramwatch.plan(p, "video", "ltx-video", (768, 768), 2.0, frames=49)
    assert "size" in d.steps and d.steps.index("size") > d.steps.index("offload_seq")
    assert d.size[0] < 768 and d.size[0] >= vramwatch.MIN_SIDE
    d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 0.8)
    assert not d.fits and "Not enough free graphics memory" in d.message and "0.8 GB free" in d.message
    assert "profile cpu" in d.message


def test_amd_intel_apple_use_the_same_ladder_with_their_limits():
    for make, free in ((AMD, 4.0), (INTEL, 4.0), (APPLE, 4.0)):
        p = dict(make(), offload="none", vae_tiling=False, vae_slicing=False)
        d = vramwatch.plan(p, "image", "sdxl-turbo", SIZE, free)
        assert d.fits and d.prof["offload"] in ("model", "sequential"), make().get("backend")
    # AMD on Windows without ROCm runs DirectML: CPU offload hooks do not apply there, so size has to give
    dml = dict(profile("amd", "AMD Radeon RX 6600", 8), offload="none", vae_tiling=False, vae_slicing=False)
    assert dml["backend"] == "directml"
    d = vramwatch.plan(dml, "image", "sdxl-turbo", SIZE, 5.0)
    assert "offload" not in d.steps and d.prof["offload"] == "none"
    # an unreadable DirectML card is simply trusted
    assert vramwatch.free_vram_gb(dml) is None


def test_cpu_only_never_changes_anything():
    p = CPU()
    assert p["device"] == "cpu"
    d = vramwatch.plan(p, "image", "sd-turbo", (512, 512), 0.1)   # even a made-up tiny reading
    assert d.fits and d.steps == [] and d.size == (512, 512)
    assert vramwatch.apply_step(p, (512, 512), "fp16") is None
    assert vramwatch.apply_step(p, (512, 512), "offload") is None


def test_loaded_model_does_not_count_twice():
    p = dict(NVIDIA(), offload="none")
    assert vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 3.0, loaded=True).steps == []   # weights already on the card
    assert vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 3.0, loaded=False).steps


def test_watch_can_be_switched_off():
    p = dict(NVIDIA(), vram_watch=False, offload="none")
    assert vramwatch.plan(p, "image", "sdxl-turbo", SIZE, 1.0).steps == []


# ---------------------------------------------------------------- OOM detection and one_more
@pytest.mark.parametrize("text", ["CUDA out of memory. Tried to allocate", "HIP error: hipErrorOutOfMemory",
                                  "XPU out of memory", "MPS backend out of memory", "DefaultCPUAllocator: can't allocate memory"])
def test_oom_detection(text):
    assert vramwatch.is_oom(RuntimeError(text))


def test_not_oom():
    assert not vramwatch.is_oom(ValueError("bad prompt"))
    assert vramwatch.is_oom(genclient.WorkerOOM("x"))
    killed = genclient.WorkerCrashed("gone")
    killed.maybe_oom = True
    assert vramwatch.is_oom(killed)
    assert not vramwatch.is_oom(genclient.WorkerCrashed("driver crash"))


def test_one_more_walks_down_and_ends():
    p = dict(NVIDIA(), dtype="float32", offload="none", vae_tiling=False, vae_slicing=False)
    d = vramwatch.Decision(p, SIZE, [], 10.0, None, True)
    seen = []
    while True:
        d = vramwatch.one_more(d, "image", "sdxl-turbo")
        if d is None:
            break
        seen.append(d.steps[-1])
        assert len(seen) < 20
    assert seen[:4] == ["fp16", "tiling", "offload", "offload_seq"] and set(seen[4:]) == {"size"}


# ---------------------------------------------------------------- guarded engine: OOM retry and learning
class OomEngine:
    """Raises out of memory unless the profile is stepped down to `need_offload`."""

    def __init__(self, need_offload="model", always=False):
        self.calls, self.need, self.always = [], need_offload, always
        self.pipes, self.last_used = {}, 0.0

    def is_loaded(self, key, prof):
        return False

    def t2i(self, key, prof, prompt, seeds, size, steps):
        self.calls.append((dict(prof), tuple(size)))
        if self.always or prof.get("offload") != self.need:
            raise RuntimeError("CUDA out of memory. Tried to allocate 1.50 GiB")
        return [{"image": "i", "latent": None, "nsfw": False, "seed": s} for s in seeds]

    def i2i(self, key, prof, prompt, image, seed, steps, strength):
        self.calls.append((dict(prof), tuple(image.size)))
        return image, False

    def decode_full(self, *a):
        return "x"

    def unload(self):
        return 0


def guarded(inner, free):
    return genclient.GuardedEngine(inner, free_fn=lambda prof: free)


def test_oom_retries_once_one_step_down_and_learns_it():
    p = dict(NVIDIA(), offload="none", vae_tiling=True, vae_slicing=True)
    inner = OomEngine("model")
    g = guarded(inner, 9.5)            # the reading said it fits, but it did not
    out = g.t2i("sdxl-turbo", p, "a cat", [1, 2], (512, 512), 1)
    assert len(out) == 2 and [c[0]["offload"] for c in inner.calls] == ["none", "model"]
    notes = " ".join(g.take_notes())
    assert "Ran out of graphics memory" in notes and "CPU offload" in notes and g.take_notes() == []
    rows = learn.events("vram", "stepdown")
    assert rows[-1]["ok"] and rows[-1]["steps"] == "offload" and rows[-1]["mode"] == "oom" and \
        rows[-1]["model"] == "sdxl-turbo" and rows[-1]["profile"] == p["name"]
    # next run starts at the step that worked, even though the reading still says it fits
    inner2 = OomEngine("model")
    guarded(inner2, 9.5).t2i("sdxl-turbo", p, "a cat", [1], (512, 512), 1)
    assert [c[0]["offload"] for c in inner2.calls] == ["model"]


def test_second_oom_gives_a_clear_message_and_stops():
    p = dict(NVIDIA(), offload="none")
    inner = OomEngine(always=True)
    with pytest.raises(vramwatch.VramError) as e:
        guarded(inner, 9.5).t2i("sdxl-turbo", p, "a cat", [1], (512, 512), 1)
    assert len(inner.calls) == 2 and "Still out of graphics memory" in str(e.value)
    assert learn.events("vram", "stepdown")[-1]["ok"] is False


def test_other_errors_are_not_retried():
    class Bad(OomEngine):
        def t2i(self, *a):
            self.calls.append(1)
            raise ValueError("bad")
    inner = Bad()
    with pytest.raises(ValueError):
        guarded(inner, 9.5).t2i("sdxl-turbo", NVIDIA(), "p", [1], (512, 512), 1)
    assert len(inner.calls) == 1


def test_check_before_the_run_steps_down_without_failing_first():
    p = dict(NVIDIA(), offload="none", vae_tiling=False, vae_slicing=False)
    inner = OomEngine("model")
    g = guarded(inner, 5.0)
    g.t2i("sdxl-turbo", p, "p", [1], (1024, 1024), 1)
    assert len(inner.calls) == 1 and inner.calls[0][0]["offload"] == "model"
    assert "Low on graphics memory (5.0 GB free)" in g.take_notes()[0]
    assert learn.events("vram", "stepdown")[-1]["mode"] == "plan"


def test_nothing_fits_raises_before_running():
    inner = OomEngine("model")
    with pytest.raises(vramwatch.VramError) as e:
        guarded(inner, 0.5).t2i("sdxl-turbo", dict(NVIDIA(), offload="none"), "p", [1], (1024, 1024), 1)
    assert not inner.calls and "Not enough free graphics memory" in str(e.value)


def test_unknown_reading_still_retries_on_a_real_oom():
    inner = OomEngine("model")
    guarded(inner, None).t2i("sdxl-turbo", dict(NVIDIA(), offload="none"), "p", [1], (512, 512), 1)
    assert [c[0]["offload"] for c in inner.calls] == ["none", "model"]


def test_i2i_smaller_size_resizes_in_and_out():
    from PIL import Image
    inner = OomEngine()
    p = dict(NVIDIA(), offload="sequential", vae_tiling=True, vae_slicing=True)
    img = Image.new("RGB", (1024, 1024))
    out, _ = guarded(inner, 2.2).i2i("sdxl-turbo", p, "p", img, 1, 4, 0.4)
    assert inner.calls[0][1][0] < 1024 and out.size == (1024, 1024)   # worked small, handed back at the planned size


def test_create_shows_the_notes_and_records_them_in_the_sidecar(monkeypatch):
    from kaiyou import create

    class E(OomEngine):
        def t2i(self, key, prof, prompt, seeds, size, steps):
            from PIL import Image
            return [{"image": Image.new("RGB", size, (9, 9, 9)), "latent": None, "nsfw": False, "seed": s}
                    for s in seeds]
    monkeypatch.setattr(create, "busy_reason", lambda: None)
    monkeypatch.setattr(create, "_free_llm", lambda prof: None)
    g = guarded(E(), 5.0)
    prof = dict(NVIDIA(), offload="none", vae_tiling=False, vae_slicing=False)
    pieces = list(create.draft_then_refine("a lighthouse", prof, {"seed": 4}, g))
    text = "".join(p for p in pieces if isinstance(p, str))
    assert "Low on graphics memory" in text
    side = json.load(open(os.path.splitext(pieces[-1]["path"])[0] + ".json"))
    assert side["vram_steps"] and "CPU offload" in side["vram_steps"][0]
