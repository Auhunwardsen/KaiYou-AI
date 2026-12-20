"""Desktop entry point:  pyw -m kaiyou.app

Single instance: if KaiYou is already running, ask it to show its window and exit.
Otherwise start the core service + localhost API (for FL Companion) and open the window.
"""
import json
import logging
import os
import sys
import urllib.request

log = logging.getLogger("kaiyou")
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _call(port, path, method="GET"):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=b"{}" if method == "POST" else None,
                                 method=method, headers={"Content-Type": "application/json"})
    with _OPENER.open(req, timeout=1.5) as r:
        return json.loads(r.read().decode("utf-8"))


def _message(text):
    """Show an error even under pythonw (no console)."""
    print(text)
    log.error(text)
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(None, text, "KaiYou", 0x10)
        except Exception:
            pass


def main():
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    from .config import Config
    port = Config().get("port")
    try:  # already running? bring it to the front instead of starting twice
        if _call(port, "/api/status").get("name"):
            try:
                _call(port, "/api/focus", "POST")
            except Exception:
                pass
            return 0
    except Exception:
        pass

    from .service import KaiYouService
    from .server import start_api_server
    service = KaiYouService()
    server = None
    try:
        server, _ = start_api_server(service, port)
    except OSError as e:
        log.warning("API server not started (port %s busy: %s) — FL Companion can't connect", port, e)
    try:
        try:
            from .gui import KaiYouWindow
        except ImportError as e:
            if getattr(e, "name", "") in ("kaiyou.gui", "tkinter", "_tkinter"):
                _message("KaiYou's window couldn't start (%s). Reinstall Python with Tcl/Tk, "
                         "or run headless: python -m kaiyou.server" % e)
                return 1
            raise
        win = KaiYouWindow(service)
        if service.on_quit is None and hasattr(win, "close"):
            service.on_quit = win.close
        win.run()
    except Exception as e:
        log.exception("KaiYou window crashed")
        _message(f"KaiYou crashed: {e}\nSee {os.path.join('KaiYou', 'data', 'kaiyou.log')}")
        return 1
    finally:
        service.shutdown()
        if server is not None:
            server.shutdown()
            server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
