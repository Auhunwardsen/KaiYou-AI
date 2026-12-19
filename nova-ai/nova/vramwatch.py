"""VRAM watchdog: look at free graphics memory before a generation and step down instead of failing.

Order of the step-down ladder (cheapest quality loss first):
  1. fp16        half precision instead of float32 (GPU backends only)
  2. tiling      VAE tiling and slicing (decode in pieces)
  3. offload     model CPU offload (only the running part sits on the GPU)
  4. offload_seq sequential CPU offload (slowest, smallest footprint)
  5. size        smaller pictures / frames, 25 % per step, never below 256 px
If it still does not fit, a clear message is shown instead of a crash. On a real out-of-memory error the run is
retried once, one step further down. What worked is recorded with nova/learn.py (area "vram") so the next run starts
there.

Free memory comes from (first that answers): an already-imported torch (CUDA, ROCm, XPU), nvidia-smi, rocm-smi or
amdgpu sysfs, and for Apple the free system RAM (unified memory). Intel without torch, DirectML and CPU-only runs
report unknown, and unknown means "trust the profile": nothing is changed.

The memory numbers here are estimates from the model's file size, not measurements; they only decide when to step
down early. The real out-of-memory retry is the safety net.
"""
import json
import os
import re
import shutil
import subprocess
import sys

GB = 1024 ** 3
LADDER = ("fp16", "tiling", "offload", "offload_seq", "size")
MIN_SIDE = 256
HEADROOM = 0.92          # use at most this share of the free memory
SAFETY_GB = 0.5          # CUDA context, fragmentation
IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0


class VramError(RuntimeError):
    """Not enough graphics memory even after every step; the message is meant for the user."""


# ------------------------------------------------------------------ reading free memory
def _run(cmd, timeout=6):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
        return p.stdout if p.returncode == 0 else ""
    except Exception:
        return ""


def _torch_free(backend):
    """Free GB from torch, only when it is already imported (never imports it: that is slow and may crash)."""
    torch = sys.modules.get("torch")
    if torch is None:
        return None
    mod = {"cuda": "cuda", "rocm": "cuda", "xpu": "xpu"}.get(backend)
    m = getattr(torch, mod, None) if mod else None
    try:
        if m is not None and m.is_available() and hasattr(m, "mem_get_info"):
            return round(m.mem_get_info()[0] / GB, 2)
    except Exception:
        pass
    return None


def parse_nvidia_free(text):
    """`nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits` (MiB per GPU) -> GB of GPU 0."""
    for line in (text or "").splitlines():
        m = re.match(r"\s*(\d+(?:\.\d+)?)", line)
        if m:
            return round(float(m.group(1)) / 1024, 2)
    return None


def parse_rocm_free(text):
    """`rocm-smi --showmeminfo vram --json` -> free GB (total minus used) of the first card."""
    try:
        data = json.loads(text)
    except (TypeError, ValueError):
        return None
    for card in data.values() if isinstance(data, dict) else ():
        if not isinstance(card, dict):
            continue
        total = next((v for k, v in card.items() if "total memory" in k.lower()), None)
        used = next((v for k, v in card.items() if "total used memory" in k.lower()), None)
        try:
            return round((int(total) - int(used)) / GB, 2)
        except (TypeError, ValueError):
            continue
    return None


def _sysfs_amd_free():
    import glob
    for dev in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
        try:
            with open(os.path.join(dev, "mem_info_vram_total")) as f:
                total = int(f.read().strip())
            with open(os.path.join(dev, "mem_info_vram_used")) as f:
                used = int(f.read().strip())
            return round((total - used) / GB, 2)
        except (OSError, ValueError):
            continue
    return None


def free_ram_gb():
    """Available system RAM in GB (Apple unified memory), or None."""
    try:
        import psutil
        return round(psutil.virtual_memory().available / GB, 2)
    except Exception:
        pass
    if sys.platform == "darwin":
        out = _run(["vm_stat"])
        m = re.search(r"page size of (\d+) bytes", out)
        size = int(m.group(1)) if m else 16384
        pages = 0
        for label in ("Pages free", "Pages inactive", "Pages speculative"):
            mm = re.search(label + r":\s+(\d+)", out)
            pages += int(mm.group(1)) if mm else 0
        return round(pages * size / GB, 2) if pages else None
    try:
        with open("/proc/meminfo") as f:
            m = re.search(r"MemAvailable:\s+(\d+) kB", f.read())
        return round(int(m.group(1)) * 1024 / GB, 2) if m else None
    except OSError:
        return None


