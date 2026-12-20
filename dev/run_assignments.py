"""Let OpenCode with a local model work through dev/assignments.json, one task at a time.

    python dev/run_assignments.py ../KaiYou-AI-local            all tasks that are not done yet
    python dev/run_assignments.py ../KaiYou-AI-local --only battery
    python dev/run_assignments.py ../KaiYou-AI-local --list

The folder must be a separate git worktree on the branch `local-model` with opencode.jsonc in it. A task that
passes its tests becomes one commit there for review; anything else is undone and its diff kept in dev/.worker.
The handoff manager
then updates dev/LOCAL_WORK.md and dev/LIVE_HANDOFF.md for other people and AIs. With --take-over it first picks the
next small items from TODO.md. Nothing is pushed or merged. Stops for games and audio apps; run it again to go on.
"""
import argparse
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(os.path.dirname(HERE), "kaiyou-app")]
import handoff  # noqa: E402
import load_guard  # noqa: E402
import local_worker  # noqa: E402
import work_log  # noqa: E402
import worker_status  # noqa: E402
from kaiyou import polite, selfrepair  # noqa: E402

MODEL = "qwen3.5-9b-agent"
REVIEW_MODEL = "qwen3.8:27b"
GUARD = load_guard.Guard()  # owner's limit: 16 helpers for one run, 10 under high load; the handoff manager is extra
TOOL_WORDS = {"read": "Reading", "edit": "Editing", "write": "Writing", "grep": "Searching", "glob": "Searching",
              "subagent": "Starting"}


def opencode():
    """The real program: npm's .cmd wrapper on Windows breaks prompts that have several lines."""
    found = shutil.which("opencode")
    if not found:
        sys.exit("OpenCode is not installed: npm install -g @opencode/cli")
    exe = os.path.join(os.path.dirname(found), "node_modules", "@opencode", "cli", "bin", "opencode.exe")
    return exe if os.path.isfile(exe) else found

TRY_LIMIT = 6  # helpers in one try: a lead that needs more is going in circles
ENOUGH = ("took too long", "used too many helpers")  # ends a try, not the run: what was written is still tested


def limit_text():
    return f"reached the limit of {GUARD.limit} helpers" + (f" ({GUARD.why})" if GUARD.why else "")


def may_change(task, name):
    """The listed files, or any app or test module when the task lists none. Never the owner's engines."""
    return name in task["files"] if task["files"] else bool(re.fullmatch(r"kaiyou-app/(kaiyou|tests)/\w+\.py", name))


def git(tree, *args):
    return subprocess.run(["git", "-C", tree, *args], capture_output=True, text=True, encoding="utf-8", check=True,
                          creationflags=selfrepair.NO_WINDOW).stdout


def changed(tree):
    return [line[3:].strip('"') for line in git(tree, "status", "--porcelain", "-uall").splitlines()]


def removed_test_lines(text):
    """Lines a diff takes out of test files: a model must not weaken a test to make it pass."""
    out, in_tests = [], False
    for line in text.splitlines():
        if line.startswith("diff --git"):
            in_tests = " b/kaiyou-app/tests/" in line
        elif in_tests and line.startswith("-") and not line.startswith("---") and line[1:].strip():
            out.append(line[1:])
    return out


def step_words(event):
    """One line of OpenCode's JSON output as plain words, or None."""
    part = event.get("part") or {}
    if event.get("type") != "tool_use" or part.get("tool") not in TOOL_WORDS:
        return None
    state = part.get("state") or {}
    args = state.get("input") or {}
    target = args.get("filePath") or args.get("path") or args.get("pattern") or args.get("agent") or ""
    text = f"{TOOL_WORDS[part['tool']]} {os.path.basename(str(target))}".strip()
    return text, state.get("status") == "error"


