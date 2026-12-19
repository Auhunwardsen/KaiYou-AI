"""The local team's shared log, dev/LOCAL_WORK.md, so people and other AIs know what got done.

run_assignments.py rewrites it after every task. State, test result, files and commit come from the runner; the
"Manager" and "Second opinion" lines are written by local models and may be wrong. A reviewer records the decision with:

    python dev/work_log.py --review battery-saver "accepted, merged in abc1234"
"""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import worker_status as ws  # noqa: E402

PATH = os.path.join(HERE, "LOCAL_WORK.md")
RECORDS = "assignments.json"
MINE = "my_tasks.json"  # tasks the owner typed into the local monitor
WORDS = {"ready": "Passed its tests", "failed": "Failed, undone", "stopped": "Stopped, undone", "waiting": "Not done yet"}


def tasks():
    """The prepared assignments, then the owner's own tasks."""
    with open(os.path.join(HERE, "assignments.json"), encoding="utf-8") as f:
        return json.load(f)["tasks"] + ws.read(MINE, [])


def add_task(text):
    """Store a task in the owner's words and return its id. It may touch any app or test file; all tests must pass."""
    with ws.locked("records"):
        return _add_task(text)


def _add_task(text):
    mine = ws.read(MINE, [])
    key = time.strftime("my-%Y%m%d-%H%M%S")
    while any(t["id"] == key for t in mine):
        key += "b"
    title = " ".join(text.split())
    mine.append({"id": key, "title": title if len(title) <= 90 else title[:87].rstrip() + "...", "prompt": text.strip(),
                 "files": [], "tests": ["tests"], "minutes": 20})
    ws.write(MINE, mine)
    return key


def cell(text):
    return " ".join(str(text).split()).replace("|", "/")


def when(seconds):
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(seconds)) if seconds else ""


def render(todo, done):
    out = ["# Local team: what got done", "",
           "Written by `dev/run_assignments.py` after every task; do not edit by hand. \"Passed its tests\" is not a review:",
           "nothing here is merged until the Review column says so. Changes wait on the branch `local-model`.", "",
           "| Task | Result | Review |", "|---|---|---|"]
    for t in todo:
        d = done.get(t["id"], {})
        review = d.get("review") or ("Waiting for review" if d.get("state") == "ready" else "")
        out.append(f"| {cell(t['title'])} (`{t['id']}`) | {WORDS.get(d.get('state'), WORDS['waiting'])} | {cell(review)} |")
    titles = {t["id"]: t["title"] for t in todo}
    for key, d in sorted(done.items(), key=lambda kv: -kv[1].get("time", 0)):
        out += ["", f"## {titles.get(key, key)}", "",
                f"- {when(d.get('time'))}, {d.get('seconds', 0)} s, {d.get('helpers', 0)} helpers",
                f"- Result: {WORDS.get(d.get('state'), d.get('state'))}. {cell(d.get('result', ''))}"]
        for name, field in (("Files", "files"), ("Commit", "commit"), ("Diff", "diff"), ("Review", "review")):
            value = d.get(field)
            if value:
                value = ", ".join(value) if isinstance(value, list) else value
                out.append(f"- {name}: {'dev/.worker/' if field == 'diff' else ''}{cell(value)}")
        if d.get("opinion"):
            out.append(f"- Second opinion (larger local model, not checked): {cell(d['opinion'])}")
        if d.get("note"):
            out.append(f"- Manager (local model, not checked): {cell(d['note'])}")
        for old in d.get("earlier", []):
            out.append(f"- Earlier try, {when(old.get('time'))}: {old.get('state')}. {cell(old.get('result', ''))}")
    return "\n".join(out) + "\n"


def save(done, path=None):
    ws.write(RECORDS, done)
    path = path or PATH
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(render(tasks(), done))
    os.replace(path + ".tmp", path)


def add(key, record, path=None):
    """Store the newest result of a task and keep the older ones as one line each."""
    with ws.locked("records"):
        done = ws.read(RECORDS, {})
        old = done.get(key)
        if old:
            record["earlier"] = [{k: old.get(k) for k in ("time", "state", "result")}] + old.get("earlier", [])[:4]
        done[key] = record
        save(done, path)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--review", nargs=2, metavar=("TASK", "DECISION"))
    args = p.parse_args()
    with ws.locked("records"):
        done = ws.read(RECORDS, {})
        if args.review:
            if args.review[0] not in done:
                sys.exit("No result for that task yet")
            done[args.review[0]]["review"] = args.review[1]
        save(done)
    print(PATH)


if __name__ == "__main__":
    main()
