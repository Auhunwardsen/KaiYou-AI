"""Standalone local Command Center with a small, explicit document collection."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener

from kaiyou import config, winplace
from kaiyou.hub import Hub
from kaiyou.guide_index import GuideWorkers
from kaiyou.dashboard import LearningDashboard
from kaiyou.service import KaiYouService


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


def _load_placement(store, default, monitors, minimum):
    try:
        saved = json.loads(store.kv_get("hub_window", "{}"))
    except (TypeError, ValueError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    geometry = saved.get("geometry")
    if not isinstance(geometry, str) or not winplace.parse_geometry(geometry):
        geometry = store.kv_get("hub_size", default)
    if not isinstance(geometry, str) or not winplace.parse_geometry(geometry):
        geometry = default
    return winplace.clamp_geometry(geometry, monitors, minimum), saved.get("maximized") is True


def _maximized(win):
    if win.state() == "zoomed":
        return True
    try:
        return bool(win.attributes("-zoomed"))
    except tk.TclError:
        return False


def _maximize(win):
    try:
        win.state("zoomed")
    except tk.TclError:
        try:
            win.attributes("-zoomed", True)
        except tk.TclError:
            pass


def _area_at(monitors, x, y):
    return next((area for area in monitors if area[0] <= x < area[0] + area[2]
                 and area[1] <= y < area[1] + area[3]), None)


class _HubPlacement:
    def __init__(self, board):
        self.win, self.store = board.win, board.svc.store
        default = winplace.format_geometry(board.px(1300), board.px(840))
        minimum = board.px(805), board.px(650)
        monitors = winplace.monitor_work_areas(self.win)
        self.geometry, self.maximized = _load_placement(self.store, default, monitors, minimum)
        self.maximized_center = None
        if monitors:
            minimum = min(minimum[0], max(m[2] for m in monitors)), min(minimum[1], max(m[3] for m in monitors))
        self.win.minsize(*minimum)
        self.win.geometry(self.geometry)
        self.win.update_idletasks()
        if self.maximized:
            _maximize(self.win)
        self.win.bind("<Configure>", self.capture, add="+")

    def capture(self, event=None):
        if event is not None and event.widget is not self.win:
            return
        if self.win.state() not in ("normal", "zoomed"):
            return
        self.maximized = _maximized(self.win)
        width, height, x, y = winplace.parse_geometry(self.win.geometry())
        if x is None or y is None:
            x, y = self.win.winfo_x(), self.win.winfo_y()
        if self.maximized:
            self.maximized_center = (x + width // 2, y + height // 2)
        else:
            self.geometry = winplace.format_geometry(width, height, x, y)
            self.maximized_center = None

    def save(self):
        self.capture()
        geometry = self.geometry
        if self.maximized_center:
            monitors = winplace.monitor_work_areas(self.win)
            target = _area_at(monitors, *self.maximized_center)
            width, height, x, y = winplace.parse_geometry(geometry)
            if target and x is not None and y is not None:
                origin = _area_at(monitors, x + width // 2, y + height // 2)
                if origin != target:
                    offset_x, offset_y = (x - origin[0], y - origin[1]) if origin else (0, 0)
                    geometry = winplace.format_geometry(width, height, target[0] + offset_x, target[1] + offset_y)
                    geometry = winplace.clamp_geometry(geometry, [target], self.win.minsize())
        self.store.kv_set("hub_window", json.dumps({"geometry": geometry, "maximized": self.maximized}))


def main():
    suite = Path(__file__).resolve().parents[2]
    if not os.environ.get("KAIYOU_HOME"):
        os.environ["KAIYOU_HOME"] = str(Path(os.getenv("LOCALAPPDATA") or Path.home()) / "KaiYou" / "Live")
    os.environ.setdefault("KAIYOU_FL_HOME", str(Path(config.home()) / "FL Companion"))
    svc = KaiYouService(start_workers=False)
    if svc.store.kv_get("hub_initialized") != "yes":
        svc.store.kv_set("hub_initialized", "yes")
    from kaiyou import webmind, study, web_index
    svc.brain.idle_hooks = [
        lambda: study.refresh_watched(svc),
        lambda: webmind.on_idle(svc) if config.Config().get("web_learning") else None,
        lambda: web_index.refresh(svc),
    ]
    svc.brain.start()
    jobs = svc.guide_workers = GuideWorkers(suite, svc)
    winplace.dpi_aware()
    root = tk.Tk()
    root.withdraw()
    ttk.Style(root).theme_use("clam")
    board = LearningDashboard.show(root, svc)
    board.win.title("KaiYou Hub - Live Command Center")
    placement = _HubPlacement(board)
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
        placement.save()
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