def ask(tree, prompt, run, where, minutes, agent="lead", said=None):
    """Run OpenCode once. Returns None, or the reason it was stopped. Counts started helpers in run.helpers;
    the agent's words are added to the list `said`."""
    proc = subprocess.Popen([opencode(), "run", "--standalone", "--agent", agent, "--format", "json", prompt],
                            cwd=tree, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", errors="replace",
                            creationflags=selfrepair.NO_WINDOW | selfrepair.BELOW_NORMAL)
    lines = queue.Queue()
    reader = threading.Thread(target=lambda: [lines.put(x) for x in proc.stdout], daemon=True)
    reader.start()
    end, before = time.time() + minutes * 60, run.helpers
    try:
        while reader.is_alive() or not lines.empty():
            limit = None
            try:
                event = json.loads(lines.get(timeout=2))
                words = step_words(event) if isinstance(event, dict) else None
                if said is not None and isinstance(event, dict) and event.get("type") == "text":
                    said.append(str((event.get("part") or {}).get("text") or ""))
                if words and event["part"]["tool"] == "subagent" and not words[1]:
                    run.helpers += 1
                    limit = limit_text() if run.helpers > GUARD.limit else ENOUGH[1] if run.helpers - before > TRY_LIMIT else None
                if words:
                    run.data["steps"].append({"text": words[0], "state": "failed" if words[1] else "done",
                                              "started": time.time(), "ended": time.time()})
                    run.update(step=f"{where}: {words[0]}", steps=run.data["steps"][-60:])
            except (queue.Empty, ValueError):
                pass
            run.data.update(helpers=run.helpers, limit=GUARD.check(), load=GUARD.why)
            why = run.beat() or polite.user_busy() or limit or ("took too long" if time.time() > end else None)
            if why and proc.poll() is None:
                return why
        return None
    finally:  # also after an error or Ctrl+C: never leave an agent editing files on its own
        if proc.poll() is None:
            selfrepair._kill_tree(proc)


def work(tree, task, run, where):
    """(state, result, diff): ready, failed or stopped."""
    where_to = ", ".join(task["files"]) or "Python files directly in kaiyou-app/kaiyou and kaiyou-app/tests, as few as possible"
    prompt = f"{task['prompt']}\n\nFiles you may change: {where_to}. Change nothing else."
    check = None
    if task.get("check"):
        check = os.path.join(worker_status.FOLDER, "check.py")
        with open(check, "w", encoding="utf-8") as f:
            f.write("\n".join(task["check"]) + "\n")
    result, text = "", ""
    for attempt in (1, 2):
        run.update(**{"try": attempt, "step": f"{where}: Reading the task"})
        why = ask(tree, prompt, run, where, task.get("minutes", 12))
        files = changed(tree)
        git(tree, "add", "-N", ".")
        text = git(tree, "diff")
        if why and why not in ENOUGH:
            return "stopped", why, text
        extra = [f for f in files if not may_change(task, f)]
        if extra:
            return "failed", "changed files outside the task: " + ", ".join(extra), text
        if not task.get("edits_tests") and removed_test_lines(text):
            return "failed", "changed or deleted existing test lines", text
        if not files:
            result, detail = why or "no change was made", ""
        else:
            run.update(step=f"{where}: Testing")
            stage = os.path.join(tree, "kaiyou-app")
            try:
                ok, result, detail = local_worker.run_checks(stage, task["tests"], check, 600,
                                                             lambda: run.beat() or polite.user_busy())
            except selfrepair._Stopped as stop:
                return "stopped", str(stop), text
            finally:
                hidden = os.path.join(stage, "tests", "test_reviewer_check.py")
                if os.path.exists(hidden):
                    os.remove(hidden)
            if ok:
                return "ready", result, text
        prompt = (f"{task['prompt']}\n\nFiles you may change: {where_to}. A first attempt is already in "
                  f"the files but it is not right yet: {result}\n{detail[-1500:]}\nRead the current code and fix it.")
    return "failed", result, text