def free_vram_gb(prof=None):
    """Free graphics memory in GB for the backend in `prof`, or None when it cannot be read (then trust the profile)."""
    backend = (prof or {}).get("backend") or "cuda"
    if backend in ("cpu", "directml"):
        return None
    got = _torch_free(backend)
    if got is not None:
        return got
    if backend == "cuda" and shutil.which("nvidia-smi"):
        got = parse_nvidia_free(_run(["nvidia-smi", "--query-gpu=memory.free", "--format=csv,noheader,nounits"]))
        if got is not None:
            return got
    if backend == "rocm":
        if shutil.which("rocm-smi"):
            got = parse_rocm_free(_run(["rocm-smi", "--showmeminfo", "vram", "--json"]))
            if got is not None:
                return got
        if sys.platform.startswith("linux"):
            return _sysfs_amd_free()
    if backend == "mps":
        return free_ram_gb()
    return None  # Intel Arc without torch loaded, anything else: unknown


# ------------------------------------------------------------------ how much a run needs (estimates)
def weights_gb(kind, model):
    """Approximate fp16 weight size in GB for a model key (from the registries; unknown models count as 6 GB)."""
    try:
        if kind == "video":
            from nova import videogen
            return float(videogen.MODEL_GB.get(model) or 3.0)
        from nova import create
        spec = create.MODELS.get(model) or {}
        gb = float(spec.get("size_gb") or 6.0)
        if spec.get("quant") == "nf4":
            gb *= 0.3  # 4-bit transformer and text encoder
        return gb
    except Exception:
        return 6.0


def need_gb(prof, kind, model, size, frames=None, loaded=False):
    """Rough peak memory in GB for one call at `size` = (w, h). `loaded`: the weights are already on the device."""
    wt = weights_gb(kind, model)
    if prof.get("dtype") == "float32":
        wt *= 2
    off = prof.get("offload", "none")
    if off == "model":
        resident = wt * 0.45
    elif off == "sequential":
        resident = wt * 0.12 + 0.4
    else:
        resident = wt
    if loaded and off == "none":
        resident = 0.0  # already counted in what is used now
    px = (size[0] * size[1]) / float(1024 * 1024)
    act = 1.2 * px if kind == "image" else 0.9 * px * max(1, (frames or 9)) / 9.0
    if prof.get("dtype") == "float32":
        act *= 2
    if prof.get("vae_tiling") or prof.get("vae_slicing"):
        act *= 0.6
    return round(resident + act + SAFETY_GB, 2)


# ------------------------------------------------------------------ the ladder
def _shrink(size):
    w, h = size
    k = 0.75
    nw, nh = max(MIN_SIDE, int(round(w * k / 64)) * 64), max(MIN_SIDE, int(round(h * k / 64)) * 64)
    if (nw, nh) == (w, h):
        return None
    return nw, nh


def apply_step(prof, size, step):
    """Apply one ladder step. Returns (new_prof, new_size) or None when the step does nothing here."""
    p = dict(prof)
    backend = p.get("backend", "cpu")
    gpu = p.get("device", "cpu") != "cpu" and backend != "cpu"
    if step == "fp16":
        if not gpu or p.get("dtype") != "float32":
            return None
        p["dtype"] = "float16"
    elif step == "tiling":
        if not gpu or (p.get("vae_tiling") and p.get("vae_slicing", True)):
            return None
        p["vae_tiling"] = True
        p["vae_slicing"] = True
    elif step == "offload":
        if not gpu or backend == "directml" or p.get("offload", "none") != "none":
            return None
        p["offload"] = "model"
    elif step == "offload_seq":
        if not gpu or backend == "directml" or p.get("offload") != "model":
            return None
        p["offload"] = "sequential"
    elif step == "size":
        new = _shrink(tuple(size))
        if new is None:
            return None
        return p, new
    else:
        return None
    return p, tuple(size)


class Decision:
    """What plan() decided: the settings to use, the size, which steps were taken, and whether it fits."""

    def __init__(self, prof, size, steps, free, need, fits, message=""):
        self.prof, self.size, self.steps = prof, tuple(size), list(steps)
        self.free, self.need, self.fits, self.message = free, need, fits, message

    @property
    def label(self):
        return "+".join(dict.fromkeys(self.steps)) or "none"


