"""Tiny Ollama client (standard library only).

Ollama keeps a model in VRAM for `keep_alive`; we always send the same `num_ctx`
for a model, because a different context size forces Ollama to reload it.
"""
import json
import socket
import threading
import time
import urllib.error
import urllib.request

NOT_RUNNING = "Ollama isn't running — start it or run setup_kaiyou.bat"

# Never route localhost traffic through system/env proxies.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OllamaError(Exception):
    pass


class Cancelled(Exception):
    """Raised inside a stream when stop() was requested."""


class ToolCalls(list):
    """Yielded by chat_stream(tools=...) when the model asks for tools.

    Items are Ollama tool calls: {"function": {"name": str, "arguments": dict}}.
    """


class LLM:
    def __init__(self, cfg):
        self.cfg = cfg
        self._up = (0.0, False)  # (checked_at, result) for is_up() cache
        self._active = set()      # open streaming responses (for cancel)
        self._lock = threading.Lock()

    # -- plumbing -----------------------------------------------------
    @property
    def base(self) -> str:
        return self.cfg.get("ollama_url").rstrip("/")

    def _open(self, path, payload=None, timeout=300):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(self.base + path, data=data,
                                     headers={"Content-Type": "application/json"})
        try:
            return _OPENER.open(req, timeout=timeout)
        except urllib.error.HTTPError as e:
            try:
                detail = json.loads(e.read().decode("utf-8", "replace")).get("error", "")
            except Exception:
                detail = ""
            model = (payload or {}).get("model", "")
            if e.code == 404 and ("not found" in detail or "pull" in detail):
                raise OllamaError(f"Model '{model}' isn't installed — run:  ollama pull {model}") from None
            raise OllamaError(f"Ollama error {e.code}: {detail or e.reason}") from None
        except (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError) as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise OllamaError("Ollama took too long to answer (timeout).") from None
            self._up = (time.time(), False)
            raise OllamaError(NOT_RUNNING) from None

    def _json(self, path, payload=None, timeout=300) -> dict:
        with self._open(path, payload, timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _keep_alive(self):
        """Ollama's API wants a number for bare values ("-1" keeps the model loaded forever, "0" unloads)."""
        value = self.cfg.get("keep_alive")
        text = str(value).strip()
        try:
            return int(text)
        except ValueError:
            return text or "30m"

    def _options(self, extra=None) -> dict:
        opts = {"num_ctx": int(self.cfg.get("num_ctx"))}
        if extra:
            opts.update(extra)
        return opts

    # -- status -------------------------------------------------------
    def is_up(self, max_age=5.0) -> bool:
        checked, ok = self._up
        if time.time() - checked < max_age:
            return ok
        try:
            with self._open("/api/version", timeout=1.5) as r:
                ok = r.status == 200
        except Exception:
            ok = False
        self._up = (time.time(), ok)
        return ok

    def list_models(self) -> list:
        data = self._json("/api/tags", timeout=5)
        return sorted(m.get("name", "") for m in data.get("models", []))

    def has_model(self, name: str) -> bool:
        """True if `name` (with or without ':latest') is installed."""
        try:
            names = self.list_models()
        except OllamaError:
            return False
        return name in names or f"{name}:latest" in names

    # -- generation ---------------------------------------------------
    def chat_stream(self, messages, model=None, options=None, cancel=None, tools=None, think=None, format=None):
        """Yield text pieces as Ollama produces them. `cancel` is a threading.Event.

        With `tools` (Ollama function schemas) a ToolCalls object may also be yielded.
        """
        payload = {
            "model": model or self.cfg.active_model(),
            "messages": messages,
            "stream": True,
            "keep_alive": self._keep_alive(),
            "options": self._options(options),
        }
        if tools:
            payload["tools"] = tools
        if think is not None:  # thinking models (qwen3.5): False skips the reasoning pass
            payload["think"] = bool(think)
        if format:
            payload["format"] = format
        resp = self._open("/api/chat", payload, timeout=600)
        with self._lock:
            self._active.add(resp)
        try:
            completed = False
            for raw in resp:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                line = raw.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if obj.get("error"):
                    raise OllamaError(obj["error"])
                message = obj.get("message") or {}
                piece = message.get("content", "")
                if piece:
                    yield piece
                if tools and message.get("tool_calls"):
                    yield ToolCalls(c for c in message["tool_calls"] if isinstance(c, dict))
                if obj.get("done"):
                    completed = True
                    break
            if not completed:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                raise OllamaError("Ollama stream ended before the answer was complete.")
        except (OSError, ValueError, AttributeError):
            # Socket shut down by cancel(), or connection dropped.
            if cancel is not None and cancel.is_set():
                raise Cancelled() from None
            raise OllamaError("Lost connection to Ollama mid-answer.") from None
        finally:
            with self._lock:
                self._active.discard(resp)
            try:
                resp.close()
            except Exception:
                pass

    def cancel_all(self) -> None:
        """Abort every in-flight stream (unblocks a pending socket read)."""
        with self._lock:
            active = list(self._active)
        for resp in active:
            try:
                sock = resp.fp.raw._sock  # http.client internals; best effort
                sock.shutdown(socket.SHUT_RDWR)
            except Exception:
                pass
            try:
                resp.close()
            except Exception:
                pass

    def chat(self, messages, model=None, format=None, options=None, timeout=600, tools=None):
        """Return the answer text. With `tools`, return the whole message dict
        ({"content", "tool_calls", ...}) so callers can see tool calls."""
        payload = {
            "model": model or self.cfg.active_model(),
            "messages": messages,
            "stream": False,
            "keep_alive": self._keep_alive(),
            "options": self._options(options),
        }
        if format:
            payload["format"] = format
        if tools:
            payload["tools"] = tools
        data = self._json("/api/chat", payload, timeout=timeout)
        if data.get("error"):
            raise OllamaError(data["error"])
        if tools:
            return data.get("message") or {}
        return (data.get("message") or {}).get("content", "")

    def embed(self, texts, model=None) -> list:
        """Embed a list of strings in one request. Returns a list of float lists."""
        if not texts:
            return []
        payload = {
            "model": model or self.cfg.get("embed_model"),
            "input": [t[:6000] for t in texts],
            "keep_alive": self._keep_alive(),
            "truncate": True,
        }
        data = self._json("/api/embed", payload, timeout=180)
        vecs = data.get("embeddings") or []
        if len(vecs) != len(texts):
            raise OllamaError("Ollama returned the wrong number of embeddings")
        return vecs

    def pull(self, name):
        """Download a model; yields Ollama progress dicts ({"status", "completed", "total"})."""
        resp = self._open("/api/pull", {"model": name, "stream": True}, timeout=3600)
        with resp:
            for raw in resp:
                line = raw.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except ValueError:
                    continue
                if obj.get("error"):
                    raise OllamaError(obj["error"])
                yield obj

    def unload(self, model=None) -> None:
        """Free a model's VRAM right now (keep_alive 0)."""
        name = model or self.cfg.active_model()
        if name == self.cfg.get("embed_model"):
            self._json("/api/embed", {"model": name, "input": [], "keep_alive": 0}, timeout=30)
        else:
            self._json("/api/generate", {"model": name, "keep_alive": 0}, timeout=30)
