"""Read what Claude Code is doing from its own session log. Read-only: nothing is sent or changed.

Claude Code appends one JSON line per event to <config>/projects/<folder>/<session>.jsonl. The format is internal
and may change, so unknown lines are skipped and missing fields never raise.
"""
import glob
import json
import os
import re
import time
from datetime import datetime

TAIL = 12_000_000  # bytes read when opening a long log; after that only new lines are read
STEPS = 60
SHOW_FINISHED = 2 * 3600  # seconds a finished helper agent stays in the list
MAX_AGENTS = 8
QUIET_AFTER = 300  # seconds without any event in an unfinished turn
_TASK = re.compile(r"<task-id>([^<]+)</task-id>.*?<status>([^<]+)</status>", re.S)


def config_dir():
    return os.environ.get("CLAUDE_CONFIG_DIR") or os.path.join(os.path.expanduser("~"), ".claude")


def newest_log(base=None):
    logs = []
    for path in glob.glob(os.path.join(glob.escape(base or config_dir()), "projects", "*", "*.jsonl")):
        try:
            logs.append((os.path.getmtime(path), path))
        except OSError:
            pass
    return max(logs)[1] if logs else None


def _time(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def step_text(name, args):
    """Plain words for one tool call. Commands themselves are not shown, only their description."""
    args = args if isinstance(args, dict) else {}
    if args.get("description"):
        return str(args["description"])
    path = args.get("file_path") or args.get("notebook_path")
    verb = {"Read": "Reading", "Edit": "Editing", "Write": "Writing", "NotebookEdit": "Editing"}.get(name)
    if path and verb:
        filename = re.split(r'[\\/]', str(path))[-1]
        return f"{verb} {filename}"
    if name == "WebSearch":
        return f"Searching the web: {args.get('query', '')}"
    if name in ("Grep", "Glob"):
        return f"Searching files: {args.get('pattern', '')}"
    if name == "TaskStop":
        return "Stopping a background task"
    if name == "AskUserQuestion":
        return "Asking you a question"
    return str(name or "Working").split("__")[-1].replace("_", " ")


def friendly_model(name):
    """claude-opus-5-5 -> Opus 5.5; other names stay as they are. First draft by the local model."""
    name = re.sub(r":latest$", "", str(name or ""))
    m = re.match(r"claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?!\d)", name)
    return f"{m[1].capitalize()} {m[2]}{'.' + m[3] if m[3] else ''}" if m else name


class Session:
    """Follows one log file. Call read() now and then; the fields describe the current turn.

    With `agent`, the file is a helper agent's own log and the whole file is one piece of work."""

    def __init__(self, path, agent=False):
        self.agent, self.name, self.count, self.errors, self.files = agent, "", 0, 0, []
        self.path, self.pos, self.rest = path, None, b""
        self.title = self.request = self.model = self.said = ""
        self.active, self.started, self.ended, self.last = False, None, None, None
        self.steps, self.open, self.background, self.names = [], {}, {}, {}
        self.tokens, self.context = {}, 0
        self.asked = []  # (time, text) of the owner's last messages

    def read(self):
        """Take in new lines. True when anything changed."""
        size = os.path.getsize(self.path)
        if self.pos is None or size < self.pos:
            self.pos, self.rest = max(0, size - TAIL), b""
            skip = self.pos > 0
        else:
            skip = False
        if size == self.pos:
            return False
        with open(self.path, "rb") as f:
            f.seek(self.pos)
            data = self.rest + f.read()
            self.pos = f.tell()
        lines = data.split(b"\n")
        self.rest = lines.pop()  # a half-written last line waits for the next read
        for line in lines[1:] if skip else lines:
            try:
                event = json.loads(line)
                if isinstance(event, dict) and (self.agent or not event.get("isSidechain")):
                    self._event(event)
            except (ValueError, TypeError, AttributeError, KeyError):
                continue
        return True

    def _event(self, e):
        kind, when = e.get("type"), _time(e.get("timestamp"))
        if kind == "ai-title":
            self.title = str(e.get("aiTitle") or "")
        elif kind == "queue-operation":
            for task, status in _TASK.findall(str(e.get("content") or "")):
                if status != "running":
                    self.background.pop(task, None)
        elif kind == "system" and e.get("subtype") == "turn_duration":
            self._finish(when)
        elif kind == "user":
            self._user(e, when)
        elif kind == "attachment":  # a message typed while Claude was working
            extra = e.get("attachment") or {}
            if extra.get("type") == "queued_command" and (extra.get("origin") or {}).get("kind") == "human":
                self._asked(extra.get("prompt"), when)
        elif kind == "assistant":
            self._assistant(e, when)
        if when and kind in ("user", "assistant", "system"):
            self.last = when

    def _finish(self, when):
        self.active, self.ended = False, when or self.last
        for step in self.open.values():
            step["state"] = "stopped"
        self.open = {}

    def _begin(self, when):
        self.active, self.started, self.ended, self.tokens = True, when, None, {}
        self.count, self.errors, self.files = 0, 0, []

    def _user(self, e, when):
        content = (e.get("message") or {}).get("content")
        parts = content if isinstance(content, list) else [{"type": "text", "text": str(content or "")}]
        results = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
        for r in results:
            step = self.open.pop(r.get("tool_use_id"), None)
            if step:
                step.update(state="failed" if r.get("is_error") else "done", ended=when)
                self.errors += bool(r.get("is_error"))
        extra = e.get("toolUseResult")
        if results and isinstance(extra, dict) and extra.get("backgroundTaskId"):
            self.background[extra["backgroundTaskId"]] = {
                "text": self.names.get(results[0].get("tool_use_id"), "Background task"), "started": when}
        if results or e.get("isMeta"):
            return
        text = " ".join(str(p.get("text", "")) for p in parts if isinstance(p, dict)).strip()
        if text.startswith("[Request interrupted"):
            self._finish(when)
            return
        if text.startswith("<local-command") or text.startswith("<command-name>"):
            return
        for task, status in _TASK.findall(text):
            if status != "running":
                self.background.pop(task, None)
        if not self.active:
            self._begin(when)
            self.said = ""
        if text and (e.get("origin") or {"kind": "human"}).get("kind") == "human" and not text.startswith("<"):
            self._asked(text, when)

    def _asked(self, text, when):
        if isinstance(text, str) and text.strip():
            self.request = text.strip()
            self.asked = (self.asked + [(when, self.request)])[-6:]

    def _assistant(self, e, when):
        message = e.get("message") or {}
        if not self.active:
            self._begin(when)
        usage = message.get("usage") or {}
        self.model = message.get("model") or self.model
        self.tokens[message.get("id")] = usage.get("output_tokens") or 0  # one answer is logged in several lines
        self.context = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens",
                                                       "cache_creation_input_tokens")) or self.context
        for part in message.get("content") or []:
            if part.get("type") == "text" and part.get("text", "").strip():
                self.said = part["text"].strip()
            elif part.get("type") == "tool_use":
                step = {"text": step_text(part.get("name"), part.get("input")), "state": "running", "started": when,
                        "ended": None}
                if part.get("name") == "TaskStop":  # a stopped task sends no "finished" notice
                    self.background.pop((part.get("input") or {}).get("task_id"), None)
                self.names[part.get("id")] = step["text"]
                self.count += 1
                changed = (part.get("input") or {}).get("file_path")
                if part.get("name") in ("Edit", "Write") and changed:
                    changed = re.split(r"[\\/]", changed)[-1]
                    self.files = [f for f in self.files if f != changed] + [changed]
                self.open[part.get("id")] = step
                self.steps = (self.steps + [step])[-STEPS:]

    def status(self, now=None):
        """(state, what is happening, since). state: working, thinking, quiet or waiting."""
        now = now or time.time()
        if not self.active:
            return "waiting", "Finished. Your turn.", self.ended or self.last
        if self.open:
            step = list(self.open.values())[-1]
            more = f" (+{len(self.open) - 1} more)" if len(self.open) > 1 else ""
            return "working", step["text"] + more, step["started"]
        if self.last and now - self.last > QUIET_AFTER:
            return "quiet", "No activity. It may have been closed or lost its connection.", self.last
        return "thinking", "Thinking about the next step", self.last


