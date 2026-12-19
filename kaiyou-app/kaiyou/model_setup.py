"""Pick and prepare a local tool-calling model that fits this PC (any GPU vendor or CPU).

The plan follows current practice for local agents on Ollama:
- a tool-calling model sized to the VRAM, with room left for the context window;
- a saved variant ("<base>-agent") whose num_ctx is large enough to read files
  (Ollama defaults to a small context, which makes agents lose instructions);
- the SAME variant name in KaiYou, OpenCode and AnythingLLM, so Ollama keeps one copy
  in VRAM instead of reloading or loading two copies with different settings;
- keep_alive 10m: long enough that agent steps never reload the model, short enough that
  VRAM is free soon after use even when KaiYou is closed (a game should never have to share it).
  KaiYou also frees VRAM at once when a game or audio app (such as FL Studio) starts (see brain._polite_unload).

Nothing is downloaded and no file or setting outside KaiYou changes until the user
types "yes". Changes to Windows settings and new files are journaled for /revert.
"""
import json
import os
import shutil
import sys

from . import config

# (min VRAM GB, base model, num_ctx, lite model). First row that fits wins.
TIERS = [
    (15.0, "qwen3:14b", 32768, "qwen3.5:4b"),
    (9.5, "qwen3.5:9b", 32768, "qwen3.5:4b"),
    (7.0, "qwen3.5:9b", 16384, "qwen3.5:4b"),
    (3.5, "qwen3.5:4b", 16384, "qwen3.5:2b"),
    (0.0, "qwen3.5:2b", 8192, "qwen3.5:0.8b"),
]
# Approximate download sizes in GB (Ollama's default quantization). Shown to the user before anything downloads.
SIZE_GB = {"qwen3:14b": 9.3, "qwen3.5:9b": 6.6, "qwen3.5:4b": 3.4, "qwen3.5:2b": 2.7, "qwen3.5:0.8b": 1.0,
           "nomic-embed-text": 0.3}
SMALL_RAM_GB = 6          # below this, even the 2B model is tight: use the 0.8B one
APPLE_OR_CPU_RAM_GB = 16  # unified memory / CPU-only: use RAM instead of VRAM, conservatively


def variant_name(base):
    return base.replace(":", "-").replace("/", "-") + "-agent"


def recommend(hw=None):
    """{"base","variant","num_ctx","lite","gpu","vram_gb","why"} for this hardware."""
    from . import hwprofile
    if hw is None:
        try:
            hw = hwprofile.detect()
        except Exception:
            hw = {}
    gpu = None
    try:
        gpu = hwprofile.best_gpu(hw)
    except Exception:
        gpu = None
    gpu = gpu or {}
    label = gpu.get("name") or "CPU only"
    vram = float(gpu.get("vram_gb") or 0.0)
    if gpu.get("vendor") == "apple":  # unified memory: a share of system RAM acts as VRAM
        ram = float((hw or {}).get("ram_gb") or 0.0) if isinstance(hw, dict) else 0.0
        vram = ram * 0.6 if ram >= APPLE_OR_CPU_RAM_GB else vram
    elif gpu.get("integrated"):
        vram = 0.0
    for need, base, ctx, lite in TIERS:
        if vram >= need:
            break
    ram_gb = float((hw or {}).get("ram_gb") or 0.0) if isinstance(hw, dict) else 0.0
    if not vram and 0 < ram_gb < SMALL_RAM_GB:
        base, ctx, lite = TIERS[-1][3], 4096, TIERS[-1][3]
    why = (f"{label} with {vram:g} GB VRAM" if vram else f"{label}: no dedicated VRAM, using a small CPU-friendly model")
    return {"base": base, "variant": variant_name(base), "num_ctx": ctx, "lite": lite,
            "gpu": label, "vram_gb": vram, "why": why}


def size_gb(model):
    """Approximate download size of a model in GB, or None when unknown."""
    return SIZE_GB.get(str(model).split(":latest")[0])


def _size_text(model):
    gb = size_gb(model)
    return f"about {gb:g} GB" if gb else "several GB"


def download_text(rec, llm=None):
    """What setup would download, in plain words. Nothing is downloaded by calling this."""
    lines = []
    for name in (rec["base"], "nomic-embed-text"):
        have = False
        if llm is not None:
            try:
                have = llm.has_model(name)
            except Exception:
                have = False
        what = "chat model" if name == rec["base"] else "small model used for search in your notes"
        lines.append(f"- `{name}` ({what}): " + ("already installed" if have else f"{_size_text(name)} download"))
    return "\n".join(lines)


def install(llm, cfg, rec, cancel=None):
    """Download the recommended model if missing, save the context variant and point KaiYou at it.

    Generator of progress text. The caller has already got the user's yes. Never raises for a missing or
    stopped Ollama: it yields a short message instead.
    """
    from .llm import OllamaError
    if not llm.is_up(max_age=0):
        yield INSTALL_HELP if not ollama_installed() else NOT_RUNNING_HELP
        return
    try:
        for name in (rec["base"], "nomic-embed-text"):
            if llm.has_model(name):
                continue
            yield f"Downloading **{name}** ({_size_text(name)}). You can keep using the PC.\n"
            last = -10
            for p in llm.pull(name):
                if cancel is not None and cancel.is_set():
                    yield "\n(Stopped. Run it again to resume where it left off.)"
                    return
                if p.get("total"):
                    pct = int(100 * p.get("completed", 0) / p["total"])
                    if pct >= last + 10:
                        yield f"\n- {p.get('status', '')}: {pct}%"
                        last = pct
            yield "\n"
    except OllamaError as e:
        yield f"\nThe download did not finish: {e}\nNothing was changed. Try again later."
        return
    try:
        create_variant(llm, rec["base"], rec["variant"], rec["num_ctx"])
    except Exception as e:
        yield (f"\nCould not save the {rec['num_ctx'] // 1024}K variant ({e}). KaiYou will use "
               f"`{rec['base']}` and send the context size itself.")
        rec = dict(rec, variant=rec["base"])
    apply(rec, cfg)
    yield f"\nReady: KaiYou now chats with **{rec['variant']}** ({rec['num_ctx'] // 1024}K context)."


