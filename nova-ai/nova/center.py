"""Read optional worker reports. No network, commands or task execution."""
import json
import time
from pathlib import Path

from nova import config


def reports():
    rows = []
    folder = Path(config.home()) / "data" / "workers"
    for path in sorted(folder.glob("*.json"))[:100]:
        try:
            with path.open("rb") as stream:
                item = json.loads(stream.read(8193).decode("utf-8-sig"))
            state = item["state"]
            if state not in ("running", "done", "blocked", "queued"):
                raise ValueError()
            age = max(0, int(time.time() - path.stat().st_mtime))
            if state == "running" and age > 120:
                state = "stale"
            task = " ".join(item["task"].split())[:160]
            rows.append((path.stem, state, task, age))
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            rows.append((path.stem, "invalid", "Check worker report", None))
    return rows
