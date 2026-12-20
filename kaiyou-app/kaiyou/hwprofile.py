"""
Hardware profile - what this PC can run, for picture / video / 3D generation (and anything else that wants to know).

Works on any vendor and never requires torch or a vendor tool:
  * Windows: the display-adapter registry keys (HardwareInformation.qwMemorySize is the real VRAM; WMI's
    Win32_VideoController.AdapterRAM is a 32-bit value capped at 4 GB), then PowerShell CIM / wmic as fallbacks.
  * Linux: /sys/class/drm (PCI vendor id, amdgpu VRAM), lspci for names.
  * macOS: Apple Silicon unified memory (sysctl).
  * Extras when present: nvidia-smi, rocm-smi, and an already-imported torch.

From that it picks:
  * a backend: cuda (NVIDIA), rocm (AMD on Linux, and AMD's ROCm wheels on Windows for supported Radeons),
    directml (other AMD / Intel GPUs on Windows), xpu (Intel Arc), mps (Apple), or cpu;
  * a profile: cpu, low (up to 6 GB), mid (8-12 GB), high (16 GB+), each with model, resolution, steps, dtype,
    offload and tiling choices.

The user can pin a profile or override single settings in config.json -> "create": {"profile": ..., "overrides": {...}}.
A hardware fingerprint (GPU + VRAM + RAM + CPU) is stored there too; when it changes (new GPU, more RAM), the
profile is re-picked once and the user is told, keeping manual overrides that still fit.

Public API (also used by other modules, e.g. video export encoders):
  detect(refresh=False) -> hw dict        fingerprint(hw=None) -> str
  pick_backend(hw) -> dict                pick_profile(hw) -> "cpu"|"low"|"mid"|"high"
  get_profile(cfg=None, hw=None) -> dict  check_hardware_change(cfg=None, hw=None) -> message or None
  encoder_hint(hw=None) -> [ffmpeg encoders, best first] (via kaiyou/hwenc.py)   report() -> /hardware text
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
NO_WINDOW = 0x08000000 if IS_WIN else 0
GPU_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
PCI_VENDORS = {"10de": "nvidia", "1002": "amd", "1022": "amd", "8086": "intel", "106b": "apple"}
IGNORE_ADAPTERS = ("microsoft basic", "remote display", "virtual", "vmware", "virtualbox", "parsec", "citrix",
                   "hyper-v", "spacedesk", "displaylink", "idd ", "indirect display", "meta virtual")
WMI_CAP = 4 * 1024 ** 3 - 1024 ** 2  # AdapterRAM values at or above this are the 32-bit cap, not the real size
GB = 1024 ** 3

# ------------------------------------------------------------------ profiles
# Sizes are pixels (square unless the command asks otherwise). "drafts" are generated small and fast, the best one is
# refined (see kaiyou/create.py, Draft-then-Refine). Steps and strengths follow the model cards: SD/SDXL-Turbo work in
# 1-4 steps with guidance 0; img2img needs steps * strength >= 1.
PROFILES = {
    "cpu": {
        "label": "CPU (no usable GPU)", "rank": 0, "min_vram_gb": 0,
        "image_model": "sd-turbo", "draft_size": 384, "draft_steps": 1, "drafts": 2, "draft_batch": 1,
        "refine": False, "refine_size": 512, "refine_steps": 2, "refine_strength": 0.5,
        "dtype": "float32", "offload": "none", "vae_tiling": False, "attention_slicing": True, "tiny_vae": True,
        "max_size": 768,
        "video_model": "motion-still", "video_size": 512, "video_seconds": 3, "video_fps": 12, "video_steps": 0,
        "i2v_model": "motion-still",
    },
    "low": {
        "label": "Low VRAM (4-6 GB)", "rank": 1, "min_vram_gb": 3.5,
        "image_model": "sd-turbo", "draft_size": 448, "draft_steps": 1, "drafts": 4, "draft_batch": 2,
        "refine": True, "refine_size": 768, "refine_steps": 4, "refine_strength": 0.4,
        "dtype": "float16", "offload": "model", "vae_tiling": True, "attention_slicing": True, "tiny_vae": True,
        "max_size": 1024,
        "video_model": "animatediff-lightning", "video_size": 384, "video_seconds": 2, "video_fps": 8,
        "video_steps": 4, "i2v_model": "motion-still",
    },
    "mid": {
        "label": "Mid VRAM (8-12 GB)", "rank": 2, "min_vram_gb": 7.0,
        "image_model": "sdxl-turbo", "draft_size": 512, "draft_steps": 1, "drafts": 4, "draft_batch": 2,
        "refine": True, "refine_size": 1024, "refine_steps": 5, "refine_strength": 0.4,
        "dtype": "float16", "offload": "none", "vae_tiling": True, "attention_slicing": False, "tiny_vae": True,
        "max_size": 1536,
        "video_model": "animatediff-lightning", "video_size": 512, "video_seconds": 2, "video_fps": 8,
        "video_steps": 4, "i2v_model": "ltx-video",
    },
    "high": {
        "label": "High VRAM (16 GB+)", "rank": 3, "min_vram_gb": 15.0,
        "image_model": "sdxl-turbo", "draft_size": 512, "draft_steps": 2, "drafts": 6, "draft_batch": 6,
        "refine": True, "refine_size": 1024, "refine_steps": 4, "refine_strength": 0.5,
        "dtype": "float16", "offload": "none", "vae_tiling": False, "attention_slicing": False, "tiny_vae": True,
        "max_size": 2048,
        "video_model": "animatediff-lightning", "video_size": 512, "video_seconds": 3, "video_fps": 8,
        "video_steps": 4, "i2v_model": "ltx-video",
    },
}
PROFILE_ORDER = ["cpu", "low", "mid", "high"]

# Settings a user may override (config "create.overrides" or /create settings set <key> <value>).
OVERRIDABLE = {
    "image_model": str, "draft_size": int, "draft_steps": int, "drafts": int, "draft_batch": int, "refine": bool,
    "refine_size": int, "refine_steps": int, "refine_strength": float, "dtype": str, "offload": str,
    "vae_tiling": bool, "attention_slicing": bool, "tiny_vae": bool, "video_model": str, "video_size": int,
    "video_seconds": float, "video_fps": int, "video_steps": int, "i2v_model": str, "backend": str,
    "output_dir": str, "idle_unload_minutes": int, "free_llm_vram": bool, "polite": bool, "blender_timeout": int,
    "triposr_dir": str, "scorer": str, "ltx_steps": int, "torch_compile": bool, "vae_slicing": bool,
    "worker": str, "worker_hang_seconds": int, "vram_watch": bool,
}
CHOICES = {"dtype": ("float32", "float16", "bfloat16"), "offload": ("none", "model", "sequential"),
           "backend": ("auto", "cuda", "rocm", "directml", "xpu", "mps", "cpu"), "scorer": ("heuristic", "clip", "first"),
           "worker": ("process", "inprocess")}
GENERAL_DEFAULTS = {"backend": "auto", "output_dir": "", "idle_unload_minutes": 10, "free_llm_vram": True,
                    "polite": True, "blender_timeout": 180, "triposr_dir": "", "scorer": "heuristic", "ltx_steps": 30,
                    "torch_compile": False, "worker": "process", "worker_hang_seconds": 900, "vram_watch": True}

_cache = {}


# ------------------------------------------------------------------ small helpers
def _run(cmd, timeout=8):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, creationflags=NO_WINDOW)
        return p.stdout if p.returncode == 0 else ""
    except Exception:
        return ""


def vendor_from(text):
    """'nvidia' | 'amd' | 'intel' | 'apple' | None from an adapter name, PCI id (PCI\\VEN_10DE...) or vendor string."""
    t = (text or "").lower()
    m = re.search(r"ven_([0-9a-f]{4})", t) or re.fullmatch(r"(?:0x)?([0-9a-f]{4})", t.strip())
    if m and m.group(1) in PCI_VENDORS:
        return PCI_VENDORS[m.group(1)]
    if any(w in t for w in ("nvidia", "geforce", "quadro", "tesla", "rtx ")):
        return "nvidia"
    if any(w in t for w in ("amd", "radeon", "advanced micro devices", "ati technologies")):
        return "amd"
    if "intel" in t or re.search(r"\b(arc|iris|uhd graphics|hd graphics)\b", t):
        return "intel"
    if "apple" in t:
        return "apple"
    return None


def is_integrated(name, vendor):
    n = (name or "").lower()
    if vendor == "intel":
        return not re.search(r"arc(\(tm\))?\s*(pro\s*)?[ab]\d{3}", n)  # Arc A770 / B580 / Pro A60 are discrete
    if vendor == "amd":
        return not re.search(r"\brx\s?\d|radeon pro|radeon vii|\bw\d{4}|instinct|\bai pro|\br9\b|\br7\b|fury", n)
    if vendor == "nvidia":
        return "tegra" in n
    return vendor == "apple"


def _gpu(name, vram_bytes=None, vendor=None, source="", capped=False):
    vendor = vendor or vendor_from(name)
    vram = round(vram_bytes / GB, 1) if vram_bytes else None
    return {"name": (name or "Unknown GPU").strip(), "vendor": vendor, "vram_gb": vram, "capped": bool(capped),
            "integrated": is_integrated(name, vendor), "source": source}


def _ignored(name):
    n = (name or "").lower()
    return any(w in n for w in IGNORE_ADAPTERS)


# ------------------------------------------------------------------ parsers (pure, unit-tested)
def parse_nvidia_smi(text):
    """`nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader,nounits` -> gpus (MiB values)."""
    out = []
    for line in (text or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) >= 2 and parts[1].replace(".", "", 1).isdigit():
            g = _gpu(parts[0], float(parts[1]) * 1024 ** 2, "nvidia", "nvidia-smi")
            if len(parts) >= 3 and parts[2].replace(".", "", 1).isdigit():
                g["free_gb"] = round(float(parts[2]) / 1024, 1)
            out.append(g)
    return out


def parse_wmi_json(text):
    """PowerShell `Get-CimInstance Win32_VideoController | Select Name,AdapterRAM,PNPDeviceID,AdapterCompatibility |
    ConvertTo-Json` -> gpus. AdapterRAM is capped at 4 GB, so values at the cap are marked capped (a lower bound)."""
    try:
        data = json.loads(text or "null")
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    out = []
    for d in data or []:
        if not isinstance(d, dict) or _ignored(d.get("Name")):
            continue
        ram = d.get("AdapterRAM")
        try:
            ram = int(ram) if ram is not None else None
        except (TypeError, ValueError):
            ram = None
        if ram is not None and ram < 0:  # some drivers report the signed 32-bit value
            ram += 2 ** 32
        vendor = vendor_from(d.get("PNPDeviceID") or "") or vendor_from(d.get("AdapterCompatibility") or "") \
            or vendor_from(d.get("Name") or "")
        out.append(_gpu(d.get("Name"), ram, vendor, "wmi", capped=bool(ram and ram >= WMI_CAP)))
    return out


def parse_wmic_csv(text):
    """`wmic path win32_VideoController get AdapterRAM,Name,PNPDeviceID /format:csv` -> gpus."""
    lines = [l.strip() for l in (text or "").splitlines() if l.strip()]
    if not lines:
        return []
    head = [h.strip().lower() for h in lines[0].split(",")]
    out = []
    for line in lines[1:]:
        row = dict(zip(head, [c.strip() for c in line.split(",")]))
        name = row.get("name")
        if not name or _ignored(name):
            continue
        ram = int(row["adapterram"]) if (row.get("adapterram") or "").isdigit() else None
        vendor = vendor_from(row.get("pnpdeviceid") or "") or vendor_from(name)
        out.append(_gpu(name, ram, vendor, "wmic", capped=bool(ram and ram >= WMI_CAP)))
    return out


def parse_rocm_smi(text):
    """`rocm-smi --showproductname --showmeminfo vram --json` -> gpus."""
    try:
        data = json.loads(text or "null")
    except ValueError:
        return []
    out = []
    for card, d in (data or {}).items():
        if not isinstance(d, dict) or not str(card).lower().startswith("card"):
            continue
        name = d.get("Card Series") or d.get("Card series") or d.get("Card SKU") or d.get("Device Name") or "AMD GPU"
        total = next((v for k, v in d.items() if "vram total memory" in k.lower()), None)
        try:
            total = int(total)
        except (TypeError, ValueError):
            total = None
        out.append(_gpu(name, total, "amd", "rocm-smi"))
    return out


# ------------------------------------------------------------------ probes (each one optional)
def _win_registry_gpus():
    try:
        import winreg
    except ImportError:
        return []
    out = []
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, GPU_CLASS_KEY)
    except OSError:
        return []
    with root:
        i = 0
        while True:
            try:
                sub = winreg.EnumKey(root, i)
            except OSError:
                break
            i += 1
            if not sub.isdigit():
                continue
            try:
                with winreg.OpenKey(root, sub) as k:
                    def val(n):
                        try:
                            return winreg.QueryValueEx(k, n)[0]
                        except OSError:
                            return None
                    name = val("DriverDesc") or val("HardwareInformation.AdapterString")
                    if isinstance(name, bytes):
                        name = name.decode("utf-16-le", "ignore").rstrip("\x00")
                    if not name or _ignored(name):
                        continue
                    mem = val("HardwareInformation.qwMemorySize")
                    if mem is None:
                        raw = val("HardwareInformation.MemorySize")
                        mem = int.from_bytes(raw[:8], "little") if isinstance(raw, bytes) else raw
                    vendor = vendor_from(val("MatchingDeviceId") or "") or vendor_from(val("ProviderName") or "") \
                        or vendor_from(name)
                    out.append(_gpu(name, int(mem) if mem else None, vendor, "registry"))
            except OSError:
                continue
    return out


def _win_wmi_gpus():
    ps = ("Get-CimInstance Win32_VideoController | Select-Object Name,AdapterRAM,PNPDeviceID,AdapterCompatibility "
          "| ConvertTo-Json -Compress")
    out = _run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], timeout=15)
    gpus = parse_wmi_json(out) if out.strip() else []
    if not gpus:
        gpus = parse_wmic_csv(_run(["wmic", "path", "win32_VideoController", "get",
                                    "AdapterRAM,Name,PNPDeviceID", "/format:csv"], timeout=15))
    return gpus


def _linux_gpus():
    out = []
    names = {}
    lspci = _run(["lspci", "-mm"]) if shutil.which("lspci") else ""
    for line in lspci.splitlines():
        if re.search(r'"(VGA compatible controller|3D controller|Display controller)"', line):
            parts = re.findall(r'"([^"]*)"', line)
            slot = line.split()[0]
            if len(parts) >= 3:
                names[slot] = f"{parts[1]} {parts[2]}"
    for card in sorted(os.listdir("/sys/class/drm")) if os.path.isdir("/sys/class/drm") else []:
        if not re.fullmatch(r"card\d+", card):
            continue
        dev = os.path.join("/sys/class/drm", card, "device")
        try:
            with open(os.path.join(dev, "vendor")) as f:
                vid = f.read().strip().lower().replace("0x", "")
        except OSError:
            continue
        vendor = PCI_VENDORS.get(vid)
        if not vendor:
            continue
        vram = None
        try:
            with open(os.path.join(dev, "mem_info_vram_total")) as f:
                vram = int(f.read().strip())
        except (OSError, ValueError):
            pass
        slot = os.path.basename(os.path.realpath(dev))
        name = next((n for s, n in names.items() if slot.endswith(s)), f"{vendor.upper()} GPU")
        out.append(_gpu(name, vram, vendor, "sysfs"))
    return out


def _mac_gpus(ram_bytes):
    if platform.machine().lower() in ("arm64", "aarch64"):
        g = _gpu("Apple Silicon GPU", ram_bytes, "apple", "sysctl")
        g["unified"] = True
        return [g]
    return []


def _torch_gpus():
    """Only if torch is already imported (importing it just to look would cost seconds and hundreds of MB)."""
    torch = sys.modules.get("torch")
    out = []
    try:
        if torch is not None and torch.cuda.is_available():
            for i in range(torch.cuda.device_count()):
                p = torch.cuda.get_device_properties(i)
                out.append(_gpu(p.name, p.total_memory, None, "torch"))
    except Exception:
        pass
    return out


def _ram_bytes():
    try:
        import psutil
        return int(psutil.virtual_memory().total)
    except Exception:
        pass
    if IS_WIN:
        try:
            import ctypes

            class MS(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("avail", ctypes.c_ulonglong), ("tp", ctypes.c_ulonglong), ("ap", ctypes.c_ulonglong),
                            ("tv", ctypes.c_ulonglong), ("av", ctypes.c_ulonglong), ("ae", ctypes.c_ulonglong)]
            m = MS()
            m.len = ctypes.sizeof(MS)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
                return int(m.total)
        except Exception:
            pass
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except Exception:
        return 0


def _cpu():
    name = ""
    if IS_WIN:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                name = winreg.QueryValueEx(k, "ProcessorNameString")[0]
        except Exception:
            pass
    elif IS_MAC:
        name = _run(["sysctl", "-n", "machdep.cpu.brand_string"]).strip()
    else:
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.lower().startswith("model name"):
                        name = line.split(":", 1)[1].strip()
                        break
        except OSError:
            pass
    name = " ".join((name or platform.processor() or "Unknown CPU").split())
    low = name.lower()
    vendor = "intel" if "intel" in low else "amd" if ("amd" in low or "ryzen" in low) else \
        "apple" if "apple" in low else None
    return {"name": name, "vendor": vendor, "threads": os.cpu_count() or 1}


def _merge(lists):
    """Combine probe results: one entry per adapter, keeping the most trustworthy VRAM figure."""
    prio = {"nvidia-smi": 6, "registry": 5, "rocm-smi": 4, "sysfs": 3, "torch": 3, "sysctl": 3, "wmi": 1, "wmic": 1}
    merged = {}
    for g in [g for lst in lists for g in lst]:
        key = re.sub(r"\(r\)|\(tm\)|[^a-z0-9]", "", g["name"].lower())
        old = merged.get(key)
        if old is None:
            merged[key] = dict(g)
            continue
        better = g["vram_gb"] and (not old["vram_gb"] or old.get("capped") or
                                   prio.get(g["source"], 0) > prio.get(old["source"], 0))
        if better:
            keep = {k: v for k, v in old.items() if k not in g}
            merged[key] = dict(g, **keep)
    return list(merged.values())


def _probe():
    """Everything we can learn cheaply. Tests replace this function."""
    ram = _ram_bytes()
    lists = []
    if IS_WIN:
        lists.append(_win_registry_gpus())
        if not lists[-1] or all(g["vram_gb"] is None for g in lists[-1]):
            lists.append(_win_wmi_gpus())
    elif IS_MAC:
        lists.append(_mac_gpus(ram))
    else:
        lists.append(_linux_gpus())
    if shutil.which("nvidia-smi"):
        lists.append(parse_nvidia_smi(_run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free",
                                            "--format=csv,noheader,nounits"])))
    if shutil.which("rocm-smi"):
        lists.append(parse_rocm_smi(_run(["rocm-smi", "--showproductname", "--showmeminfo", "vram", "--json"])))
    lists.append(_torch_gpus())
    return {"os": "windows" if IS_WIN else "mac" if IS_MAC else "linux", "gpus": _merge(lists),
            "ram_gb": round(ram / GB, 1) if ram else 0.0, "cpu": _cpu(),
            "python": "%d.%d" % sys.version_info[:2]}


def best_gpu(hw):
    """The adapter to generate on: discrete before integrated, then the most VRAM."""
    gpus = [g for g in hw.get("gpus") or [] if g.get("vendor")]
    if not gpus:
        return None
    return sorted(gpus, key=lambda g: (not g.get("integrated"), g.get("vendor") == "apple", g.get("vram_gb") or 0),
                  reverse=True)[0]


def detect(refresh=False):
    """Hardware dict (cached for this process; refresh=True probes again)."""
    if refresh or "hw" not in _cache:
        hw = _probe()
        hw["gpu"] = best_gpu(hw)
        _cache["hw"] = hw
    return _cache["hw"]


def fingerprint(hw=None):
    """Readable, stable summary used to notice hardware changes (rounded so small reporting jitter doesn't count)."""
    hw = hw or detect()
    g = hw.get("gpu") or best_gpu(hw)
    gpu = f"{g['name']} {round((g.get('vram_gb') or 0) * 2) / 2:g} GB" if g else "no GPU"
    return f"{gpu} | {round(hw.get('ram_gb') or 0):d} GB RAM | {(hw.get('cpu') or {}).get('name', '?')}"


# ------------------------------------------------------------------ choosing backend + profile
def _rocm_windows_ok(g, hw):
    """AMD's ROCm PyTorch wheels for Windows (rocm.docs.amd.com) target recent Radeons and need Python 3.12."""
    n = (g.get("name") or "").lower()
    recent = re.search(r"rx\s?(7\d{3}|9\d{3})|ai pro|radeon pro w7", n)
    return bool(recent) and hw.get("python") == "3.12"


def pick_backend(hw, override="auto"):
    """{"backend", "device", "note"} for the best adapter. override = a backend name from config."""
    g = hw.get("gpu") if "gpu" in hw else best_gpu(hw)
    os_ = hw.get("os")
    note = ""
    if override and override != "auto":
        return {"backend": override, "device": _device_for(override), "note": "set by you in /create settings"}
    if not g or g.get("integrated") and g.get("vendor") != "apple":
        if g and g.get("vendor") == "intel" and re.search(r"arc", (g.get("name") or "").lower()):
            note = "Integrated Intel Arc found: `/create settings set backend xpu` may work and is faster than CPU."
        elif g:
            note = f"{g['name']} is an integrated GPU, so generation runs on the CPU."
        return {"backend": "cpu", "device": "cpu", "note": note}
    v = g["vendor"]
    if v == "nvidia":
        b = "cuda"
    elif v == "amd":
        if os_ == "linux":
            b = "rocm"
        elif os_ == "windows":
            b = "rocm" if _rocm_windows_ok(g, hw) else "directml"
            if b == "directml":
                note = ("Using DirectML (works on most AMD/Intel GPUs, but slower and still a preview). AMD's ROCm "
                        "wheels for Windows are faster on RX 7000/9000 cards with Python 3.12.")
        else:
            b = "cpu"
    elif v == "intel":
        b = "xpu" if os_ in ("windows", "linux") else "cpu"
    elif v == "apple":
        b = "mps"
    else:
        b = "cpu"
    return {"backend": b, "device": _device_for(b), "note": note}


def _device_for(backend):
    return {"cuda": "cuda", "rocm": "cuda", "xpu": "xpu", "mps": "mps", "directml": "directml"}.get(backend, "cpu")


def usable_vram(hw):
    g = hw.get("gpu") if "gpu" in hw else best_gpu(hw)
    if not g:
        return 0.0
    if g.get("vendor") == "apple":
        return round((hw.get("ram_gb") or 0) * 0.6, 1)  # unified memory: leave room for macOS and apps
    if g.get("integrated"):
        return 0.0
    return float(g.get("vram_gb") or 4.0)  # unknown or capped (>= 4 GB) dedicated VRAM: assume 4 GB


def pick_profile(hw):
    """cpu / low / mid / high from usable VRAM, capped by system RAM (offloading needs RAM)."""
    b = pick_backend(hw)
    if b["backend"] == "cpu":
        return "cpu"
    v = usable_vram(hw)
    name = "cpu"
    for p in PROFILE_ORDER:
        if v >= PROFILES[p]["min_vram_gb"]:
            name = p
    ram = hw.get("ram_gb") or 0
    if ram and ram < 12 and PROFILES[name]["rank"] > 1:
        name = "low"
    if ram and ram < 6:
        name = "cpu"
    return name


# ------------------------------------------------------------------ config
def _cfg(cfg=None):
    if cfg is not None:
        return cfg
    from kaiyou import config
    return config.Config()


def settings(cfg=None):
    c = (_cfg(cfg).get("create") or {})
    return c if isinstance(c, dict) else {}


def save_settings(new, cfg=None):
    cfg = _cfg(cfg)
    cur = dict(settings(cfg))
    cur.update(new)
    cfg.update({"create": cur})
    return cur


def coerce(key, value):
    """Validate one override; raises ValueError with a readable message."""
    want = OVERRIDABLE.get(key)
    if want is None:
        raise ValueError(f"unknown setting '{key}'. Settings: " + ", ".join(sorted(OVERRIDABLE)))
    if want is bool:
        if isinstance(value, bool):
            return value
        s = str(value).lower()
        if s in ("1", "true", "yes", "on"):
            return True
        if s in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"{key} must be on or off")
    try:
        value = want(value)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a {want.__name__}") from None
    if key in CHOICES and value not in CHOICES[key]:
        raise ValueError(f"{key} must be one of: " + ", ".join(CHOICES[key]))
    if want is int and value < 0:
        raise ValueError(f"{key} can't be negative")
    if key.endswith("_size") and not 128 <= value <= 4096:
        raise ValueError(f"{key} must be between 128 and 4096")
    if key == "refine_strength" and not 0.05 <= value <= 1.0:
        raise ValueError("refine_strength must be between 0.05 and 1.0")
    return value


