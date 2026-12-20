"""Windows integration check. Runs in a disposable profile and captures only the sample hub."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import tkinter as tk
from unittest.mock import patch
from PIL import ImageGrab

suite = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(suite / "kaiyou-app"))
scratch = tempfile.TemporaryDirectory()
for key in ("KAIYOU_HOME", "USERPROFILE", "HOME", "LOCALAPPDATA", "APPDATA"):
    os.environ[key] = scratch.name
from kaiyou import dashboard, learn, polite
from kaiyou.hub import Hub
from kaiyou.service import KaiYouService
from kaiyou.guide_index import GuideWorkers
from dev.report import report

root = tk.Tk()
root.withdraw()
errors = []
root.report_callback_exception = lambda t, e, tb: errors.append(str(e))

def pump(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(.02)
    assert not errors, errors

def shot(name):
    pump(.4)
    image = ImageGrab.grab(window=b.win.winfo_id())
    assert image.width >= 800 and image.getbbox()
    image.save(suite / "Screenshots" / ("KaiYou - " + name + ".png"))

svc = KaiYouService(start_workers=False)
jobs = svc.guide_workers = GuideWorkers(suite, svc)
with patch.object(polite, "ok_to_work", return_value=(True,"OK")):
    jobs.limit = 15
    jobs.cycle()
    before = len(learn.events("knowledge"))
    jobs.cycle()
    assert before >= 3 and len(learn.events("knowledge")) == before
    assert svc.store.keyword_search_chunks("NVENC")
    report("Render", "done", "Controller preview exported")
    report("Companion", "done", "MIDI and audio checks passed")
    b = dashboard.LearningDashboard.show(root, svc)
    b.win.geometry("1290x830")
    b.nav.pack_forget()
    h = b.hub = Hub(b, b.outer)
    for _ in range(100):
        pump(.12)
        if getattr(b, 'last_render', 0):
            break
    assert getattr(b, 'last_render', 0), 'Dashboard did not finish loading within 12 seconds'
    shot("Hub")
    h.navigate("library")
    b.query.insert(0, "NVENC")
    b._search()
    pump(.55)
    assert "Local results" in b.result.get("1.0", "end")
    shot("Hub search")
    h.navigate("settings")
    h.fields["Readability"].set("High contrast")
    h.fields["Accent"].set("Mint")
    h.fields["Row spacing"].set("Compact")
    h.save()
    shot("Hub settings")
    h.navigate("project")
    assert h.task_map
    shot("Hub projects")
    cid = h.monitor()
    assert cid and svc.store.get_conv(cid)
    pump(.8)
    assert h.apps["chat"].conv_id == cid
    pump(.8)
    shot("Hub workspace")
    h.navigate("editor")
    pump(.6)
    h.navigate("skins")
    pump(.8)
    h.navigate("fl")
    pump(2)
    assert h.fl.poll() is None, h.fl.returncode
    h.navigate("center")
    b.win.geometry("850x675")
    pump(.5)
    assert h.last_compact
    shot("Hub compact")
    h.close()
    pump(.4)
    assert h.fl.poll() is not None
    b.close()
    root.destroy()
    svc.shutdown()
svc = KaiYouService(start_workers=False)
assert json.loads(svc.store.kv_get("hub_layout"))["Accent"] == "Mint"
assert svc.store.keyword_search_chunks("NVENC")
assert len(learn.events("knowledge")) == before
svc.shutdown()
print("Hub views, searches, saved settings, learning, restart, embedded FL and cleanup passed.")
import logging
logging.shutdown()
scratch.cleanup()

