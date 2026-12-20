"""Tiny localhost JSON API so other apps (FL Companion) can talk to KaiYou.

Binds 127.0.0.1 only and rejects cross-site browser requests (Origin/Host checks),
so web pages can't drive KaiYou. Headless mode: `python -m kaiyou.server [--port N]`.
"""
import argparse
import json
import logging
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os

log = logging.getLogger("kaiyou")
MAX_BODY = 2 * 1024 * 1024


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows SO_REUSEADDR would allow port hijacking


def make_handler(service, port):
    allowed_hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    class Handler(BaseHTTPRequestHandler):
        server_version = "KaiYou"
        protocol_version = "HTTP/1.0"  # close-delimited: simple streaming

        def log_message(self, *a):  # quiet: no per-request console spam
            pass

        # -- helpers --------------------------------------------------
        def _send(self, code, obj):
            body = json.dumps(obj).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ValueError("request too large")
            raw = self.rfile.read(n) if n else b""
            data = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            if not isinstance(data, dict):
                raise ValueError("JSON object expected")
            return data

        def _allowed(self):
            if self.headers.get("Host", "") not in allowed_hosts:  # DNS-rebinding guard
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin in {"http://" + h for h in allowed_hosts}

        def _route(self, method):
            if not self._allowed():
                return self._send(403, {"error": "forbidden"})
            url = urllib.parse.urlsplit(self.path)
            q = dict(urllib.parse.parse_qsl(url.query))
            try:
                fn = ROUTES.get((method, url.path))
                if fn is None:
                    return self._send(404, {"error": "not found"})
                return fn(self, q)
            except (KeyError, ValueError, TypeError) as e:
                return self._send(400, {"error": str(e).strip("'")})
            except (BrokenPipeError, ConnectionResetError):
                return None
            except Exception as e:
                log.exception("API %s %s failed", method, url.path)
                try:
                    return self._send(500, {"error": str(e)})
                except OSError:
                    return None

        def do_GET(self):
            self._route("GET")

        def do_POST(self):
            self._route("POST")

        # -- endpoints ------------------------------------------------
        def root(self, q):
            self._send(200, {"name": "KaiYou", "api": ["/api/status", "/api/ask", "/api/chat", "/api/commands",
                                                     "/api/items"]})

        def status(self, q):
            self._send(200, service.status())

        def commands(self, q):
            self._send(200, service.commands())

        def items(self, q):
            self._send(200, service.items(q.get("kind", ""), q.get("q", "")))

        def items_add(self, q):
            b = self._body()
            item = service.add_item(b.get("kind", ""), b.get("text", ""))
            self._send(200, {"ok": True, "id": item["id"], "item": item})

        def items_update(self, q):
            b = self._body()
            service.update_item(b["id"], b.get("text"), b.get("done"))
            self._send(200, {"ok": True})

        def items_delete(self, q):
            service.delete_item(self._body()["id"])
            self._send(200, {"ok": True})

        def ask(self, q):
            b = self._body()
            question = str(b.get("question") or "").strip()
            if not question:
                return self._send(400, {"error": "question is required"})
            from .llm import OllamaError
            try:
                answer = service.ask(question, str(b.get("context") or ""), str(b.get("source") or ""))
            except OllamaError as e:
                return self._send(503, {"error": str(e)})
            self._send(200, {"answer": answer})

        def chat(self, q):
            b = self._body()
            events = service.chat(b.get("conv_id"), str(b.get("message") or ""))
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                for ev in events:
                    self.wfile.write((json.dumps(ev) + "\n").encode("utf-8"))
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass  # client went away
            finally:
                events.close()

        def focus(self, q):
            if service.on_focus:
                try:
                    service.on_focus()
                except Exception:
                    log.exception("on_focus failed")
            self._send(200, {"ok": True})

        def shutdown(self, q):
            self._send(200, {"ok": True})
            threading.Thread(target=_quit, args=(service, self.server), daemon=True).start()

    ROUTES = {
        ("GET", "/"): Handler.root,
        ("GET", "/api/status"): Handler.status,
        ("GET", "/api/commands"): Handler.commands,
        ("GET", "/api/items"): Handler.items,
        ("POST", "/api/items/add"): Handler.items_add,
        ("POST", "/api/items/update"): Handler.items_update,
        ("POST", "/api/items/delete"): Handler.items_delete,
        ("POST", "/api/ask"): Handler.ask,
        ("POST", "/api/chat"): Handler.chat,
        ("POST", "/api/focus"): Handler.focus,
        ("POST", "/api/shutdown"): Handler.shutdown,
    }
    return Handler


def _quit(service, server):
    if service.on_quit:  # desktop app: let the GUI close itself (it calls service.shutdown())
        try:
            service.on_quit()
            return
        except Exception:
            log.exception("on_quit failed")
    service.shutdown()
    server.shutdown()


def start_api_server(service, port=None):
    """Start the API in a daemon thread. Returns (server, thread). Raises OSError if the port is busy."""
    port = int(port or service.cfg.get("port"))
    server = _Server(("127.0.0.1", port), make_handler(service, port))
    t = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.5}, name="kaiyou-api", daemon=True)
    t.start()
    return server, t


def main(argv=None):
    import sys
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    ap = argparse.ArgumentParser(description="KaiYou headless API server")
    ap.add_argument("--port", type=int, default=None)
    args = ap.parse_args(argv)
    from .service import KaiYouService
    service = KaiYouService()
    port = args.port or service.cfg.get("port")
    try:
        server, thread = start_api_server(service, port)
    except OSError as e:
        print(f"Port {port} is busy ({e}). Is KaiYou already running?")
        service.shutdown()
        return 1
    print(f"KaiYou API running on http://127.0.0.1:{port}  (Ctrl+C to stop)", flush=True)
    try:
        while thread.is_alive():
            thread.join(0.5)
    except KeyboardInterrupt:
        pass
    service.shutdown()
    server.shutdown()
    server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
