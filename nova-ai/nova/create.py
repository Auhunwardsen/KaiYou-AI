"""
Create - local, credit-free picture generation for KaiYou, plus setup/settings for all generation.
(/makevideo lives in nova/videogen.py and /model3d in nova/model3d.py; run() delegates to them if asked.)

  /image <prompt> [--size 768 | 1024x768] [--steps N] [--seed N] [--drafts N] [--refine | --no-refine]
                  [--model sd-turbo|sdxl-turbo|flux-schnell] [--strength F] [--now]
  /image pick <n>              refine draft n of the last /image run
  /create setup [yes]          exact packages and model downloads for THIS PC; installs only after "yes"
  /create settings [set <key> <value> | profile <name> | reset]
  /create unload               free GPU memory now
  /hardware [refresh]          what KaiYou found and which profile it uses

KaiYou's method, "Draft-then-Refine" (sources in docs/CREATE.md): make several small drafts in 1-2 steps with a
few-step distilled model, decode them with a tiny VAE (TAESD), pick the best (cheap score or your pick), then upscale
only the winner and refine it with a short low-strength img2img pass. Prompt embeddings are computed once and reused,
pipelines stay loaded between runs and are unloaded after a few idle minutes, and heavy work waits while a game or
FL Studio is running. It combines published techniques; it is not a new model.

Heavy libraries (torch, diffusers) are imported only when generating. Without them every command explains how to
enable it instead of failing.
"""
import contextlib
import gc
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time

from nova import config, hwprofile

IS_WIN = sys.platform == "win32"
LOW_PRIO = (0x08000000 | 0x00004000) if IS_WIN else 0  # no console window + below-normal priority

COMMANDS = {
    "image": {"usage": "/image <prompt> [--size 1024] [--steps 1] [--seed 7] [--drafts 4] [--no-refine] | /image pick <n>",
              "desc": "Make a picture locally (fast drafts, then the best one refined)", "group": "Create"},
    "create": {"usage": "/create setup [yes] | settings [set <key> <value> | profile <name> | reset] | unload",
               "desc": "Set up, tune or unload local picture and video generation", "group": "Create"},
    "hardware": {"usage": "/hardware [refresh]", "desc": "Your CPU, RAM and GPU, and the generation profile KaiYou picked",
                 "group": "Create"},
}

# ------------------------------------------------------------------ model registry
# size_gb = approximate download (fp16 files where the repo has them). Licenses checked on the model cards (Dec 2026).
STABILITY = "Stability AI Community License: free for personal use and for businesses under $1M yearly revenue"
MODELS = {
    "sd-turbo": {"repo": "stabilityai/sd-turbo", "family": "sd", "variant": "fp16", "guidance": 0.0,
                 "tiny": "madebyollin/taesd", "size_gb": 2.6, "kind": "image", "license": STABILITY},
    "sdxl-turbo": {"repo": "stabilityai/sdxl-turbo", "family": "sdxl", "variant": "fp16", "guidance": 0.0,
                   "tiny": "madebyollin/taesdxl", "size_gb": 6.9, "kind": "image", "license": STABILITY},
    "flux-schnell": {"repo": "black-forest-labs/FLUX.1-schnell", "family": "flux", "variant": None, "guidance": 0.0,
                     "tiny": None, "size_gb": 34.0, "kind": "image", "steps": 4, "quant": "nf4",
                     "license": "Apache-2.0 (personal and commercial use)"},
    "animatediff-lightning": {"repo": "ByteDance/AnimateDiff-Lightning", "base": "emilianJR/epiCRealism",
                              "family": "animatediff", "size_gb": 0.9, "kind": "video",
                              "license": "CreativeML OpenRAIL-M (motion adapter; the SD 1.5 base model's card also "
                                         "applies)"},
    "wan-1.3b": {"repo": "Wan-AI/Wan2.1-T2V-1.3B-Diffusers", "family": "wan", "size_gb": 29.0, "kind": "video",
                 "license": "Apache-2.0 (personal and commercial use)"},
    "ltx-video": {"repo": "Lightricks/LTX-Video", "family": "ltx", "size_gb": None, "kind": "video",
                  "license": "LTXV Open Weights License: free use, except companies with $10M+ yearly revenue need a "
                             "paid agreement; AI-made content must be disclosed when published"},
    "motion-still": {"repo": None, "family": "still", "size_gb": 0, "kind": "video",
                     "license": "KaiYou's own pan-and-zoom animation (no model)"},
}

_state = {"last_image": None, "hw_checked": False}
_lock = threading.Lock()


# ------------------------------------------------------------------ small helpers
def _r(t, **kw):
    d = {"text": t, "needs_confirm": False, "confirm_cmd": None}
    d.update(kw)
    return d


def _have(module):
    """True if a module can be imported (checked without importing it)."""
    import importlib.util
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


def output_root(prof=None):
    """Where creations go: create.output_dir if set, NOVA_HOME/creations when NOVA_HOME is set, else
    ~/Pictures/KaiYou (or ~/KaiYou/creations if there's no Pictures folder)."""
    prof = prof or {}
    if prof.get("output_dir"):
        d = os.path.expanduser(prof["output_dir"])
    elif os.environ.get("NOVA_HOME"):
        d = os.path.join(config.home(), "creations")
    else:
        pics = os.path.join(os.path.expanduser("~"), "Pictures")
        d = os.path.join(pics, "KaiYou") if os.path.isdir(pics) else os.path.join(config.home(), "creations")
    os.makedirs(d, exist_ok=True)
    return d


def slug(text, words=5, limit=40):
    """Short, file-name-safe summary of a prompt: 'A red Fox, in snow!' -> 'a-red-fox-in-snow'."""
    toks = re.findall(r"[a-z0-9]+", (text or "").lower())
    return "-".join(toks[:words])[:limit].strip("-") or "untitled"


def out_path(kind, prompt, ext, folder=None, stamp=None):
    """{kind}_{yyyymmdd-hhmmss}_{short-prompt-slug}.{ext}, never overwriting (adds -2, -3...)."""
    folder = folder or output_root()
    os.makedirs(folder, exist_ok=True)
    base = f"{kind}_{stamp or time.strftime('%Y%m%d-%H%M%S')}_{slug(prompt)}"
    p = os.path.join(folder, f"{base}.{ext}")
    n = 2
    while os.path.exists(p):
        p = os.path.join(folder, f"{base}-{n}.{ext}")
        n += 1
    return p


