"""Standalone local Command Center with a small, explicit document collection."""
import os
from pathlib import Path
import shutil
import subprocess
import threading
import tkinter as tk
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from nova import config
from nova.hub import Hub
from nova.guide_index import GuideWorkers
from nova.dashboard import LearningDashboard
from nova.service import NovaService


def _ensure_ollama_server():
    """Best-effort start of the local Ollama server without delaying the Hub UI."""
    try:
        endpoint = urlsplit(config.Config().get("ollama_url"))
        if endpoint.hostname not in {"127.0.0.1", "localhost", "::1"} or endpoint.port != 11434:
            return
    except (TypeError, ValueError):
        return
    try:
        opener = build_opener(ProxyHandler({}))
        with opener.open(f"{endpoint.scheme}://{endpoint.netloc}/api/version", timeout=0.8):
            return
    except Exception:
        pass

    executable = shutil.which("ollama")
    local_app = os.environ.get("LOCALAPPDATA")
    if not executable and local_app:
        installed = Path(local_app) / "Programs" / "Ollama" / "ollama.exe"
        if installed.is_file():
            executable = str(installed)
    if not executable:
        return

    env = os.environ.copy()
    env.setdefault("OLLAMA_FLASH_ATTENTION", "1")
    env.setdefault("OLLAMA_KV_CACHE_TYPE", "q8_0")
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        subprocess.Popen(
            [executable, "serve"], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            cwd=str(Path(executable).parent), env=env, creationflags=flags,
        )
    except OSError:
        # The GUI remains usable and reports the normal Ollama-unavailable message.
        return


def main():
    suite = Path(__file__).resolve().parents[2]
    if not os.environ.get("NOVA_HOME"):
        os.environ["NOVA_HOME"] = str(Path(os.getenv("LOCALAPPDATA") or Path.home()) / "KaiYou" / "Live")
    os.environ.setdefault("KAIYOU_FL_HOME", str(Path(config.home()) / "FL Companion"))
    svc = NovaService(start_workers=False)
    if svc.store.kv_get("hub_initialized") != "yes":
        svc.store.kv_set("hub_initialized", "yes")
    if svc.store.kv_get("web_learning_default_migrated") != "yes":
        # Older Hub builds forced this off even though the app default is on.
        # Restore the requested idle learner once; the user's later on/off choice persists.
        svc.cfg.update({"web_learning": True})
        svc.store.kv_set("web_learning_default_migrated", "yes")
    from nova import webmind, study
    svc.brain.idle_hooks = [lambda: study.refresh_watched(svc), lambda: webmind.on_idle() if config.Config().get("web_learning") else None]
    svc.brain.start()
    jobs = svc.guide_workers = GuideWorkers(suite, svc)
    root = tk.Tk()
    root.withdraw()
    board = LearningDashboard.show(root, svc)
    board.win.title("KaiYou Hub - Live Command Center")
    board.win.minsize(805, 650)
    board.win.geometry(svc.store.kv_get("hub_size", "1300x840"))
    board.nav.pack_forget()
    board.hub = Hub(board, board.outer)
    board.win.bind("<Escape>", lambda e: None)
    status = Path(config.home()) / "data" / "center.status"

    def heartbeat():
        try:
            status.write_text(f"{os.getpid()} {getattr(board, 'last_render', 0)}", encoding="ascii")
        except OSError:
            pass
        root.after(5000, heartbeat)

    def close():
        if board.win.state() == "normal":
            svc.store.kv_set("hub_size", f"{board.win.winfo_width()}x{board.win.winfo_height()}")
        board.hub.close()
        board.close()
        root.destroy()

    board.win.protocol("WM_DELETE_WINDOW", close)

    heartbeat()
    if "--monitor" in __import__("sys").argv:
        def open_monitor():
            board.hub.navigate("project")
            board.hub.monitor()
        root.after(500, open_monitor)
    jobs.thread.start()
    threading.Thread(target=_ensure_ollama_server, name="kaiyou-ollama-start", daemon=True).start()
    try:
        root.mainloop()
    finally:
        jobs.close()
        svc.shutdown()


if __name__ == "__main__":
    main()