def plan_text(rec, cfg):
    return (f"**Local agent model plan** ({rec['why']})\n\n"
            f"- Chat and tools model: `{rec['base']}` saved as `{rec['variant']}` with a "
            f"{rec['num_ctx'] // 1024}K context (now: `{cfg.active_model()}`, {int(cfg.get('num_ctx')) // 1024}K)\n"
            f"- Lite model (for /lite, and as a fallback when memory is short): `{rec['lite']}`\n"
            f"- KaiYou, OpenCode and AnythingLLM should all use `{rec['variant']}` so only one copy sits in VRAM.\n"
            f"- Keep-alive 10 minutes: the model stays loaded while you work and leaves VRAM soon after; KaiYou "
            f"frees it at once when a game or audio app starts.\n\n"
            "`/model setup yes` downloads the model (several GB) and applies this. "
            "`/model keepalive yes` also sets OLLAMA_KEEP_ALIVE=10m for other apps (revertible). "
            "`/model opencode yes` writes an OpenCode config for the same model (revertible).")


def create_variant(llm, base, variant, num_ctx):
    """Save `variant` = `base` with a larger num_ctx (Ollama /api/create)."""
    payload = {"model": variant, "from": base, "parameters": {"num_ctx": int(num_ctx)}, "stream": False}
    data = llm._json("/api/create", payload, timeout=600)
    if isinstance(data, dict) and data.get("error"):
        from .llm import OllamaError
        raise OllamaError(data["error"])
    return True


def apply(rec, cfg):
    """Point KaiYou at the variant (one shared model, one context size: no reloads)."""
    cfg.update({"model": rec["variant"], "lite_model": rec["lite"], "num_ctx": rec["num_ctx"], "lite": False,
                "keep_alive": "10m", "agent_tools": True})


# ------------------------------------------------------------------ outside-KaiYou changes (journaled)
def set_keep_alive_env(value="10m"):
    """Set the per-user OLLAMA_KEEP_ALIVE variable on Windows; journaled for /revert."""
    if sys.platform != "win32":
        return "Set `export OLLAMA_KEEP_ALIVE=10m` in your shell profile (KaiYou already sends keep_alive itself)."
    import winreg
    from . import journal
    key_path = "Environment"
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as k:
        try:
            old, _ = winreg.QueryValueEx(k, "OLLAMA_KEEP_ALIVE")
        except OSError:
            old = None
        if old == value:
            return f"OLLAMA_KEEP_ALIVE is already `{value}`."
        winreg.SetValueEx(k, "OLLAMA_KEEP_ALIVE", 0, winreg.REG_SZ, value)
    journal.record("setting", f"OLLAMA_KEEP_ALIVE {old!r} -> {value!r} (user environment)",
                   {"type": "registry", "hive": "HKCU", "path": key_path, "name": "OLLAMA_KEEP_ALIVE",
                    "old": old, "regtype": winreg.REG_SZ})
    return (f"Set OLLAMA_KEEP_ALIVE to `{value}` for your Windows account. Restart Ollama (tray icon, Quit, "
            "then reopen) so it applies. `/revert` undoes it.")


def opencode_config(rec, cfg):
    return {
        "$schema": "https://opencode.ai/config.json",
        "provider": {"ollama": {
            "npm": "@ai-sdk/openai-compatible",
            "name": "Ollama (local)",
            "options": {"baseURL": cfg.get("ollama_url").rstrip("/") + "/v1"},
            "models": {rec["variant"]: {"name": f"{rec['base']} agent ({rec['num_ctx'] // 1024}K)", "tools": True}},
        }},
        "model": f"ollama/{rec['variant']}",
    }


def write_opencode_config(rec, cfg, home=None):
    """Create ~/.config/opencode/opencode.json, or a side file if one exists. Journaled for /revert."""
    from . import journal
    folder = os.path.join(home or os.path.expanduser("~"), ".config", "opencode")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, "opencode.json")
    note = ""
    if os.path.exists(target):
        target = os.path.join(folder, "opencode.kaiyou.json")
        note = " Your existing opencode.json was left alone; copy the provider block from this file into it."
        if os.path.exists(target):
            return f"`{target}` already exists. Delete or rename it first."
    with open(target, "w", encoding="utf-8") as f:
        json.dump(opencode_config(rec, cfg), f, indent=2)
    quarantine = config.path("quarantine", "opencode", os.path.basename(target))
    journal.record("file", f"Created {target}",
                   {"type": "moves", "pairs": [[target, quarantine]]})
    return f"Wrote `{target}`.{note} `/revert` moves it to KaiYou's quarantine folder."


def ollama_installed():
    if shutil.which("ollama"):
        return True
    local = os.environ.get("LOCALAPPDATA", "")
    return bool(local) and os.path.exists(os.path.join(local, "Programs", "Ollama", "ollama.exe"))


NOT_RUNNING_HELP = ("Ollama is installed but not running. Start it (Start menu on Windows, the Ollama app on "
                    "macOS, or `ollama serve` on Linux), then try again.")
INSTALL_HELP = ("Ollama is not installed. Install it from ollama.com (installer for Windows, macOS or "
                "Linux), then run `/model setup` again. KaiYou never installs it for you.")