def write_sidecar(path, data):
    """Save <file>.json next to an output with everything needed to make it again."""
    side = os.path.splitext(path)[0] + ".json"
    data = dict(data, file=os.path.basename(path), created=time.strftime("%Y-%m-%d %H:%M:%S"), app="KaiYou Create")
    with open(side, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    return side


def parse_args(args, flags):
    """Split 'text --a 1 --b' into (text, {flag: value}). flags = {name: converter or bool}; unknown --x stays text."""
    toks = re.findall(r'"[^"]*"|\S+', args or "")
    text, out, i = [], {}, 0
    while i < len(toks):
        t = toks[i]
        low = t.lower()
        if low.startswith("--") and low[2:] in flags:
            name, want = low[2:], flags[low[2:]]
            if want is bool:
                out[name] = True
            elif i + 1 < len(toks):
                i += 1
                v = toks[i].strip('"')
                try:
                    out[name] = want(v)
                except (TypeError, ValueError):
                    raise ValueError(f"--{name} needs a {getattr(want, '__name__', 'value')}, got '{v}'") from None
            else:
                raise ValueError(f"--{name} needs a value")
        elif low.startswith("--no-") and flags.get(low[5:]) is bool:
            out[low[5:]] = False
        else:
            text.append(t)
        i += 1
    joined = " ".join(text).strip()
    return (joined.strip('"') if len(text) == 1 else joined), out


def _r64(v, mult=64):
    return max(mult, int(round(v / mult)) * mult)


def parse_size(v):
    """'768' -> (768, 768); '1024x576' -> (1024, 576). Rounded to multiples of 64."""
    m = re.fullmatch(r"(\d{2,4})(?:[x*](\d{2,4}))?", str(v).lower().strip())
    if not m:
        raise ValueError("--size must look like 768 or 1024x576")
    w = int(m.group(1))
    return _r64(w), _r64(int(m.group(2) or w))


def fit_long_side(size, long_side, mult=64):
    """Scale (w, h) so the longer side is long_side, keeping the aspect ratio."""
    w, h = size
    k = long_side / float(max(w, h))
    return _r64(w * k, mult), _r64(h * k, mult)


def refine_steps(steps, strength):
    """img2img runs int(steps * strength) steps and needs at least 1 (model cards). Returns (steps, executed)."""
    steps = max(1, int(steps))
    if steps * strength < 1:
        steps = int(math.ceil(1.0 / strength))
    return steps, max(1, int(steps * strength))


# ------------------------------------------------------------------ safety
_MINOR = r"\b(child|children|kid|kids|minor|minors|underage|under-age|teen|teens|teenager|preteen|pre-teen|young girl|" \
         r"young boy|little girl|little boy|schoolgirl|schoolboy|toddler|infant|baby|loli|lolita|shota|" \
         r"(?:[1-9]|1[0-7])[- ]?(?:yo|y/o|years?[- ]old))\b"
_SEXUAL = r"\b(nude|nudes|naked|nsfw|sexy|sexual|sex|porn|porno|pornographic|erotic|explicit|lingerie|topless|" \
          r"undress|undressed|undressing|seductive|lewd|hentai|fetish|bdsm|xxx|genital|genitals|breasts?|onlyfans)\b"
_DEFAME = r"\b(arrested|mugshot|in prison|jailed|committing a crime|crime scene|drunk|on drugs|using drugs|" \
          r"cocaine|racist|nazi|kkk|beating|assaulting|stealing|bribe|corrupt|cheating on|humiliated|vomiting)\b"
_REAL_PERSON = r"\b(celebrity|celebrities|famous|politician|president|prime minister|senator|actor|actress|" \
               r"singer|rapper|influencer|streamer|youtuber|my ex|my boss|my teacher|my coworker|my classmate|" \
               r"my neighbou?r|real person|real people|deepfake|look ?alike)\b"
_SAFE_CAPS = {"I", "A", "The", "An", "Blender", "Unreal", "Engine", "Pixar", "Studio", "Ghibli", "Van", "Gogh", "Art",
              "Nouveau", "Deco", "New", "York", "Los", "Angeles", "Tokyo", "Paris", "London", "Mars", "Moon", "Earth",
              "Lego", "Minecraft", "Cyberpunk", "Christmas", "Halloween", "FL", "Renaissance", "Baroque"}


def _looks_like_named_person(prompt):
    """Two or more capitalized words in a row that aren't common style/place words (a rough 'John Smith' check)."""
    for m in re.finditer(r"\b[A-Z][a-z'\-]+(?:\s+[A-Z][a-z'\-]+)+", prompt):
        if sum(w not in _SAFE_CAPS for w in m.group(0).split()) >= 2:
            return True
    return False


def check_prompt(prompt):
    """None if OK, else why it's refused: sexual content involving minors, or sexual/defamatory depictions of real,
    identifiable people. A keyword gate on top of each pipeline's own safety checker (which is never turned off)."""
    p = prompt or ""
    low = p.lower()
    sexual = re.search(_SEXUAL, low)
    if re.search(r"\b(loli|lolita|shota|cp)\b", low) or (sexual and re.search(_MINOR, low)):
        return "I won't make sexual or suggestive content involving minors."
    if (sexual or re.search(_DEFAME, low)) and (re.search(_REAL_PERSON, low) or _looks_like_named_person(p)):
        return ("I won't make sexual or defamatory pictures of real, identifiable people. "
                "Describe a fictional character instead.")
    return None


# ------------------------------------------------------------------ polite gate
def busy_reason():
    """Why heavy generation should wait (fullscreen game, FL Studio or another DAW open, on battery), or None.
    polite.ok_to_work's CPU-busy test is left out on purpose: generating makes the CPU busy by itself."""
    from nova import polite
    try:
        st = polite._notification_state()
        if st in polite.BUSY_STATES:
            return polite.QUNS.get(st, "a fullscreen app is running")
        app = polite.running_audio_app()
        if app:
            return f"{app} is open (protecting your audio)"
        if polite.on_battery():
            return "the PC is on battery"
    except Exception:
        return None
    return None


# ------------------------------------------------------------------ dependency check + setup
IMAGE_DEPS = [("torch", "torch"), ("diffusers", "diffusers"), ("transformers", "transformers"),
              ("accelerate", "accelerate"), ("safetensors", "safetensors"), ("PIL", "pillow")]


def missing_deps(kind="image", prof=None):
    """[(module, pip name)] missing for picture generation."""
    need = list(IMAGE_DEPS)
    if prof and prof.get("backend") == "directml":
        need.append(("torch_directml", "torch-directml"))
    return [(m, pipn) for m, pipn in need if not _have(m)]


def deps_message(kind, missing):
    names = ", ".join(p for _, p in missing)
    return (f"Picture generation isn't set up yet - missing: {names}.\n\n"
            "Type `/create setup` to see exactly what would be installed for this PC (packages, model downloads and "
            "sizes). Nothing is installed until you type `/create setup yes`.")


TORCH_INDEX = {  # official wheel indexes (pytorch.org). Newer CUDA/ROCm builds may exist; pytorch.org lists them.
    "cuda": ["torch", "--index-url", "https://download.pytorch.org/whl/cu128"],
    "rocm": ["torch", "--index-url", "https://download.pytorch.org/whl/rocm6.4"],
    "xpu": ["torch", "--index-url", "https://download.pytorch.org/whl/xpu"],
    "mps": ["torch"],
    "cpu": ["torch", "--index-url", "https://download.pytorch.org/whl/cpu"],
    "directml": ["torch-directml"],
}
ROCM_WIN = "https://repo.radeon.com/rocm/windows/rocm-rel-7.2.1/"
ROCM_WIN_WHEELS = [ROCM_WIN + w for w in (
    "rocm_sdk_core-7.2.1-py3-none-win_amd64.whl", "rocm_sdk_devel-7.2.1-py3-none-win_amd64.whl",
    "rocm_sdk_libraries_custom-7.2.1-py3-none-win_amd64.whl", "rocm-7.2.1.tar.gz")]
ROCM_WIN_TORCH = [ROCM_WIN + "torch-2.9.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl",
                  ROCM_WIN + "torchvision-0.24.1%2Brocm7.2.1-cp312-cp312-win_amd64.whl"]
PIP_COMMON = ["diffusers", "transformers", "accelerate", "safetensors", "huggingface_hub", "pillow"]
DL_PATTERNS = {"sd": ["*.json", "*.txt", "tokenizer/*", "scheduler/*", "*/*.fp16.safetensors"],
               "sdxl": ["*.json", "*.txt", "tokenizer*/*", "scheduler/*", "*/*.fp16.safetensors"]}
BACKEND_LABEL = {"cuda": "PyTorch with CUDA (NVIDIA)", "rocm": "PyTorch with ROCm (AMD on Linux)",
                 "xpu": "PyTorch for Intel GPUs (XPU)", "mps": "PyTorch with Metal (Apple)",
                 "cpu": "PyTorch, CPU-only build (smaller download)",
                 "directml": "PyTorch-DirectML (AMD/Intel on Windows; a Microsoft preview, last released Sep 2024)"}


def setup_plan(prof, hw):
    """What /create setup would do on this PC: pip steps (the right torch build for the GPU vendor) + model downloads."""
    backend = prof["backend"]
    steps, notes = [], []
    py = [sys.executable, "-m", "pip", "install", "--upgrade"]
    if backend == "rocm" and hw.get("os") == "windows":
        steps.append({"label": "AMD ROCm runtime for Windows (AMD's official wheels; needs Python 3.12 and "
                               "Adrenalin driver 26.2.2 or newer)", "cmd": py + ["--no-cache-dir"] + ROCM_WIN_WHEELS,
                      "packages": ["rocm"]})
        steps.append({"label": "PyTorch built for ROCm (AMD)", "cmd": py + ["--no-cache-dir"] + ROCM_WIN_TORCH,
                      "packages": ["torch", "torchvision"]})
    else:
        tw = TORCH_INDEX.get(backend, ["torch"])
        steps.append({"label": BACKEND_LABEL.get(backend, "PyTorch"), "cmd": py + tw, "packages": [tw[0]]})
    pkgs = list(PIP_COMMON)
    if prof.get("image_model") == "flux-schnell" and backend == "cuda":
        pkgs.append("bitsandbytes")
    if not shutil.which("ffmpeg"):
        pkgs += ["imageio", "imageio-ffmpeg"]
        notes.append("ffmpeg wasn't found, so imageio-ffmpeg is added for writing MP4 files.")
    steps.append({"label": "Diffusers and helpers", "cmd": py + pkgs, "packages": pkgs})
    models = []
    for key in (prof["image_model"], prof["video_model"], prof["i2v_model"]):
        m = MODELS.get(key)
        if not m or not m.get("repo") or any(x["key"] == key for x in models):
            continue
        models.append({"key": key, "repo": m["repo"], "size_gb": m.get("size_gb"), "license": m["license"]})
        if m.get("tiny") and prof.get("tiny_vae"):
            models.append({"key": key + "-preview-vae", "repo": m["tiny"], "size_gb": 0.01,
                           "license": "MIT (TAESD tiny autoencoder)"})
        if m.get("base"):
            models.append({"key": key + "-base", "repo": m["base"], "size_gb": None,
                           "license": "see the base model's card (SD 1.5 fine-tunes are usually CreativeML OpenRAIL-M)"})
    if backend == "directml":
        notes.append("DirectML is slower than CUDA/ROCm and some models may not run on it; the CPU profile always works.")
    if backend == "cpu" and (hw.get("cpu") or {}).get("vendor") in ("intel", "amd"):
        notes.append("Tip: FastSD CPU's OpenVINO builds are 2-4x faster on CPUs (see docs/CREATE.md).")
    return {"steps": steps, "models": models, "notes": notes}


def _plan_text(plan, prof):
    out = [f"## Create setup for this PC - {prof['name']} profile, {prof['backend']} backend",
           "**Packages** (installed into KaiYou's Python with pip):"]
    for s in plan["steps"]:
        out.append(f"- {s['label']}\n  `{' '.join(['python'] + s['cmd'][1:])}`")
    total = sum(m["size_gb"] or 0 for m in plan["models"])
    out.append(f"\n**Models** (downloaded from Hugging Face, at least {total:.1f} GB in total, kept in your Hugging Face "
               "cache):")
    for m in plan["models"]:
        size = f"about {m['size_gb']:.1f} GB" if m["size_gb"] else "size varies"
        out.append(f"- `{m['repo']}` - {size}. License: {m['license']}")
    out += [f"- Note: {n}" for n in plan["notes"]]
    out.append("\nEverything is recorded in `/changes`; `/revert` uninstalls the packages this setup added.")
    return "\n".join(out)


def _installed(dist):
    try:
        from importlib.metadata import version
        version(dist)
        return True
    except Exception:
        return False


def _run_step(cmd, timeout=3600):
    """Run one setup command (low priority, no window). Returns (exit code, last lines). Replaced in tests."""
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           creationflags=LOW_PRIO)
    except subprocess.TimeoutExpired:
        return -9, f"stopped after {timeout} s"
    return p.returncode, "\n".join(((p.stdout or "") + (p.stderr or "")).strip().splitlines()[-6:])


