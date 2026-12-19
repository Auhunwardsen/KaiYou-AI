"""Publish a short local status update for /center."""
import argparse
import json
import os
import re
import tempfile
from pathlib import Path


def report(name, state, task):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", name) or Path(name).is_reserved():
        raise ValueError("Use a short worker ID with letters, digits, hyphens or underscores")
    folder = Path(os.environ.get("KAIYOU_HOME") or Path.home() / "KaiYou") / "data" / "workers"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=folder, delete=False) as tmp:
        json.dump(dict(state=state, task=task[:160]), tmp)
    os.replace(tmp.name, folder / (name + ".json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker")
    parser.add_argument("state", choices=["queued", "running", "blocked", "done"])
    parser.add_argument("task")
    args = parser.parse_args()
    report(args.worker, args.state, args.task)