def review(tree, task, run, text):
    """(the larger model's opinion on a change that passed, why the run must stop or None). It decides nothing."""
    said = []
    run.helpers += 1
    run.update(step="Second opinion")
    why = ask(tree, f"Task: {task['prompt'][:2500]}\n\nDiff:\n{text[:14000]}", run, "Reviewer", 6, "reviewer", said)
    return " ".join(" ".join(said).split())[:1200], None if why == "took too long" else why


def describe(tree, task, run, state, result, text):
    """(the manager's few sentences about a finished task, why the run must stop or None)."""
    said = []
    run.update(step="Writing the work log")
    why = ask(tree, "Write the log entry for this finished task in two or three sentences: what changed and in which "
                    "function, and, if it failed, what went wrong. Do not say it is correct, reviewed or merged.\n\n"
                    f"Task: {task['title']}\nInstructions: {task['prompt'][:1500]}\nOutcome: {work_log.WORDS[state]}. {result}\n"
                    f"Diff:\n{text[:6000] or 'none'}", run, "Manager", 2, "manager", said)
    return " ".join(" ".join(said).split())[:700], None if why == "took too long" else why


def pick_tasks(tree, run, limit=3):
    """Let the manager choose small open TODO items and add them as tasks, in TODO.md's own words. Returns their ids."""
    known = {t["prompt"] for t in work_log.tasks()}
    items = [x for x in handoff.small_todo() if x not in known]
    if not items:
        return []
    said = []
    listed = "\n".join(f"{n}. {x}" for n, x in enumerate(items, 1))
    ask(tree, f"Choose the {limit} items below that are the smallest, clearest code changes: one function in one file, with no "
              f"design decision. Answer with only their numbers, like: 2, 5, 7\n\n{listed}", run, "Manager", 3, "manager", said)
    numbers = list(dict.fromkeys(int(n) for n in re.findall(r"\b\d{1,3}\b", " ".join(said))))
    return [work_log.add_task(items[n - 1]) for n in numbers if 0 < n <= len(items)][:limit]


def sum_up(tree, run):
    """The manager's paragraph in the live handoff."""
    said = []
    ask(tree, "Sum up for the next developer, in at most five sentences: what was just done, what is unfinished, and what to "
              f"do first.\n\n{handoff.render()[:9000]}", run, "Manager", 2, "manager", said)
    text = " ".join(" ".join(said).split())
    if text:
        worker_status.write(handoff.SUMMARY, {"time": time.time(), "text": text})