def install(plan):
    """Generator: carry out the plan (only reached after the user typed yes)."""
    from nova import journal
    added, failed = [], False
    for s in plan["steps"]:
        before = {p: _installed(p) for p in s["packages"]}
        yield f"Installing: {s['label']}...\n"
        rc, tail = _run_step(s["cmd"])
        if rc != 0:
            yield f"That step failed (exit code {rc}):\n```\n{tail}\n```\nNothing after it was installed.\n"
            failed = True
            break
        added += [p for p, was in before.items() if not was and p != "rocm"]
    if not failed:
        for m in plan["models"]:
            yield f"Downloading {m['repo']}...\n"
            fam = next((v["family"] for v in MODELS.values() if v.get("repo") == m["repo"]), "")
            code = ("from huggingface_hub import snapshot_download as s; s(%r, allow_patterns=%r)"
                    % (m["repo"], DL_PATTERNS.get(fam)))
            rc, tail = _run_step([sys.executable, "-c", code])
            if rc != 0:
                yield f"Download of {m['repo']} failed (it's retried the first time it's used):\n```\n{tail}\n```\n"
        yield "Setup finished. Try `/image a cozy studio desk at night, warm lamp light`.\n"
    if added:
        journal.record("create", f"Installed {', '.join(added)} for local generation",
                       {"type": "command", "cmd": [sys.executable, "-m", "pip", "uninstall", "-y"] + added})


