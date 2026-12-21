"""Tiny Ollama client (standard library only).

Ollama keeps a model in VRAM for `keep_alive`; we always send the same `num_ctx`
for a model, because a different context size forces Ollama to reload it.
"""
import json
import logging
import socket
import threading
import time
import urllib.error
import urllib.request

NOT_RUNNING = ("Ollama isn't running. Start it (Windows: Start menu; macOS: the Ollama app; "
               "Linux: `ollama serve`), then send your message again.")
NOT_INSTALLED = ("Ollama isn't installed, so KaiYou has no model to chat with yet. Install it from ollama.com, "
                 "then type /setup. Slash commands that don't need a model still work.")

log = logging.getLogger("kaiyou")

# Never route localhost traffic through system/env proxies.
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


class OllamaError(Exception):
    """A short, user-readable problem with the model server. `kind` says which one:
    not_running, model_missing, memory, timeout, cut, server (or "" for anything else)."""

    def __init__(self, message="", kind="", model=""):
        super().__init__(message)
        self.kind = kind
        self.model = model


_MEMORY_HINTS = ("requires more system memory", "out of memory", "unable to allocate", "cudamalloc",
                 "insufficient memory", "not enough memory", "failed to allocate")
_TIMEOUT_HINTS = ("timed out waiting for llama runner", "timeout waiting for", "context deadline exceeded")


def classify(detail: str, model: str = "") -> "OllamaError | None":
    """Turn an Ollama error text into a friendly OllamaError of kind memory or timeout, else None."""
    low = (detail or "").lower()
    if any(h in low for h in _MEMORY_HINTS):
        return OllamaError(f"'{model or 'The model'}' needs more memory than this PC has free right now. "
                           "Close other apps, or use a smaller model (/lite).", "memory", model)
    if any(h in low for h in _TIMEOUT_HINTS):
        return OllamaError("The model took too long to load. Try again in a minute, or use a smaller model (/lite).",
                           "timeout", model)
    return None


def _is_yes(text) -> bool:
    return str(text).strip().lower() in ("y", "yes", "yes please", "ok", "okay", "sure", "go", "do it")


def _clip_middle(text: str, limit: int) -> str:
    """Keep the start and the end of a long text, drop the middle."""
    if len(text) <= limit:
        return text
    cut = max(0, limit - 40)
    head, tail = int(cut * 0.6), cut - int(cut * 0.6)
    return text[:head] + "\n[... middle left out to fit the model's memory ...]\n" + text[len(text) - tail:]


CHARS_PER_TOKEN = 3.0   # conservative (code and non-English text use more tokens per character)


def estimate_tokens(messages, tools=None) -> int:
    n = sum(len(str(m.get("content") or "")) / CHARS_PER_TOKEN + 6 for m in messages)
    if tools:
        n += len(json.dumps(tools)) / CHARS_PER_TOKEN
    return int(n)


