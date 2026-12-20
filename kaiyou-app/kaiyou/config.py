"""Settings + data folders.

Everything lives in ~/KaiYou (override with the KAIYOU_HOME env var):
    data/       sqlite db, config.json, kaiyou.log
    uploads/    files imported for analysis
    decompiled/ decompiler output
    exports/    /export markdown dumps
    plugins/    your own slash-command plugins (*.py)
"""
import copy
import json
import os
import threading
import time

DEFAULTS = {
    "name": "KaiYou",
    "personality": (
        "You are friendly, direct and practical. You keep answers short unless asked for depth, "
        "give concrete steps, and admit when you are unsure."
    ),
    # About the user: set on first run (/setup) and editable in settings. All optional.
    "user_name": "",
    "user_interests": "",            # free text, e.g. "photography, Python, cooking"
    "tone": "",                      # e.g. "short and direct", "friendly and detailed"
    "setup_done": False,             # True after first-run setup was finished or skipped
    "ollama_url": "http://127.0.0.1:11434",
    "model": "qwen3.5:9b",           # tool-calling model; /model setup sizes it to the VRAM
    "lite_model": "qwen3.5:4b",
    "lite": False,
    "embed_model": "nomic-embed-text",
    "keep_alive": "10m",             # gaming first: VRAM is free soon after use, and at once for games / FL Studio
    "num_ctx": 8192,                 # /model setup raises it to fit the GPU; same value on every request, so Ollama never reloads the model
    "watch_folders": [],
    "port": 8765,
    "plugin_index_url": "",
    "code_model": "",            # e.g. qwen2.5-coder:7b - used by /build (falls back to model)
    "disabled_modules": [],      # built-in modules switched off by /tune (saves RAM)
    "web_learning": False,        # background web learning (/webmind), polite + bandwidth-capped
    "learn_after_close": False,  # keep one small learner with a tray icon after the Hub closes (learner.py, Windows)
    "web_budget_mb_day": 60,     # daily download cap for web learning
    "web_share_percent": 1.0,    # web learning may use this % of your measured internet speed
    "link_mbps": 100.0,          # your internet speed (updated by /speedtest); 1% of 100 Mbps = 1 Mbps
    "web_topics": [],            # extra topics for the subYous to learn about
    "web_sources": [],           # extra approved HTTPS pages/feeds to keep up to date
    "gui": {},                   # window size / sidebar state (saved by the desktop window)
    "video_encoder": "auto",     # auto | nvidia | amd | intel | cpu  (hwenc.py; auto re-checks the GPU each start)
    "create": {},                # picture/video/3D generation: profile, overrides, hardware fingerprint (hwprofile.py)
    "agent_tools": True,         # let tool-capable models call KaiYou's read-only tools while answering (agent_tools.py)
    "inner_prompt_self": True,   # KaiYou keeps the "Self notes" part of data/inner_prompt.md up to date (inner_prompt.py)
    "polite_unload": True,       # free the chat model's VRAM when a game or FL Studio runs while KaiYou is idle
    "self_repair": True,         # when idle, fix/improve KaiYou's own code in a testing version (applied only on "yes")
    "self_build_ideas": True,    # also try one improvement for the command that fails or is slowest most often
    "update_source": "",         # GitHub owner/repo for app updates of ZIP installs ("" = the official KaiYou repo)
    "update_check": True,        # check once a day (when idle) whether an app update exists; never installs by itself
    "cache_max_mb": 2048,        # size cap of the render/preview disk cache (diskcache.py; 0 = cache off)
    "memory_max_mb": 2048,       # soft size cap for the memory database (0 = none); oldest reference files go first
}

# Types used to validate partial updates coming from the GUI / API.
_TYPES = {
    "name": str, "personality": str, "user_name": str, "user_interests": str, "tone": str, "setup_done": bool, "ollama_url": str, "model": str, "lite_model": str,
    "lite": bool, "embed_model": str, "keep_alive": str, "num_ctx": int,
    "watch_folders": list, "port": int, "plugin_index_url": str,
    "code_model": str, "disabled_modules": list, "web_learning": bool, "learn_after_close": bool, "web_budget_mb_day": int,
    "web_share_percent": float, "link_mbps": float, "web_topics": list, "web_sources": list,
    "gui": dict, "create": dict, "video_encoder": str,
    "agent_tools": bool, "inner_prompt_self": bool, "polite_unload": bool,
    "self_repair": bool, "self_build_ideas": bool,
    "memory_max_mb": int, "cache_max_mb": int, "update_source": str, "update_check": bool,
}

# The personality text older versions shipped; it named one user's hobby. Replaced on load (see Config._migrate).
_OLD_PERSONALITY = (
    "You are friendly, direct and practical. You keep answers short unless asked for depth, "
    "give concrete steps, and admit when you are unsure. The user is a music producer who "
    "makes beats in FL Studio, so music-production examples are welcome when relevant."
)