def get_profile(cfg=None, hw=None):
    """The effective generation settings: auto- or user-picked profile + overrides + backend."""
    hw = hw or detect()
    s = settings(cfg)
    auto = pick_profile(hw)
    name = s.get("profile") or "auto"
    pinned = name in PROFILES
    if not pinned:
        name = auto
    out = dict(GENERAL_DEFAULTS)
    out.update(PROFILES[name])
    for k, v in (s.get("overrides") or {}).items():
        try:
            out[k] = coerce(k, v)
        except ValueError:
            continue
    be = pick_backend(hw, out.get("backend", "auto"))
    if be["backend"] == "cpu" and out["dtype"] != "float32":
        out["dtype"] = "float32"  # half precision on CPU is slow or unsupported
    if name == "mid" and 0 < usable_vram(hw) < 9.5 and "offload" not in (s.get("overrides") or {}):
        out["offload"] = "model"  # 8 GB cards: keep only the running model on the GPU
    if 0 < usable_vram(hw) < 12 and "vae_tiling" not in (s.get("overrides") or {}):
        out["vae_tiling"] = True  # big decodes spill VRAM on 8-12 GB cards; tiling costs almost nothing
    if be["backend"] == "directml" and out["offload"] != "none":
        out["offload"] = "none"  # accelerate's CPU offload hooks expect cuda/xpu/mps devices
    out.update(name=name, auto_profile=auto, pinned=pinned, backend=be["backend"], device=be["device"],
               backend_note=be["note"], vram_gb=usable_vram(hw))
    return out