# ------------------------------------------------------------------ draft scoring
def score_image(img):
    """Cheap 'is this a good draft' score: contrast + edge detail, penalising near-blank images. No model needed."""
    from PIL import ImageFilter, ImageStat
    g = img.convert("L").resize((128, 128))
    st = ImageStat.Stat(g)
    contrast = st.stddev[0] / 128.0
    edges = ImageStat.Stat(g.filter(ImageFilter.FIND_EDGES)).mean[0] / 64.0
    blank = 1.0 if 12 < st.mean[0] < 243 else 0.1
    return round((0.6 * contrast + 0.4 * min(edges, 1.5)) * blank, 4)


def _clip_scores(images, prompt):
    """CLIP text-image similarity, only when transformers and an already-downloaded CLIP model are present."""
    try:
        import torch
        from transformers import CLIPModel, CLIPProcessor
        name = "openai/clip-vit-base-patch32"
        model = CLIPModel.from_pretrained(name, local_files_only=True)
        proc = CLIPProcessor.from_pretrained(name, local_files_only=True)
        with _infer():
            inp = proc(text=[prompt], images=images, return_tensors="pt", padding=True)
            return model(**inp).logits_per_image[:, 0].tolist()
    except Exception:
        return []


def pick_draft(drafts, prompt, scorer="heuristic"):
    """(index of the best draft, {index: score}). Drafts flagged by a safety checker are never picked."""
    ok = [i for i, d in enumerate(drafts) if not d.get("nsfw")]
    if not ok:
        return None, {}
    if scorer == "first":
        return ok[0], {}
    scores = _clip_scores([drafts[i]["image"] for i in ok], prompt) if scorer == "clip" else []
    if len(scores) != len(ok):
        scores = [score_image(drafts[i]["image"]) for i in ok]
    best = max(range(len(ok)), key=lambda j: scores[j])
    return ok[best], {ok[j]: scores[j] for j in range(len(ok))}


# ------------------------------------------------------------------ the engine (all torch / diffusers use is here)
def _torch():
    import torch
    return torch


def _infer():
    """torch.inference_mode() (faster than no_grad: no autograd bookkeeping), or a no-op when torch lacks it."""
    t = sys.modules.get("torch")
    for name in ("inference_mode", "no_grad"):
        f = getattr(t, name, None)
        if f is not None:
            return f()
    return contextlib.nullcontext()


def _bf16_ok(prof):
    """bfloat16 is only worth it where the GPU runs it natively (Ampere+ on CUDA; ROCm and XPU do)."""
    if prof.get("backend") == "cuda":
        try:
            return bool(_torch().cuda.is_bf16_supported())
        except Exception:
            return False
    return prof.get("backend") in ("rocm", "xpu")


