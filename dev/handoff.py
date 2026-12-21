"""The live handoff, dev/LIVE_HANDOFF.md: what the next AI or person needs to carry on when another one runs out.

    python dev/handoff.py                          rebuild it now
    python dev/handoff.py --note "Claude: ..."     leave a note for whoever continues (the last 10 are kept)

Built from Git, Claude's log on this PC, the task ledger and the local team's results, so it cannot drift from them.
The local monitor rebuilds it every two minutes and the local team after every task. Only the "Manager" paragraph is
written by a local model. Stays on this PC: it can quote what the owner typed.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import claude_log  # noqa: E402
import work_log  # noqa: E402
import worker_status as ws  # noqa: E402

ROOT = os.path.dirname(HERE)
PATH = os.path.join(HERE, "LIVE_HANDOFF.md")
NOTES, SUMMARY = "notes.json", "manager.json"
SMALL_WORK = ("Speed and lighter impact", "Shared code", "Lighter impact while gaming")  # TODO sections fit for the team


def short(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def git(tree, *args):
    try:
        done = subprocess.run(["git", "-C", tree, *args], capture_output=True, text=True, encoding="utf-8", timeout=20,
                              creationflags=0x08000000 if sys.platform == "win32" else 0)
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.rstrip() if done.returncode == 0 else ""


def tree_lines(name, tree):
    head = git(tree, "log", "-1", "--format=%h %s")
    if not head:
        return [f"- {name}: not found"]
    files = [x[3:].strip('"') for x in git(tree, "status", "--porcelain").splitlines()]
    branch = git(tree, "branch", "--show-current") or "detached HEAD"
    upstream = git(tree, "rev-parse", "--abbrev-ref", "@{upstream}")
    comparison = "No upstream configured"
    if upstream:
        counts = git(tree, "rev-list", "--left-right", "--count", f"HEAD...{upstream}").split()
        comparison = (f"{counts[0]} ahead, {counts[1]} behind `{upstream}` at last fetch"
                      if len(counts) == 2 else f"Comparison unavailable for `{upstream}`")
    out = [f"- {name} on `{branch}` — {head}. {comparison}"]
    if files:
        out.append(f"  - {len(files)} files not committed: {', '.join(files[:15])}{' ...' if len(files) > 15 else ''}")
    return out


def claude_lines(base=None, now=None):
    path = claude_log.newest_log(base)
    if not path:
        return ["- No Claude session found on this PC"]
    s = claude_log.Session(path)
    s.read()
    state, doing = s.status(now)[:2]
    out = [f"- Claude: {state}. {short(doing, 160)}"]
    if s.asked:
        out.append("- The owner's last messages to Claude, newest first:")
        out += [f"  - {work_log.when(when)}: {short(text, 400)}" for when, text in reversed(s.asked)]
    if s.said:
        out.append(f"- Claude's last words: {short(s.said, 500)}")
    if s.files:
        out.append(f"- Files it changed for that request: {', '.join(s.files[-15:])}")
    return out


def small_todo(path=None):
    """Open TODO items the local team may pick up by itself, as full text."""
    with open(path or os.path.join(ROOT, "TODO.md"), encoding="utf-8") as f:
        text = f.read()
    items = []
    for section in re.split(r"^## ", text, flags=re.M)[1:]:
        if section.startswith(SMALL_WORK):
            items += [" ".join(x.split()) for x in re.findall(r"^- \[ \] (.*?)(?=^- \[|^#|^$|\Z)", section, flags=re.M | re.S)]
    return items


def next_lines(todo, done):
    out = []
    try:
        with open(os.path.join(HERE, "task_ledger.json"), encoding="utf-8") as f:
            ledger = json.load(f)
        job = next((t for t in ledger["tasks"] if t["task_id"] == ledger.get("resume_task")), None)
        if job:
            out.append(f"- Main plan: {job['task_id']}, {job['objective']} (Claude or another strong AI, not the local team)")
    except (OSError, ValueError, KeyError):
        pass
    waiting = [t["id"] for t in todo if done.get(t["id"], {}).get("state") == "ready" and not done[t["id"]].get("review")]
    if waiting:
        out.append(f"- Review on branch `local-model`: {', '.join(waiting)}")
    open_ = [t["id"] for t in todo if done.get(t["id"], {}).get("state") != "ready"]
    if open_:
        out.append(f"- Local team still has: {', '.join(open_)}")
    return out + ["- Backlog: `TODO.md`"]


def render(base=None):
    todo, done, run = work_log.tasks(), ws.read(work_log.RECORDS, {}), ws.current()
    team = f"working on \"{run['task']}\", {run.get('step', '')}" if run.get("state") == "running" else "not working"
    out = ["# Live handoff", "", f"Updated {time.strftime('%Y-%m-%d %H:%M')} by `dev/handoff.py`. Do not edit by hand. "
           "Read `AGENTS.md` for the rules first.", "", "## Who is doing what", ""] + claude_lines(base)
    out += [f"- Local team: {team}", "", "## State of the code", ""]
    out += tree_lines("Current checkout", ROOT)
    for folder in ("KaiYou-AI", "KaiYou-stability-work", "KaiYou-AI-local"):
        sibling = os.path.join(os.path.dirname(ROOT), folder)
        if os.path.exists(os.path.join(sibling, ".git")) and not os.path.samefile(ROOT, sibling):
            out += tree_lines(folder, sibling)
    out += ["", "## Next", ""] + next_lines(todo, done)
    notes = ws.read(NOTES, [])
    if notes:
        out += ["", "## Notes from whoever worked last", ""]
        out += [f"- {work_log.when(n.get('time'))}: {short(n.get('text', ''), 600)}" for n in notes]
    said = ws.read(SUMMARY, {})
    if said.get("text"):
        out += ["", "## Manager (local model, not checked)", "", f"{work_log.when(said.get('time'))}: {short(said['text'], 900)}"]
    return "\n".join(out + ["", "Details of every local task: `dev/LOCAL_WORK.md`."]) + "\n"


def save(path=None, base=None):
    path = path or PATH
    os.makedirs(ws.FOLDER, exist_ok=True)
    temp = os.path.join(ws.FOLDER, f"handoff.{os.getpid()}.tmp")  # the monitor and the team may both write
    with open(temp, "w", encoding="utf-8", newline="\n") as f:
        f.write(render(base))
    os.replace(temp, path)


def note(text):
    with ws.locked("notes"):
        ws.write(NOTES, ([{"time": time.time(), "text": text}] + ws.read(NOTES, []))[:10])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--note")
    given = p.parse_args()
    if given.note:
        note(given.note)
    save()
    print(PATH)
