"""Read optional worker reports. No network, commands or task execution."""
import heapq
import json
import os
import stat
import time
from pathlib import Path

from kaiyou import config


def reports():
    rows = []
    folder = Path(config.home()) / "data" / "workers"
    for path in heapq.nsmallest(100, folder.glob("*.json")):
        # Never pass unpaired surrogates or NULs to Tk.
        name = path.stem.encode("utf-8", "replace").decode("utf-8")
        try:
            # A named pipe can block a refresh indefinitely. Ignore links too.
            if not stat.S_ISREG(path.lstat().st_mode):
                raise ValueError()
            with path.open("rb") as stream:
                raw = stream.read(8193)
                # Use the opened file's timestamp even if a writer replaces the path.
                modified = os.fstat(stream.fileno()).st_mtime
            if len(raw) > 8192:
                raise ValueError()
            item = json.loads(raw.decode("utf-8-sig"))
            state = item["state"]
            if state not in ("running", "done", "blocked", "queued"):
                raise ValueError()
            age = max(0, int(time.time() - modified))
            if state == "running" and age >= 120:
                state = "stale"
            task = " ".join(item["task"].split())[:160]
            if not task or "\x00" in task:
                raise ValueError()
            task.encode("utf-8")
            rows.append((name, state, task, age))
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
            rows.append((name, "invalid", "Check worker report", None))
    return rows