def plan(prof, kind, model, size, free, frames=None, loaded=False, start=(), floor_size=None):
    """Choose settings so the run fits `free` GB. free=None (unknown) changes nothing except the `start` steps that
    worked last time. Pure function: unit-tested for every GPU vendor."""
    cur, sz, taken = dict(prof), tuple(size), []
    for step in start:  # steps that worked (or were needed after an out-of-memory) on an earlier run
        got = apply_step(cur, sz, step)
        if got:
            cur, sz = got
            taken.append(step)
    if free is None or not prof.get("vram_watch", True) or prof.get("device", "cpu") == "cpu":
        return Decision(cur, sz, taken, free, None, True)   # unknown, switched off, or CPU-only: trust the profile
    budget = free * HEADROOM
    need = need_gb(cur, kind, model, sz, frames, loaded)
    for step in LADDER:
        if need <= budget:
            break
        while need > budget:
            got = apply_step(cur, sz, step)
            if not got:
                break
            cur, sz = got
            taken.append(step)
            need = need_gb(cur, kind, model, sz, frames, loaded)
            if step != "size":
                break
    if need > budget:
        msg = (f"Not enough free graphics memory: {free:.1f} GB free, about {need:.1f} GB needed even after "
               f"{', '.join(dict.fromkeys(taken)) or 'no step'} at {sz[0]}x{sz[1]}. Close other programs that use the "
               "GPU (games, browsers, video editors), or run `/create settings profile cpu`.")
        return Decision(cur, sz, taken, free, need, False, msg)
    return Decision(cur, sz, taken, free, need, True)


def one_more(decision, kind, model, frames=None):
    """After a real out-of-memory error: the next step down from `decision`, or None when nothing is left."""
    cur, sz, taken = dict(decision.prof), decision.size, list(decision.steps)
    for step in LADDER:
        got = apply_step(cur, sz, step)
        if got:
            cur, sz = got
            taken.append(step)
            return Decision(cur, sz, taken, decision.free, None, True)
    return None


def describe(decision, original_size):
    """Plain sentence about what was changed, or ''."""
    if not decision.steps:
        return ""
    names = {"fp16": "half precision", "tiling": "VAE tiling", "offload": "CPU offload",
             "offload_seq": "sequential CPU offload", "size": f"smaller size {decision.size[0]}x{decision.size[1]}"}
    parts = [names[s] for s in dict.fromkeys(decision.steps)]
    free = f" ({decision.free:.1f} GB free)" if decision.free is not None else ""
    return "Low on graphics memory" + free + ": using " + ", ".join(parts) + ".\n"


# ------------------------------------------------------------------ out-of-memory detection
_OOM = re.compile(r"out of memory|outofmemory|cuda error: .*memory|hiperroroutofmemory|can't allocate memory|"
                  r"not enough memory|insufficient memory|alloc.*failed|DefaultCPUAllocator|"
                  r"mps backend out of memory|ran out of memory", re.I)


def is_oom(exc):
    if getattr(exc, "maybe_oom", False) or getattr(exc, "oom", False):
        return True
    return bool(_OOM.search(f"{type(exc).__name__} {exc}"))


# ------------------------------------------------------------------ learning
AREA, EVENT = "vram", "stepdown"


def learned_start(prof, model, free_known):
    """Steps that worked last time for this model and backend. After an out-of-memory error they always apply;
    steps chosen only from a reading apply when free memory is unknown (a fresh reading is better than history)."""
    try:
        from nova import learn
        rows = [r for r in learn.events(AREA, EVENT) if r.get("model") == model and r.get("backend") == prof.get("backend")
                and r.get("profile") == prof.get("name") and r.get("ok")]
    except Exception:
        return ()
    for r in reversed(rows):
        if r.get("mode") == "oom" or not free_known:
            return tuple(s for s in str(r.get("steps", "")).split("+") if s in LADDER)
    return ()


def record(prof, model, decision, mode, ok=True):
    """Remember what worked (mode 'plan' = chosen from a reading, 'oom' = needed after an out-of-memory error)."""
    if not decision.steps:
        return
    try:
        from nova import learn
        learn.note(AREA, EVENT, ok=ok, profile=prof.get("name"), steps=decision.label, model=model,
                   backend=prof.get("backend"), size=max(decision.size), mode=mode)
    except Exception:
        pass