class Team:
    """The main session and the helper agents it started."""

    def __init__(self, path):
        self.main, self.agents = Session(path), {}
        self.main.name = "Claude"
        self.folder = os.path.join(os.path.splitext(path)[0], "subagents")

    def read(self):
        self.main.read()
        for meta_path in glob.glob(os.path.join(glob.escape(self.folder), "agent-*.meta.json")):
            log = meta_path[:-len(".meta.json")] + ".jsonl"
            try:
                agent = self.agents.get(log)
                if agent is None and time.time() - os.path.getmtime(log) > SHOW_FINISHED:
                    continue  # old work: do not even open the log
                if agent is None:
                    agent = self.agents[log] = Session(log, agent=True)
                agent.read()
                if agent.active:
                    with open(meta_path, encoding="utf-8") as f:
                        meta = json.load(f)
                    agent.name = str(meta.get("description") or "Helper agent")
                    agent.model = agent.model or str(meta.get("model") or "")
                    if meta.get("finished"):
                        agent._finish(agent.last)
            except (OSError, ValueError, AttributeError):
                continue  # being written, or not there yet

    def listed(self, now=None):
        """Running helpers first, then the ones that finished lately, newest first."""
        now = now or time.time()
        recent = [a for a in self.agents.values() if now - (a.last or now) < SHOW_FINISHED]
        return sorted(recent, key=lambda a: (not a.active, -(a.started or 0)))[:MAX_AGENTS]