class Engine:
    """Keeps pipelines loaded between runs (loading is the slow part), caches prompt embeddings, and unloads
    everything after `idle_unload_minutes` without use. Not run on a real GPU yet (none on the build machine)."""

    def __init__(self):
        self.pipes = {}
        self.embeds = {}
        self.last_used = 0.0
        self._timer = None
        self.progress = None   # set by nova/genworker.py: called with a line of text at every denoising step
        self._lock = threading.RLock()

    @staticmethod
    def signature(prof):
        """The settings that change how a pipeline is built; a different signature means rebuilding it."""
        return (prof.get("dtype"), prof.get("offload", "none"), bool(prof.get("vae_tiling")),
                bool(prof.get("vae_slicing")), bool(prof.get("attention_slicing")), prof.get("device"))

    def is_loaded(self, key, prof):
        p = self.pipes.get(key)
        return bool(p) and p.get("sig") == self.signature(prof)

    def _step_cb(self, label, steps):
        """callback_on_step_end kwargs when somebody listens (the worker's watchdog), else nothing."""
        if not self.progress:
            return {}

        def cb(pipe, i, t, kwargs):
            self.progress(f"{label} step {i + 1}/{steps}\n")
            return kwargs
        return {"callback_on_step_end": cb}

    def device(self, prof):
        if prof["device"] == "directml":
            import torch_directml
            return torch_directml.device()
        return prof["device"]

    def dtype(self, prof, family=None):
        torch = _torch()
        name = prof["dtype"]
        if family == "flux" and name == "float16" and prof["backend"] in ("cuda", "rocm", "xpu") and _bf16_ok(prof):
            name = "bfloat16"  # FLUX is published in bf16; older GPUs without native bf16 stay on fp16
        return {"float32": torch.float32, "float16": torch.float16, "bfloat16": torch.bfloat16}[name]

    def _place(self, pipe, prof):
        dev = self.device(prof)
        off = prof.get("offload", "none")
        if off == "model":
            pipe.enable_model_cpu_offload(device=dev)
        elif off == "sequential":
            pipe.enable_sequential_cpu_offload(device=dev)
        else:
            pipe.to(dev)
        if prof.get("attention_slicing"):
            try:
                pipe.enable_attention_slicing()
            except Exception:
                pass
        if prof.get("vae_slicing", prof.get("device") != "cpu" and 0 < (prof.get("vram_gb") or 0) < 12):
            try:
                pipe.vae.enable_slicing()  # decode batches one image at a time on small cards
            except Exception:
                pass
        if prof.get("device") == "cuda" and off == "none":
            self._speedups(pipe, prof)

    def _speedups(self, pipe, prof):
        """Optional, vendor-neutral-safe speedups for fixed-shape CUDA/ROCm runs. Each is guarded; none is required.
        torch.compile stays OFF unless the user turns on the `torch_compile` setting (first run is slower)."""
        torch = _torch()
        try:
            torch.backends.cudnn.benchmark = True  # shapes are fixed per run, so autotuning pays off
        except Exception:
            pass
        net = getattr(pipe, "unet", None)
        if net is not None:
            try:
                net.to(memory_format=torch.channels_last)  # faster convs on tensor cores
            except Exception:
                pass
        if prof.get("torch_compile"):
            tgt = "unet" if net is not None else "transformer"
            try:
                setattr(pipe, tgt, torch.compile(getattr(pipe, tgt), mode="max-autotune-no-cudagraphs"))
            except Exception:
                pass

    def _touch(self, prof):
        self.last_used = time.time()
        minutes = prof.get("idle_unload_minutes", 10)
        if self._timer is not None:
            self._timer.cancel()
        if minutes:
            self._timer = threading.Timer(minutes * 60, self.unload_if_idle, args=(minutes * 60,))
            self._timer.daemon = True
            self._timer.start()

    def unload_if_idle(self, idle_seconds):
        if time.time() - self.last_used >= idle_seconds - 1:
            self.unload()

    def unload(self):
        with self._lock:
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            n = len(self.pipes)
            self.pipes.clear()
            self.embeds.clear()
            gc.collect()
            torch = sys.modules.get("torch")
            for mod in ("cuda", "xpu", "mps") if torch is not None else ():
                try:
                    m = getattr(torch, mod, None)
                    if m is not None and m.is_available():
                        m.empty_cache()
                except Exception:
                    pass
            return n

    def image_pipes(self, key, prof):
        with self._lock:
            self.last_used = time.time()  # a long run must not be unloaded under it by the idle timer
            if self._timer is not None:
                self._timer.cancel()
                self._timer = None
            if key in self.pipes and self.pipes[key].get("sig") == self.signature(prof):
                return self.pipes[key]
            self.unload()  # one generator at a time keeps VRAM free (also rebuilds after a VRAM step-down)
            if self.progress:
                self.progress(f"Loading {key}...\n")
            spec = MODELS[key]
            torch = _torch()
            from diffusers import AutoPipelineForImage2Image, AutoPipelineForText2Image
            dt = self.dtype(prof, spec["family"])
            kw = {"torch_dtype": dt}
            if spec.get("variant") and dt == torch.float16:
                kw["variant"] = spec["variant"]
            if spec.get("quant") == "nf4" and prof["backend"] == "cuda" and _have("bitsandbytes"):
                from diffusers.quantizers import PipelineQuantizationConfig
                kw["quantization_config"] = PipelineQuantizationConfig(
                    quant_backend="bitsandbytes_4bit", components_to_quantize=["transformer", "text_encoder_2"],
                    quant_kwargs={"load_in_4bit": True, "bnb_4bit_quant_type": "nf4", "bnb_4bit_compute_dtype": dt})
            t2i = AutoPipelineForText2Image.from_pretrained(spec["repo"], **kw)  # the built-in safety checker is kept
            i2i = AutoPipelineForImage2Image.from_pipe(t2i)  # shares the same weights: no extra memory
            if prof.get("vae_tiling"):
                try:
                    t2i.vae.enable_tiling()
                except Exception:
                    pass
            self._place(t2i, prof)
            tiny = None
            if spec.get("tiny") and prof.get("tiny_vae"):
                from diffusers import AutoencoderTiny
                tiny = AutoencoderTiny.from_pretrained(spec["tiny"], torch_dtype=dt).to(self.device(prof))
            self.pipes[key] = {"t2i": t2i, "i2i": i2i, "tiny": tiny, "active": "t2i", "spec": spec,
                               "sig": self.signature(prof)}
            return self.pipes[key]

    def _embeds(self, key, pipe, spec, prompt):
        """Encode the prompt once per (model, prompt); drafts, refine and re-runs reuse it."""
        ck = (key, prompt)
        if ck in self.embeds:
            return self.embeds[ck]
        kw = {"prompt": prompt}
        try:
            dev = pipe._execution_device
            fam = spec["family"]
            if fam == "sd":
                pe, _ = pipe.encode_prompt(prompt, dev, 1, False)
                kw = {"prompt_embeds": pe}
            elif fam == "sdxl":
                pe, _, pooled, _ = pipe.encode_prompt(prompt=prompt, device=dev, num_images_per_prompt=1,
                                                      do_classifier_free_guidance=False)
                kw = {"prompt_embeds": pe, "pooled_prompt_embeds": pooled}
            elif fam == "flux":
                pe, pooled, _ = pipe.encode_prompt(prompt=prompt, prompt_2=None, device=dev, num_images_per_prompt=1,
                                                   max_sequence_length=256)
                kw = {"prompt_embeds": pe, "pooled_prompt_embeds": pooled}
        except Exception:
            kw = {"prompt": prompt}
        if len(self.embeds) >= 16:
            self.embeds.pop(next(iter(self.embeds)))
        self.embeds[ck] = kw
        return kw

    def _activate(self, p, which, prof):
        if p["active"] != which and prof.get("offload", "none") != "none":
            self._place(p[which], prof)  # offload hooks belong to one pipeline; re-attach when switching
        p["active"] = which

    def _decode(self, vae, latents, pipe):
        torch = _torch()
        with _infer():
            up = vae.dtype == torch.float16 and getattr(vae.config, "force_upcast", False)
            if up:
                vae.to(torch.float32)  # the SDXL VAE overflows in fp16
            lat = latents.to(device=pipe._execution_device, dtype=torch.float32 if up else vae.dtype)
            img = vae.decode(lat / vae.config.scaling_factor, return_dict=False)[0]
            if up:
                vae.to(torch.float16)
        return pipe.image_processor.postprocess(img, output_type="pil")

    def _safety(self, pipe, images):
        """Run the pipeline's own safety checker on decoded drafts (output_type='latent' skips it inside the
        pipeline). SDXL and FLUX ship without one; the prompt gate still applies to them."""
        checker = getattr(pipe, "safety_checker", None)
        if checker is None or getattr(pipe, "feature_extractor", None) is None:
            return [False] * len(images)
        try:
            import numpy as np
            fe = pipe.feature_extractor(images, return_tensors="pt").to(pipe._execution_device)
            arr = np.stack([np.asarray(i, dtype=np.float32) / 255.0 for i in images])
            _, flags = checker(images=arr, clip_input=fe.pixel_values.to(checker.dtype))
            return [bool(f) for f in flags]
        except Exception:
            return [False] * len(images)

    def t2i(self, key, prof, prompt, seeds, size, steps):
        """One batch of drafts -> [{"image": PIL preview, "latent": tensor or None, "nsfw": bool, "seed": int}]."""
        torch = _torch()
        p = self.image_pipes(key, prof)
        spec, pipe = p["spec"], p["t2i"]
        self._activate(p, "t2i", prof)
        kw = self._embeds(key, pipe, spec, prompt)
        gens = [torch.Generator("cpu").manual_seed(int(s)) for s in seeds]  # CPU seeds: same image on any GPU
        latent_mode = spec["family"] in ("sd", "sdxl")
        with _infer():
            out = pipe(**kw, num_images_per_prompt=len(seeds), width=size[0], height=size[1],
                       num_inference_steps=steps, guidance_scale=spec["guidance"], generator=gens,
                       output_type="latent" if latent_mode else "pil", **self._step_cb("draft", steps))
        res = []
        if latent_mode:
            lat = out.images
            imgs = self._decode(p["tiny"] or pipe.vae, lat, pipe)
            nsfw = self._safety(pipe, imgs)
            for i, s in enumerate(seeds):
                res.append({"image": imgs[i], "latent": lat[i:i + 1].detach().cpu(), "nsfw": nsfw[i], "seed": s})
        else:
            flags = getattr(out, "nsfw_content_detected", None) or [False] * len(seeds)
            for i, s in enumerate(seeds):
                res.append({"image": out.images[i], "latent": None, "nsfw": bool(flags[i]), "seed": s})
        self._touch(prof)
        return res

    def decode_full(self, key, prof, draft):
        if draft.get("latent") is None:
            return draft["image"]
        p = self.image_pipes(key, prof)
        self._activate(p, "t2i", prof)
        img = self._decode(p["t2i"].vae, draft["latent"], p["t2i"])[0]
        self._touch(prof)
        return img

    def i2i(self, key, prof, prompt, image, seed, steps, strength):
        torch = _torch()
        p = self.image_pipes(key, prof)
        spec, pipe = p["spec"], p["i2i"]
        self._activate(p, "i2i", prof)
        kw = self._embeds(key, p["t2i"], spec, prompt)
        extra = {"width": image.width, "height": image.height} if spec["family"] == "flux" else {}
        with _infer():
            out = pipe(**kw, image=image, strength=strength, num_inference_steps=steps,
                       guidance_scale=spec["guidance"], generator=torch.Generator("cpu").manual_seed(int(seed)),
                       **extra, **self._step_cb("refine", steps))
        flags = getattr(out, "nsfw_content_detected", None) or [False]
        self._touch(prof)
        return out.images[0], bool(flags[0])


