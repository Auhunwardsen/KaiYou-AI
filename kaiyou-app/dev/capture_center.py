"""Capture only the dashboard window with synthetic status and an isolated home."""
import os, sys, tempfile, time, tkinter as tk
from pathlib import Path
from PIL import ImageGrab
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kaiyou import dashboard, learn

with tempfile.TemporaryDirectory() as home:
    os.environ["KAIYOU_HOME"] = home
    root = tk.Tk()
    root.withdraw()
    with patch.object(dashboard.LearningDashboard, "refresh"):
        d = dashboard.LearningDashboard(root, None)
    d.win.geometry("1080x760")
    for _ in range(4):
        learn.note("fl", "export", kind="Drums")
        learn.note("skin", "export", style="Spray")
    d._render(dict(status=dict(working_on="Indexing suite guides", model="Local demo", counts={"chunks":140}),
                   sources=[("GPU_VIDEO.md", 50, time.time()), ("ON_DEVICE.md", 90, time.time())],
                   activity=[dict(time=time.time(), source="Studio", text="Example export completed")],
                   web=dict(today_mb=0, cap_mb=100, mbps=0, on=False, share=1,
                            subyous=dict(Music=dict(learned=3,total=8,last=time.time()))),
                   learned=learn.run("learned")["text"],
                   reports=[("Audio", "running", "Checking sample library", 3),
                            ("Build", "done", "Package verification", 24)]), True)
    for tab, name in [(d.center, "Live Command Center"), (d._library, "What I learned")]:
        d.tabs.select(tab)
        for _ in range(12):
            root.update()
            time.sleep(.05)
        shot = ImageGrab.grab(window=d.win.winfo_id())
        assert shot.width > 700 and shot.getbbox()
        shot.save(Path(__file__).resolve().parents[2] / "Screenshots" / ("KaiYou - " + name + ".png"))
    root.destroy()
    learn.close()
