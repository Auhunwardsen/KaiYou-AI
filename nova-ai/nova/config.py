"""Settings + data folders.

Everything lives in ~/KaiYou (override with the NOVA_HOME env var):
    data/       sqlite db, config.json, nova.log
    uploads/    files imported for analysis
    decompiled/ decompiler output
    exports/    /export markdown dumps
    plugins/    your own slash-command plugins (*.py)
"""
import copy
import json
import os
import threading

DEFAULTS = {
    "name": "KaiYou",
    "personality": (
        "You are friendly, direct and practical. You keep answers short unless asked for depth, "
        "give concrete steps, and admit when you are unsure. The user is a music producer who "
        "makes beats in FL Studio, so music-production examples are welcome when relevant."
    ),
    "ollama_url": "http://127.0.0.1:11434",
    "model": "llama3.1:8b",
    "lite_model": "llama3.2:3b",
    "lite": False,
    "embed_model": "nomic-embed-text",
    "keep_alive": "10m",
    "num_ctx": 8192,
    "watch_folders": [],
    "port": 8765,
    "plugin_index_url": "",
    "code_model": "",            # e.g. qwen2.5-coder:7b - used by /build (falls back to model)
    "disabled_modules": [],      # built-in modules switched off by /tune (saves RAM)
    "web_learning": True,        # background web learning (/webmind), polite + bandwidth-capped
    "web_budget_mb_day": 60,     # daily download cap for web learning
    "web_share_percent": 1.0,    # web learning may use this % of your measured internet speed
    "link_mbps": 100.0,          # your internet speed (updated by /speedtest); 1% of 100 Mbps = 1 Mbps
    "web_topics": [],            # extra topics for the subYous to learn about
    "web_sources": [],           # extra approved HTTPS pages/feeds to keep up to date
    "gui": {},                   # window size / sidebar state (saved by the desktop window)
    "video_encoder": "auto",     # auto | nvidia | amd | intel | cpu  (hwenc.py; auto re-checks the GPU each start)
    "create": {},                # picture/video/3D generation: profile, overrides, hardware fingerprint (hwprofile.py)
}

# Types used to validate partial updates coming from the GUI / API.
_TYPES = {
    "name": str, "personality": str, "ollama_url": str, "model": str, "lite_model": str,
    "lite": bool, "embed_model": str, "keep_alive": str, "num_ctx": int,
    "watch_folders": list, "port": int, "plugin_index_url": str,
    "code_model": str, "disabled_modules": list, "web_learning": bool, "web_budget_mb_day": int,
    "web_share_percent": float, "link_mbps": float, "web_topics": list, "web_sources": list,
    "gui": dict, "create": dict, "video_encoder": str,
}

SUBDIRS = ("data", "uploads", "decompiled", "exports", "plugins")


def home() -> str:
    """Root data folder (read from env each call so tests can redirect it)."""
    return os.environ.get("NOVA_HOME") or os.path.join(os.path.expanduser("~"), "KaiYou")


def path(*parts: str) -> str:
    return os.path.join(home(), *parts)


def ensure_dirs() -> None:
    for sub in SUBDIRS:
        os.makedirs(path(sub), exist_ok=True)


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
                self._apply(saved)
        except FileNotFoundError:
            self.save()
        except (OSError, ValueError):
            pass  # corrupt file: fall back to defaults, rewritten on next save

    # -- access -------------------------------------------------------
    def get(self, key, default=None):
        with self._lock:
            return copy.deepcopy(self._data.get(key, default))

    def __getitem__(self, key):
        return self.get(key)

    def as_dict(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def active_model(self) -> str:
        with self._lock:
            return self._data["lite_model"] if self._data["lite"] else self._data["model"]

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
            if want is str and key not in ("personality", "plugin_index_url") and not value:
                continue  # never blank out a model name / url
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
            os.replace(tmp, self.file)