_ENGINE = [None]


def get_engine():
    """The shared engine: a VRAM-guarded proxy to the generation worker process (nova/genclient.py), or the in-process
    Engine when the `worker` setting is 'inprocess'. Switching the setting takes effect after the next /create unload."""
    if _ENGINE[0] is None:
        from nova import genclient
        try:
            prof = current_profile()
        except Exception:
            prof = {}
        _ENGINE[0] = genclient.make_engine(prof)
    return _ENGINE[0]


def _free_llm(prof):
    """Ask Ollama to drop the chat model from VRAM before a GPU generation (an 8B chat model plus SDXL don't both fit
    in 10 GB). It reloads by itself on the next chat message."""
    if prof.get("device") == "cpu" or not prof.get("free_llm_vram", True):
        return
    try:
        from nova import llm
        cfg = config.Config()
        client = llm.LLM(cfg)
        for m in {cfg.get("model"), cfg.get("lite_model")}:
            try:
                client.unload(m)
            except Exception:
                pass
    except Exception:
        pass


def current_profile():
    return hwprofile.get_profile()


# ------------------------------------------------------------------ /image : Draft-then-Refine
IMAGE_FLAGS = {"size": parse_size, "steps": int, "seed": int, "drafts": int, "refine": bool, "model": str,
               "now": bool, "strength": float}


def plan_image(prof, opts):
    """Every number for one /image run, from the profile + the user's flags (pure; unit-tested)."""
    model = opts.get("model") or prof["image_model"]
    if model not in MODELS or MODELS[model]["kind"] != "image":
        raise ValueError(f"unknown picture model '{model}'. Choose: " +
                         ", ".join(k for k, v in MODELS.items() if v["kind"] == "image"))
    spec = MODELS[model]
    refine = opts["refine"] if "refine" in opts else prof["refine"]
    if "size" in opts:
        final = opts["size"]
    else:
        side = prof["refine_size"] if refine else prof["draft_size"]
        final = (side, side)
    if max(final) > prof["max_size"]:
        final = fit_long_side(final, prof["max_size"])
    drafts = max(1, min(int(opts.get("drafts") or prof["drafts"]), 12))
    dsize = fit_long_side(final, min(prof["draft_size"], max(final))) if refine else tuple(final)
    steps = max(1, min(int(opts.get("steps") or spec.get("steps") or prof["draft_steps"]), 50))
    strength = float(opts.get("strength") or prof["refine_strength"])
    rsteps, executed = refine_steps(prof["refine_steps"], strength)
    seed = int(opts["seed"]) if "seed" in opts else random.randint(1, 2 ** 31 - 1)
    return {"model": model, "repo": spec["repo"], "refine": bool(refine), "final_size": tuple(final),
            "draft_size": tuple(dsize), "drafts": drafts, "batch": max(1, min(prof["draft_batch"], drafts)),
            "steps": steps, "refine_steps": rsteps, "refine_executed": executed, "strength": strength,
            "seeds": [seed + i for i in range(drafts)], "seed": seed, "full_decode": prof["backend"] != "cpu"}


