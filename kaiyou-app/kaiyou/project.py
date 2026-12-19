"""Shared project progress projection. Only the board CLI writes task data."""
import json
from pathlib import Path

BOARD = Path(__file__).resolve().parents[2] / "project-board" / "progress.json"


def read_tasks(path=BOARD):
    with path.open("rb") as source:
        raw = source.read(8_000_001)
    if len(raw) > 8_000_000:
        raise ValueError("Project board exceeds 8 MB")
    board = json.loads(raw)
    tasks = board["tasks"]
    if board["schema_version"] != 1 or not isinstance(tasks, list) or len(tasks) > 1000:
        raise ValueError("Unsupported project format")
    for item in tasks:
        if not all(isinstance(item.get(k), str) for k in ("id","title","owner","updated","status","detail")):
            raise ValueError("Incomplete project task")
        if item["status"] not in {"queued","running","blocked","done"}:
            raise ValueError("Invalid task status")
    return tasks


def summary(tasks):
    states = [item["status"] for item in tasks]
    return (f"{states.count('done')} of {len(tasks)} complete     /     {states.count('running')} active"
            f"     /     {states.count('blocked')} blocked     /     {states.count('queued')} queued")