SUBDIRS = ("data", "uploads", "decompiled", "exports", "plugins")


def home() -> str:
    """Root data folder (read from env each call so tests can redirect it)."""
    return os.environ.get("KAIYOU_HOME") or os.path.join(os.path.expanduser("~"), "KaiYou")


def path(*parts: str) -> str:
    return os.path.join(home(), *parts)


def ensure_dirs() -> None:
    for sub in SUBDIRS:
        os.makedirs(path(sub), exist_ok=True)


def current_module(name):
    """Module name as used now. Settings saved by 1.5.1 or older say "nova.music" for "kaiyou.music"."""
    return "kaiyou" + name[4:] if isinstance(name, str) and name.startswith("nova.") else name


class Config:
    """Thread-safe settings backed by ~/KaiYou/data/config.json."""

    def __init__(self):
        ensure_dirs()
        self._lock = threading.RLock()
        self.file = path("data", "config.json")
        self._data = copy.deepcopy(DEFAULTS)
        try:
            with open(self.file, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                mods = saved.get("disabled_modules")
                if isinstance(mods, list):  # the package was called "nova" up to 1.5.1
                    saved["disabled_modules"] = [current_module(m) for m in mods]
                self._apply(saved)
                self._migrate(saved)
        except FileNotFoundError:
            self.save()
        except (OSError, ValueError):
            pass  # corrupt file: fall back to defaults, rewritten on next save

    # -- access -------------------------------------------------------
    def get(self, key, default=None):
        with self._lock:
            if key == "personality" and key in self._data:
                return self._personality()
            return copy.deepcopy(self._data.get(key, default))

    def _personality(self) -> str:
        """The personality text plus one sentence built from the user's profile (name, interests, tone)."""
        d = self._data
        extra = []
        if d.get("user_name"):
            extra.append(f"The user's name is {d['user_name']}.")
        if d.get("user_interests"):
            extra.append(f"They are interested in: {d['user_interests']}. Examples from those areas are welcome "
                         "when relevant, but never force them.")
        if d.get("tone"):
            extra.append(f"Preferred tone: {d['tone']}.")
        return " ".join([d["personality"].strip()] + extra) if extra else d["personality"]

    def __getitem__(self, key):
        return self.get(key)

    def as_dict(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def active_model(self) -> str:
        with self._lock:
            return self._data["lite_model"] if self._data["lite"] else self._data["model"]

    def _migrate(self, saved: dict) -> None:
        """Older config files: drop the owner-specific personality (keeping it as a profile interest) and
        treat an existing install as already set up, so it is never asked the first-run questions."""
        changed = False
        if saved.get("personality") == _OLD_PERSONALITY:
            self._data["personality"] = DEFAULTS["personality"]
            if not self._data.get("user_interests"):
                self._data["user_interests"] = "music production, FL Studio"
            changed = True
        if "setup_done" not in saved:
            self._data["setup_done"] = True
            changed = True
        if changed:
            try:
                self.save()
            except OSError:
                pass

    # -- updates ------------------------------------------------------
    def _apply(self, partial: dict) -> None:
        for key, value in partial.items():
            want = _TYPES.get(key)
            if want is None:
                continue  # ignore unknown keys
            try:
                if want is bool:
                    value = value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
                elif want is int:
                    value = int(value)
                elif want is float:
                    value = float(value)
                elif want is dict:
                    value = dict(value) if isinstance(value, dict) else None
                    if value is None:
                        continue
                elif want is list:
                    if isinstance(value, str):
                        value = [v.strip() for v in value.splitlines() if v.strip()]
                    value = [str(v) for v in value]
                else:
                    value = str(value).strip() if key != "personality" else str(value)
            except (TypeError, ValueError):
                continue
            if key == "num_ctx":
                value = max(1024, min(value, 131072))
            if key == "ollama_url":
                value = value.rstrip("/")
            if want is str and key not in ("personality", "plugin_index_url", "user_name", "user_interests", "tone") and not value:
                continue  # never blank out a model name / url (the user's own profile may be cleared)
            self._data[key] = value

    def update(self, partial: dict) -> dict:
        with self._lock:
            self._apply(partial or {})
            self.save()
            return copy.deepcopy(self._data)

    def set(self, key, value) -> None:
        self.update({key: value})

    def save(self) -> None:
        with self._lock:
            tmp = self.file + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._data, f, indent=2)
            # Windows: a reader, indexer or antivirus can hold config.json for a moment. Retry briefly.
            for attempt in range(20):
                try:
                    os.replace(tmp, self.file)
                    break
                except PermissionError:
                    if attempt == 19:
                        raise
                    time.sleep(0.025 * (attempt + 1))
