"""A tiny fake Ollama for tests (no GPU, no network)."""
import hashlib
import json
import math
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MODELS = ["qwen3.5:9b", "qwen3.5:4b", "nomic-embed-text:latest"]
DIM = 768
LAST = {}  # last chat request body (tests inspect the system prompt)
PULLED = []  # model names requested through /api/pull
BASE_MODELS = list(MODELS)

# Failure switches for tests (call reset() afterwards). All optional:
#   chat_error:  {model: (http_code, "error text")}   /api/chat answers with an HTTP error for that model
#   stream_error: {model: "error text"}               error line in the stream before any text
#   delay: seconds                                    wait before answering /api/chat (model "loading")
#   cut_after: n                                      close the connection after n pieces, no "done" line
#   empty: True                                       answer with no text at all
#   bad_bytes: True                                   the first piece contains invalid UTF-8
#   reply: str                                        answer with this text instead of the echo
FAIL = {}


def reset():
    FAIL.clear()
    PULLED.clear()
    LAST.clear()
    MODELS[:] = BASE_MODELS


def fake_embed(text):
    """Deterministic bag-of-words hash vector: similar texts -> similar vectors."""
    v = [0.0] * DIM
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in ("search", "query", "document"):
            continue
        h = int(hashlib.md5(w.encode()).hexdigest(), 16)
        v[h % DIM] += 1.0 if (h >> 20) & 1 else -1.0
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/tags":
            return self._json({"models": [{"name": m} for m in MODELS]})
        if self.path == "/api/version":
            return self._json({"version": "0.0-mock"})
        self._json({"error": "not found"}, 404)

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        model = body.get("model", "")
        if self.path in ("/api/chat", "/api/embed", "/api/generate") and model not in MODELS \
                and model + ":latest" not in MODELS:
            return self._json({"error": f'model "{model}" not found, try pulling it first'}, 404)
        if self.path == "/api/embed":
            inp = body.get("input", [])
            inp = [inp] if isinstance(inp, str) else inp
            return self._json({"embeddings": [fake_embed(t) for t in inp]})
        if self.path == "/api/generate":
            return self._json({"done": True})
        if self.path == "/api/pull":
            PULLED.append(model)
            if model not in MODELS:
                MODELS.append(model)
            return self._json({"status": "success"})
        if self.path == "/api/create":
            if model not in MODELS:
                MODELS.append(model)
            return self._json({"status": "success"})
        if self.path == "/api/chat":
            LAST.clear()
            LAST.update(body)
            msgs = body.get("messages", [])
            last = msgs[-1]["content"] if msgs else ""
            if FAIL.get("delay"):
                time.sleep(FAIL["delay"])
            if model in FAIL.get("chat_error", {}):
                code, text = FAIL["chat_error"][model]
                return self._json({"error": text}, code)
            if body.get("format") == "json":
                if "long-term memory" in last:
                    m = re.search(r"USER: (.+)", last)
                    said = m.group(1).strip() if m else "something"
                    ops = [{"op": "add", "kind": "memory", "text": f"User said: {said[:80]}", "importance": 3}]
                    if "idea" in said.lower():
                        ops.append({"op": "add", "kind": "idea", "text": said[:120], "importance": 3})
                    content = json.dumps({"operations": ops})
                elif "insights" in last:
                    content = json.dumps({"insights": ["User often asks about beats"]})
                else:
                    content = "{}"
            else:
                content = FAIL.get("reply") if FAIL.get("reply") is not None else f"Mock answer about: {last[:40]}"
                if FAIL.get("empty"):
                    content = ""
            if not body.get("stream"):
                return self._json({"message": {"role": "assistant", "content": content}, "done": True})
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.end_headers()
            if model in FAIL.get("stream_error", {}):
                self.wfile.write((json.dumps({"error": FAIL["stream_error"][model]}) + "\n").encode())
                return
            sent = 0
            for word in re.findall(r"\S+\s*", content):
                if FAIL.get("bad_bytes") and sent == 0:
                    self.wfile.write(b'{"message": {"content": "caf\xe9 "}, "done": false}\n')
                else:
                    self.wfile.write((json.dumps({"message": {"content": word}, "done": False}) + "\n").encode())
                self.wfile.flush()
                sent += 1
                if FAIL.get("cut_after") is not None and sent >= FAIL["cut_after"]:
                    self.wfile.flush()
                    return  # connection closes with no "done" line
            self.wfile.write((json.dumps({"message": {"content": ""}, "done": True}) + "\n").encode())
            return
        self._json({"error": "not found"}, 404)


class _Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        pass  # clients that press Stop leave broken pipes; that is expected in tests


def start(port=0):
    srv = _Server(("127.0.0.1", port), H)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


if __name__ == "__main__":
    s = start(11434)
    print("mock ollama on", s.server_address)
    threading.Event().wait()