def _fits(key, value, prof):
    if key in ("draft_size", "refine_size", "video_size") and value > prof["max_size"]:
        return False
    if key == "draft_batch" and value > max(prof["draft_batch"], 1) * 2:
        return False
    if key == "offload" and value == "none" and prof["offload"] != "none":
        return False
    if key == "dtype" and value != "float32" and prof["dtype"] == "float32":
        return False
    if key == "backend" and value not in ("auto", "cpu"):
        return False  # re-detect the backend on new hardware
    if key in ("image_model", "video_model", "i2v_model"):
        need = {"flux-schnell": 3, "wan-1.3b": 2, "ltx-video": 2, "sdxl-turbo": 2, "animatediff-lightning": 1}
        return need.get(value, 0) <= prof["rank"]
    return True


def check_hardware_change(cfg=None, hw=None):
    """Compare the stored fingerprint with this PC. On a change, re-pick the profile, drop overrides that no longer
    fit, save, and return a one-time message. Returns None when nothing changed (or on the very first run)."""
    cfg = _cfg(cfg)
    hw = hw or detect()
    s = settings(cfg)
    fp = fingerprint(hw)
    old = s.get("fingerprint")
    if old == fp:
        return None
    auto = pick_profile(hw)
    if not old:
        save_settings({"fingerprint": fp, "auto_profile": auto}, cfg)
        return None
    notes = []
    new = {"fingerprint": fp, "auto_profile": auto}
    pinned = s.get("profile")
    target = auto
    if pinned in PROFILES:
        if PROFILES[pinned]["rank"] > PROFILES[auto]["rank"]:
            new["profile"] = "auto"
            notes.append(f"your pinned '{pinned}' profile needs more than this hardware has")
        else:
            target = pinned
    prof = PROFILES[target]
    kept, dropped = {}, []
    for k, v in (s.get("overrides") or {}).items():
        try:
            v = coerce(k, v)
        except ValueError:
            dropped.append(k)
            continue
        (kept.__setitem__(k, v) if _fits(k, v, prof) else dropped.append(k))
    if dropped:
        notes.append("reset settings that no longer fit: " + ", ".join(sorted(dropped)))
    new["overrides"] = kept
    save_settings(new, cfg)
    g = hw.get("gpu") or best_gpu(hw)
    what = (f"New GPU detected: {g['name']}" + (f" ({g['vram_gb']:g} GB)" if g.get("vram_gb") else "")) if g and \
        (old.split(" | ")[0] != fp.split(" | ")[0]) else f"Hardware changed: {fp}"
    label = PROFILES[target]["label"]
    msg = f"{what}. Switched to the {target} profile ({label})."
    if pinned in PROFILES and target == pinned:
        msg = f"{what}. Kept your pinned {target} profile ({label})."
    if notes:
        msg += " Also " + "; ".join(notes) + "."
    return msg