def keep_or_undo(tree, task, run, state):
    """Commit a passing change, or undo it after saving everything in the folder to the run's diff. (files, commit, diff)"""
    files = changed(tree)
    git(tree, "add", "-N", ".")
    text = git(tree, "diff")
    if state == "ready":
        git(tree, "add", "-A")
        git(tree, "commit", "-q", "-m", f"Local model: {task['title']}")
        return files, git(tree, "rev-parse", "--short", "HEAD").strip(), text
    if text:  # written before the undo, so an edit someone else made here meanwhile is not lost either
        with open(os.path.join(worker_status.FOLDER, run.data["id"] + ".diff.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    git(tree, "reset", "-q", "--hard")
    git(tree, "clean", "-fdq", "kaiyou-app")
    return files, "", text


def do_task(tree, task, where, helpers):
    """Run one task and record it. Returns (its Run, state, why the whole run must stop or None)."""
    run = worker_status.Run(task["title"], MODEL, 2, fresh=False)
    run.helpers, run.data["steps"] = helpers, []
    state, result, text, files, commit, note, opinion, halt = "failed", "the runner stopped unexpectedly", "", [], "", "", "", None
    try:
        state, result, text = work(tree, task, run, where)
        files, commit, text = keep_or_undo(tree, task, run, state)
        if state == "ready" and run.helpers < GUARD.limit:
            opinion, halt = review(tree, task, run, text)
        if state != "stopped" and not halt:
            note, halt = describe(tree, task, run, state, result, text)
    except BaseException:
        if not commit:
            state = "failed"
            files, _, text = keep_or_undo(tree, task, run, state)
        raise
    finally:
        run.finish(state, result, text)
        work_log.add(task["id"], {
            "state": state, "result": result, "time": time.time(), "seconds": round(run.data["ended"] - run.data["started"]),
            "diff": run.data.get("diff", ""), "helpers": run.helpers - helpers, "files": files, "commit": commit, "note": note,
            "opinion": opinion})
        handoff.save()
    print(f"{state:8} {task['id']:16} {round(run.data['ended'] - run.data['started']):4}s  {run.helpers - helpers} helpers  "
          f"{result}", flush=True)
    return run, state, halt or (result if state == "stopped" else None)


def take_over(tree):
    """The manager chooses the next small tasks. Returns the ids of everything that was never tried."""
    run = worker_status.Run("Taking over", MODEL, 1, fresh=False)
    run.helpers, run.data["steps"], picked = 0, [], []
    try:
        run.update(step="Choosing the next tasks")
        picked = pick_tasks(tree, run)
    finally:
        run.finish("ready" if picked else "failed", f"Chose {len(picked)} tasks")
    done = worker_status.read(work_log.RECORDS, {})
    return [t["id"] for t in work_log.tasks() if t["id"] not in done]


def run_all(tree, only, taking_over):
    if git(tree, "branch", "--show-current").strip() != "local-model":
        sys.exit("Refused: that folder is not on the branch local-model")
    worker_status.clear_stop()
    hidden = os.path.join(tree, "kaiyou-app", "tests", "test_reviewer_check.py")
    if os.path.exists(hidden):  # left by a runner that was killed; the model must never see it
        os.remove(hidden)
    if changed(tree):  # left by a chat in OpenCode: keep it as its own commit so a failed task cannot undo it
        git(tree, "add", "-A")
        git(tree, "commit", "-q", "-m", "Chat with the local team: not tested")
    if taking_over:
        only = take_over(tree)
        if not only:
            print("Nothing small is left to take over. Type a task instead")
            return
    done = worker_status.read(work_log.RECORDS, {})
    todo = [t for t in work_log.tasks() if (t["id"] in only if only else done.get(t["id"], {}).get("state") != "ready")]
    if not todo:
        print("Every assignment has passed. Type a new task, or press Take over")
        return
    helpers, run, state = 0, None, ""
    for number, task in enumerate(todo, 1):
        if worker_status.stop_requested():
            print("Stopped from the monitor")
            return
        if helpers >= GUARD.limit:
            print(f"Stopped: {limit_text()}. Press Continue list for the rest")
            break
        run, state, halt = do_task(tree, task, f"{number} of {len(todo)}", helpers)
        helpers = run.helpers
        if halt:
            print(f"Stopped: {halt}. Press Continue list to go on")
            return
    run.update(state="running", step="Updating the handoff")
    try:
        sum_up(tree, run)
    finally:
        run.update(state=state, step="Finished")
        handoff.save()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("tree")
    p.add_argument("--only", action="append")
    p.add_argument("--list", action="store_true")
    p.add_argument("--take-over", action="store_true", help="the handoff manager picks the next small tasks itself")
    args = p.parse_args()
    if args.list:
        done = worker_status.read(work_log.RECORDS, {})
        for t in work_log.tasks():
            print(f"{done.get(t['id'], {}).get('state', 'waiting'):8} {t['id']:16} {t['title']}")
        return 0
    if not shutil.which("opencode"):
        sys.exit("OpenCode is not installed: npm install -g @opencode/cli")
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/version", timeout=3).close()
    except OSError:
        sys.exit("Ollama is not running. Start Ollama, then try again")
    try:
        with worker_status.locked("run", wait=0):
            try:
                run_all(os.path.abspath(args.tree), args.only, args.take_over)
            finally:
                for model in (MODEL, REVIEW_MODEL):
                    subprocess.run(["ollama", "stop", model], capture_output=True, creationflags=selfrepair.NO_WINDOW)
    except TimeoutError:
        sys.exit("The team is already working")
    return 0


if __name__ == "__main__":
    sys.exit(main())