def fit_messages(messages, num_ctx, tools=None):
    """Trim a conversation so it fits the context window with room left for the answer.

    Order: drop the oldest earlier messages, then shorten the system prompt, then shorten the longest
    remaining messages (middle cut, so the start and end survive). Returns (messages, trimmed: bool).
    The newest user message and everything after it (tool rounds) are kept as long as possible.
    """
    budget = max(512, int(num_ctx) - max(384, int(num_ctx) // 4))
    msgs = [dict(m) for m in messages]
    if estimate_tokens(msgs, tools) <= budget:
        return messages, False
    last_user = max((i for i, m in enumerate(msgs) if m.get("role") == "user"), default=len(msgs) - 1)
    # 1. drop oldest non-system messages before the newest user message
    i = 0
    while estimate_tokens(msgs, tools) > budget and i < last_user:
        if msgs[i].get("role") != "system":
            del msgs[i]
            last_user -= 1
        else:
            i += 1
    # 2. shorten what is left, biggest first
    for _ in range(40):
        total = estimate_tokens(msgs, tools)
        if total <= budget:
            break
        idx = max(range(len(msgs)), key=lambda k: len(str(msgs[k].get("content") or "")))
        text = str(msgs[idx].get("content") or "")
        over_chars = int((total - budget) * CHARS_PER_TOKEN) + 200
        new_len = max(300, len(text) - over_chars, len(text) // 2 if len(text) > 600 else len(text))
        new_len = min(new_len, len(text) - 1) if len(text) > 300 else len(text)
        if new_len >= len(text):
            break
        msgs[idx]["content"] = _clip_middle(text, new_len)
    return msgs, True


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
        self.stream_timeout = 600  # seconds to wait for Ollama (loading a big model can take minutes)
        self.notices = []          # short notes for the user ("older messages were left out", "used the lite model")
        self._avoid = {}           # model -> (until, fallback): main model recently failed for lack of memory

    def note(self, text):
        with self._lock:
            if text not in self.notices:
                self.notices.append(text)

    def pop_notices(self):
        with self._lock:
            out, self.notices = self.notices, []
        return out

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
                raise OllamaError(f"The model '{model}' isn't installed.", "model_missing", model) from None
            friendly = classify(detail, model)
            if friendly:
                raise friendly from None
            raise OllamaError(f"Ollama error {e.code}: {detail or e.reason}", "server", model) from None
        except (urllib.error.URLError, ConnectionError, socket.timeout, TimeoutError) as e:
            reason = getattr(e, "reason", e)
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise OllamaError("Ollama took too long to answer. The model may still be loading: wait a "
                                  "minute and try again, or use a smaller model (/lite).", "timeout") from None
            self._up = (time.time(), False)
            raise OllamaError(NOT_RUNNING, "not_running") from None

    def _open_cancellable(self, path, payload, timeout, cancel):
        """_open, but a Stop (cancel event) ends the wait even while Ollama is still loading the model."""
        if cancel is None:
            return self._open(path, payload, timeout=timeout)
        box = {}

        def work():
            try:
                box["resp"] = self._open(path, payload, timeout=timeout)
            except BaseException as e:  # handed to the caller below
                box["err"] = e
            if cancel.is_set() and "resp" in box:
                try:
                    box["resp"].close()
                except Exception:
                    pass

        t = threading.Thread(target=work, daemon=True, name="ollama-open")
        t.start()
        while t.is_alive():
            t.join(0.1)
            if cancel.is_set():
                raise Cancelled()
        if "err" in box:
            raise box["err"]
        return box["resp"]

    def _json(self, path, payload=None, timeout=300) -> dict:
        with self._open(path, payload, timeout) as r:
            raw = r.read()
        try:
            return json.loads(raw.decode("utf-8", "replace"))
        except ValueError:
            raise OllamaError("Ollama sent a reply KaiYou couldn't read. Try again.", "server") from None

    def _keep_alive(self):
        """Ollama's API wants a number for bare values ("-1" keeps the model loaded forever, "0" unloads)."""
        value = self.cfg.get("keep_alive")
        text = str(value).strip()
        try:
            return int(text)
        except ValueError:
            return text or "10m"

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

    def loaded_models(self) -> list:
        """Models in memory right now, whichever program loaded them."""
        return [m.get("name", "") for m in self._json("/api/ps", timeout=5).get("models", [])]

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
        Long conversations are trimmed to fit num_ctx. If the main model cannot load for lack of memory,
        the lite model is tried once (and a note is queued for the user, see pop_notices).
        """
        use = self._pick(model)
        yielded = False
        try:
            for piece in self._chat_stream_once(messages, use, options, cancel, tools, think, format):
                yielded = True
                yield piece
            return
        except OllamaError as e:
            fallback = None if yielded else self._memory_fallback(e, use, model)
            if not fallback:
                raise
        yield from self._chat_stream_once(messages, fallback, options, cancel, tools, think, format)

    def _pick(self, model):
        """The model to use now: the asked-for one, else the active one (or the lite one after a memory failure)."""
        if model:
            return model
        main = self.cfg.active_model()
        until, lite = self._avoid.get(main, (0, ""))
        if lite and time.time() < until:
            return lite
        return main

    def _memory_fallback(self, error, used, asked):
        """Name of the lite model to retry with after `error`, or "" when there is no fallback."""
        if getattr(error, "kind", "") != "memory":
            return ""
        lite = str(self.cfg.get("lite_model") or "")
        main = self.cfg.get("model")
        if asked or self.cfg.get("lite") or not lite or lite == used or used != main:
            return ""
        if not self.has_model(lite):
            error.args = (f"{error} The lite model '{lite}' isn't installed either: `/model pull {lite}`.",)
            return ""
        self._avoid[used] = (time.time() + 600, lite)
        self.note(f"'{used}' didn't fit in memory, so this answer comes from the lite model '{lite}'.")
        log.warning("model %s failed for memory; falling back to %s", used, lite)
        return lite

    def _chat_stream_once(self, messages, model, options, cancel, tools, think, format):
        messages, trimmed = fit_messages(messages, int((options or {}).get("num_ctx") or self.cfg.get("num_ctx")), tools)
        if trimmed:
            log.info("chat history trimmed to fit num_ctx")
            self.note("Some earlier messages were left out so the conversation fits the model's memory.")
        payload = {
            "model": model,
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
        resp = self._open_cancellable("/api/chat", payload, self.stream_timeout, cancel)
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
                    obj = json.loads(line.decode("utf-8", "replace") if isinstance(line, bytes) else line)
                except ValueError:
                    continue
                if not isinstance(obj, dict):
                    continue
                if obj.get("error"):
                    raise classify(str(obj["error"]), model) or OllamaError(str(obj["error"]), "server", model)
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
                raise OllamaError("The answer was cut off: Ollama stopped before it finished.", "cut", model)
        except (socket.timeout, TimeoutError):
            if cancel is not None and cancel.is_set():
                raise Cancelled() from None
            raise OllamaError("Ollama stopped answering partway through. The model may be overloaded: try again, "
                              "or use a smaller model (/lite).", "timeout", model) from None
        except (OSError, ValueError, AttributeError):
            # Socket shut down by cancel(), or connection dropped.
            if cancel is not None and cancel.is_set():
                raise Cancelled() from None
            raise OllamaError("The connection to Ollama dropped in the middle of the answer.", "cut", model) from None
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
        asked = model
        model = self._pick(model)
        messages, trimmed = fit_messages(messages, int((options or {}).get("num_ctx") or self.cfg.get("num_ctx")), tools)
        if trimmed:
            self.note("Some earlier messages were left out so the conversation fits the model's memory.")
        payload = {
            "model": model,
            "messages": messages,
            "stream": False,
            "keep_alive": self._keep_alive(),
            "options": self._options(options),
        }
        if format:
            payload["format"] = format
        if tools:
            payload["tools"] = tools
        try:
            data = self._json("/api/chat", payload, timeout=timeout)
            if data.get("error"):
                raise classify(str(data["error"]), model) or OllamaError(str(data["error"]), "server", model)
        except OllamaError as e:
            fallback = self._memory_fallback(e, model, asked)
            if not fallback:
                raise
            payload["model"] = fallback
            data = self._json("/api/chat", payload, timeout=timeout)
            if data.get("error"):
                raise classify(str(data["error"]), fallback) or OllamaError(str(data["error"]), "server", fallback)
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

    def close(self) -> None:
        """Only inspect and unload models when this process owns the server."""
        from . import owned

        first_check = True

        def remaining():
            nonlocal first_check
            loaded = self.loaded_models()
            if first_check:
                first_check = False
                for name in dict.fromkeys((self.cfg.active_model(), self.cfg.get("embed_model"))):
                    if name in loaded or f"{name}:latest" in loaded:
                        self.unload(name)
                if loaded:
                    return self.loaded_models()
            return loaded

        owned.stop_ollama(remaining)