# ------------------------------------------------------------------ extras for other modules
def encoder_hint(hw=None):
    """ffmpeg H.264 encoders to try, best first. Delegates to kaiyou/hwenc.py (which proves an encoder works with a tiny
    test encode); when the user's video_encoder setting is "auto", the detected GPU vendor is tried first."""
    try:
        from kaiyou import hwenc
        pref = hwenc.preference()
        if pref == "auto":
            hw = hw or detect()
            v = ((hw.get("gpu") or best_gpu(hw)) or {}).get("vendor")
            pref = v if v in hwenc.VENDORS else "auto"
        enc, _ = hwenc.pick("h264", pref)
        return [enc] + (["libx264"] if enc != "libx264" else [])
    except Exception:
        return ["libx264"]


def report(hw=None, cfg=None):
    hw = hw or detect()
    p = get_profile(cfg, hw)
    gpus = hw.get("gpus") or []
    lines = ["## Hardware", f"- CPU: {hw['cpu']['name']} ({hw['cpu']['threads']} threads)",
             f"- RAM: {hw.get('ram_gb') or '?'} GB"]
    if not gpus:
        lines.append("- GPU: none found (generation will use the CPU)")
    for g in gpus:
        vram = f"{g['vram_gb']:g} GB" if g.get("vram_gb") else "VRAM unknown"
        if g.get("capped"):
            vram = "4 GB or more (Windows reports at most 4 GB here)"
        kind = "integrated" if g.get("integrated") else "dedicated"
        lines.append(f"- GPU: {g['name']} - {(g.get('vendor') or 'unknown vendor').upper()}, {vram}, {kind} "
                     f"(from {g['source']})")
    lines += ["", "## Generation profile",
              f"- Profile: **{p['name']}** - {PROFILES[p['name']]['label']}" +
              (" (pinned by you)" if p["pinned"] else " (picked automatically)"),
              f"- Backend: **{p['backend']}** on `{p['device']}`, {p['dtype']}" +
              (f", CPU offload: {p['offload']}" if p["offload"] != "none" else ""),
              f"- Pictures: {p['image_model']}, drafts {p['drafts']} x {p['draft_size']} px in {p['draft_steps']} "
              f"step(s), refine {'on' if p['refine'] else 'off'} to {p['refine_size']} px",
              f"- Video: {p['video_model']} at {p['video_size']} px; from an image: {p['i2v_model']}",
              f"- Video encoders to try: {', '.join(encoder_hint(hw))}"]
    if p["backend_note"]:
        lines.append(f"- Note: {p['backend_note']}")
    lines.append("\n`/create settings` to change anything, `/hardware refresh` after swapping parts.")
    return "\n".join(lines)