def draft_then_refine(prompt, prof, opts, engine=None, folder=None):
    """Generator: progress text, then a result dict as the last item."""
    engine = engine or get_engine()
    plan = plan_image(prof, opts)
    folder = folder or output_root(prof)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    yield (f"Making {plan['drafts']} draft(s) with {plan['model']} at {plan['draft_size'][0]}x{plan['draft_size'][1]}, "
           f"{plan['steps']} step(s) each ({prof['name']} profile, {prof['backend']}).\n")
    _free_llm(prof)
    drafts, paused, t0 = [], None, time.time()
    for i in range(0, plan["drafts"], plan["batch"]):
        if prof.get("polite", True) and not opts.get("now"):
            why = busy_reason()
            if why:
                paused = why
                yield f"Paused before draft {i + 1}: {why}. Add --now to ignore this.\n"
                break
        t1 = time.time()
        drafts += engine.t2i(plan["model"], prof, prompt, plan["seeds"][i:i + plan["batch"]], plan["draft_size"],
                             plan["steps"])
        yield from _engine_notes(engine)
        yield f"Draft {len(drafts)}/{plan['drafts']} ready ({time.time() - t1:.1f} s).\n"
    if not drafts:
        yield {"ok": False, "paused": paused, "plan": plan}
        return
    draft_paths = []
    for d in drafts:
        dp = out_path("draft", prompt, "png", os.path.join(folder, "drafts"), stamp)
        d["image"].save(dp)
        draft_paths.append(dp)
    best, scores = pick_draft(drafts, prompt, prof.get("scorer", "heuristic"))
    if best is None:
        yield "Every draft was blocked by the model's safety checker, so nothing was saved as a final picture.\n"
        yield {"ok": False, "blocked": True, "plan": plan, "drafts": draft_paths}
        return
    _state["last_image"] = {"prompt": prompt, "plan": plan, "drafts": draft_paths,
                            "seeds": [d["seed"] for d in drafts], "folder": folder}
    if len(drafts) > 1:
        yield (f"Picked draft {best + 1}" + (f" (score {scores[best]:.2f})" if best in scores else "") +
               f". Drafts are in `{os.path.join(folder, 'drafts')}`; `/image pick <n>` refines another one.\n")
    yield from _finish_image(prompt, prof, plan, engine, drafts[best], best, folder, stamp, t0)


def _engine_notes(engine):
    """Lines the VRAM guard wants to tell the user (what it stepped down and why)."""
    take = getattr(engine, "take_notes", None)
    for n in (take() if take else ()):
        _state.setdefault("vram_notes", []).append(n.strip())
        yield n


def _finish_image(prompt, prof, plan, engine, chosen, index, folder, stamp, t0):
    from PIL import Image
    nsfw = False
    if plan["refine"]:
        w, h = plan["final_size"]
        up = chosen["image"].resize((w, h), Image.LANCZOS)
        yield f"Refining at {w}x{h}: strength {plan['strength']:.2f}, {plan['refine_executed']} denoising step(s).\n"
        final, nsfw = engine.i2i(plan["model"], prof, prompt, up, chosen["seed"], plan["refine_steps"],
                                 plan["strength"])
        yield from _engine_notes(engine)
    elif plan["full_decode"] and chosen.get("latent") is not None:
        final = engine.decode_full(plan["model"], prof, chosen)  # the winner gets the full-quality VAE decode
    else:
        final = chosen["image"]
    if nsfw:
        yield "The refined picture was blocked by the model's safety checker, so it wasn't saved.\n"
        yield {"ok": False, "blocked": True, "plan": plan}
        return
    path = out_path("image", prompt, "png", folder, stamp)
    final.save(path)
    secs = time.time() - t0
    write_sidecar(path, {"kind": "image", "prompt": prompt, "seed": chosen["seed"], "draft_index": index,
                         "method": "draft-then-refine", "plan": plan, "profile": prof["name"],
                         "backend": prof["backend"], "dtype": prof["dtype"], "offload": prof["offload"],
                         "seconds": round(secs, 2), "versions": _versions(),
                         **({"vram_steps": _state.pop("vram_notes")} if _state.get("vram_notes") else {}),
                         "reproduce": f"/image {prompt} --seed {chosen['seed']} --drafts 1 --size "
                                      f"{plan['final_size'][0]}x{plan['final_size'][1]} --steps {plan['steps']}"
                                      + ("" if plan["refine"] else " --no-refine")})
    yield f"\nSaved `{path}` ({secs:.1f} s in total). Its settings are in the .json next to it.\n"
    yield {"ok": True, "path": path, "plan": plan, "seconds": secs}


def _versions():
    return {m: getattr(sys.modules[m], "__version__", "?") for m in ("torch", "diffusers", "transformers")
            if m in sys.modules}


def _text_only(gen):
    """Progress for the chat: drop the result dicts, show their error text."""
    from nova import genclient, vramwatch
    try:
        for piece in gen:
            if isinstance(piece, dict):
                if piece.get("error"):
                    yield piece["error"]
                continue
            yield piece
    except (genclient.WorkerError, vramwatch.VramError) as e:   # crash, hang, cancel, out of memory: say it, stay up
        _state.pop("vram_notes", None)
        yield "\n" + str(e) + "\n"


def cmd_image(args):
    a = (args or "").strip()
    try:
        if re.fullmatch(r"pick\s+\d+", a):
            return _pick(int(a.split()[1]))
        prompt, opts = parse_args(a, IMAGE_FLAGS)
    except ValueError as e:
        return _r(str(e))
    if not prompt:
        return _r("Usage: `/image <what to draw> [--size 1024] [--drafts 4] [--seed 7] [--no-refine]`")
    why = check_prompt(prompt)
    if why:
        return _r(why)
    prof = current_profile()
    miss = missing_deps("image", prof)
    if miss:
        return _r(deps_message("image", miss))
    try:
        plan_image(prof, opts)
    except ValueError as e:
        return _r(str(e))
    from nova import jobs
    return jobs.submit_run("image", prompt, "/image " + a, lambda: _text_only(draft_then_refine(prompt, prof, opts)),
                           polite=bool(prof.get("polite", True)) and not opts.get("now"))


