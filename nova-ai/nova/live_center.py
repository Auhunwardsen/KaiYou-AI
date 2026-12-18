"""Standalone local Command Center with a small, explicit document collection."""
import os
from pathlib import Path
import tkinter as tk

from nova import config
from nova.hub import Hub
from nova.guide_index import GuideWorkers
from nova.dashboard import LearningDashboard
from nova.service import NovaService


def main():
    suite = Path(__file__).resolve().parents[2]
    if not os.environ.get("NOVA_HOME"):
        os.environ["NOVA_HOME"] = str(Path(os.getenv("LOCALAPPDATA") or Path.home()) / "KaiYou" / "Live")
    os.environ.setdefault("KAIYOU_FL_HOME", str(Path(config.home()) / "FL Companion"))
    svc = NovaService(start_workers=False)
    if svc.store.kv_get("hub_initialized") != "yes":
        svc.cfg.update({"web_learning": False})
        svc.store.kv_set("hub_initialized", "yes")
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
    try:
        root.mainloop()
    finally:
        jobs.close()
        svc.shutdown()


if __name__ == "__main__":
    main()
