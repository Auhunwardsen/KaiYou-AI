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
        return f"{verb} {re.split(r'[\\/]', str(path))[-1]}"
    if name == "WebSearch":
        return f"Searching the web: {args.get('query', '')}"
    if name in ("Grep", "Glob"):
        return f"Searching files: {args.get('pattern', '')}"
    if name == "TaskStop":
        return "Stopping a background task"
    if name == "AskUserQuestion":
        return "Asking you a question"
    return str(name or "Working").split("__")[-1].replace("_", " ")


class Session:
    """Follows one log file. Call read() now and then; the fields describe the current turn."""

    def __init__(self, path):
        self.path, self.pos, self.rest = path, None, b""
        self.title = self.request = self.model = self.said = ""
        self.active, self.started, self.ended, self.last = False, None, None, None
        self.steps, self.open, self.background, self.names = [], {}, {}, {}
        self.tokens, self.context = {}, 0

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
                if isinstance(event, dict) and not event.get("isSidechain"):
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
        elif kind == "assistant":
            self._assistant(e, when)
        if when and kind in ("user", "assistant", "system"):
            self.last = when

    def _finish(self, when):
        self.active, self.ended = False, when or self.last
        for step in self.open.values():
            step["state"] = "stopped"
        self.open = {}

    def _user(self, e, when):
        content = (e.get("message") or {}).get("content")
        parts = content if isinstance(content, list) else [{"type": "text", "text": str(content or "")}]
        results = [p for p in parts if isinstance(p, dict) and p.get("type") == "tool_result"]
        for r in results:
            step = self.open.pop(r.get("tool_use_id"), None)
            if step:
                step.update(state="failed" if r.get("is_error") else "done", ended=when)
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
            self.active, self.started, self.ended, self.tokens, self.said = True, when, None, {}, ""
        if text and (e.get("origin") or {"kind": "human"}).get("kind") == "human" and not text.startswith("<"):
            self.request = text

    def _assistant(self, e, when):
        message = e.get("message") or {}
        if not self.active:
            self.active, self.started, self.ended, self.tokens = True, when, None, {}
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