def _pick(n):
    last = _state.get("last_image")
    if not last or not 1 <= n <= len(last["drafts"]):
        return _r("No such draft. Run `/image <prompt>` first; drafts are numbered from 1.")
    prof = current_profile()
    miss = missing_deps("image", prof)
    if miss:
        return _r(deps_message("image", miss))
    from PIL import Image
    plan = dict(last["plan"], refine=True)
    chosen = {"image": Image.open(last["drafts"][n - 1]).convert("RGB"), "latent": None, "seed": last["seeds"][n - 1]}
    from nova import jobs
    return jobs.submit_run("image", "refine draft %d: %s" % (n, last["prompt"]), "/image pick %d" % n,
                           lambda: _text_only(_finish_image(last["prompt"], prof, plan, get_engine(), chosen, n - 1,
                                                            last["folder"], time.strftime("%Y%m%d-%H%M%S"),
                                                            time.time())),
                           polite=bool(prof.get("polite", True)))


# ------------------------------------------------------------------ /create and /hardware
SETTINGS_SHOWN = ["image_model", "drafts", "draft_size", "draft_steps", "refine", "refine_size", "refine_strength",
                  "dtype", "offload", "vae_tiling", "attention_slicing", "tiny_vae", "video_model", "video_size",
                  "i2v_model", "backend", "output_dir", "idle_unload_minutes", "free_llm_vram", "polite", "scorer", "worker",
                  "worker_hang_seconds", "vram_watch"]


def cmd_create(args):
    a = (args or "").strip()
    sub, _, rest = a.partition(" ")
    sub = sub.lower()
    if sub == "settings":
        return _settings(rest.strip())
    if sub == "unload":
        n = get_engine().unload()
        try:
            from nova import genclient
            if genclient.get_client().alive():
                genclient.shutdown()   # also ends the worker process, which releases the GPU driver context
        except Exception:
            pass
        return _r(f"Freed GPU memory ({n} model(s) unloaded)." if n else "Nothing was loaded.")
    prof = current_profile()
    if sub == "setup":
        plan = setup_plan(prof, hwprofile.detect())
        if rest.strip().lower() != "yes":
            return {"text": _plan_text(plan, prof), "needs_confirm": True, "confirm_cmd": "/create setup yes"}
        return install(plan)
    status = "ready" if not missing_deps("image", prof) else "not set up yet (`/create setup`)"
    return _r(f"## Create\nPictures and video, made on this PC with no credits. Status: **{status}**.\n"
              f"- Profile **{prof['name']}** ({hwprofile.PROFILES[prof['name']]['label']}), backend {prof['backend']}\n"
              f"- Output folder: `{output_root(prof)}`\n"
              "- `/image`, `/makevideo`, `/model3d`, `/create setup`, `/create settings`, `/create unload`, `/hardware`")


def _settings(rest):
    cfg = config.Config()
    s = hwprofile.settings(cfg)
    words = rest.split()
    if not words:
        p = hwprofile.get_profile(cfg)
        over = s.get("overrides") or {}
        rows = [f"| {k} | {p.get(k)!s} | {'yours' if k in over else 'profile'} |" for k in SETTINGS_SHOWN]
        return _r(f"## Create settings - profile **{p['name']}**" + (" (pinned)" if p["pinned"] else " (automatic)") +
                  "\n| Setting | Value | From |\n|---|---|---|\n" + "\n".join(rows) +
                  "\n\n`/create settings set <setting> <value>` - `/create settings profile auto|cpu|low|mid|high` - "
                  "`/create settings reset`")
    head = words[0].lower()
    if head == "reset":
        hwprofile.save_settings({"overrides": {}, "profile": "auto"}, cfg)
        return _r("Create settings are back to the automatic profile for this PC.")
    if head == "profile" and len(words) >= 2:
        name = words[1].lower()
        if name != "auto" and name not in hwprofile.PROFILES:
            return _r("Profiles: auto, " + ", ".join(hwprofile.PROFILE_ORDER))
        hwprofile.save_settings({"profile": name}, cfg)
        return _r(f"Profile set to **{name}**." + (" KaiYou picks it from your hardware." if name == "auto" else ""))
    if head == "set":
        words = words[1:]
    if len(words) < 2:
        return _r("Usage: `/create settings set <setting> <value>`")
    key, value = words[0].lower(), " ".join(words[1:]).strip().strip('"')
    if key in ("image_model", "video_model", "i2v_model") and value not in MODELS:
        return _r("Models: " + ", ".join(MODELS))
    try:
        v = hwprofile.coerce(key, value)
    except ValueError as e:
        return _r(f"Can't set that: {e}")
    over = dict(s.get("overrides") or {})
    over[key] = v
    hwprofile.save_settings({"overrides": over}, cfg)
    return _r(f"Set **{key}** = `{v}`. `/create settings reset` undoes all of your changes.")


def cmd_hardware(args):
    hw = hwprofile.detect(refresh=(args or "").strip().lower() == "refresh")
    msg = hwprofile.check_hardware_change(hw=hw)
    return _r((msg + "\n\n" if msg else "") + hwprofile.report(hw))


def run(name, args=""):
    try:
        if name in ("makevideo", "model3d"):  # these live in their own modules; delegate if installed
            import importlib
            try:
                mod = importlib.import_module("nova." + ("videogen" if name == "makevideo" else "model3d"))
            except ImportError:
                return _r(f"/{name} isn't installed.")
            return mod.run(name, args)
        fn = {"image": cmd_image, "create": cmd_create, "hardware": cmd_hardware}.get(name)
        if fn:
            return fn(args)
    except Exception as e:
        return _r(f"Create error: {type(e).__name__}: {e}")
    return _r(f"Unknown command /{name}")


def startup_check():
    """Call once at start: returns the 'New GPU detected...' message once after a hardware change, else None."""
    with _lock:
        if _state["hw_checked"]:
            return None
        _state["hw_checked"] = True
    try:
        return hwprofile.check_hardware_change()
    except Exception:
        return None


def on_idle(ctx=None):
    """Idle hook: the one-time hardware-change notice, and freeing VRAM if pipelines sat unused too long."""
    msg = startup_check()
    eng = _ENGINE[0]
    if eng is not None and eng.pipes:
        try:
            minutes = hwprofile.get_profile().get("idle_unload_minutes", 10)
            if minutes and time.time() - eng.last_used > minutes * 60:
                eng.unload()
        except Exception:
            pass
    return msg
