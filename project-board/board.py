"""Serve and update KaiYou's local project board using the Python standard library."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import tempfile
import time


HERE = Path(__file__).resolve().parent
PROGRESS = HERE / "progress.json"
STATUSES = ("queued", "running", "done", "blocked")
FIELDS = {"id", "title", "owner", "status", "updated", "detail"}
LIMITS = {"title": 120, "owner": 80, "detail": 1000}
MAX_TASKS = 1000
MAX_RUNNING = 15
MAX_BYTES = 8_000_000
ROUTES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/board.css": ("board.css", "text/css; charset=utf-8"),
    "/board.js": ("board.js", "text/javascript; charset=utf-8"),
}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def validate(board):
    if (type(board) is not dict or set(board) != {"schema_version", "tasks"}
            or type(board["schema_version"]) is not int or board["schema_version"] != 1
            or type(board["tasks"]) is not list or len(board["tasks"]) > MAX_TASKS):
        raise ValueError("expected schema_version 1 and an array of up to 1,000 tasks")
    seen = set()
    for index, task in enumerate(board["tasks"], 1):
        if type(task) is not dict or set(task) != FIELDS or any(type(v) is not str for v in task.values()):
            raise ValueError(f"task {index} needs exactly six string fields")
        task_id = task["id"]
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", task_id) or task_id in seen:
            raise ValueError(f"task {index} has an invalid or duplicate id")
        seen.add(task_id)
        if task["status"] not in STATUSES:
            raise ValueError(f"{task_id}: invalid status")
        for field, limit in LIMITS.items():
            value = task[field]
            # JSON escapes can produce text that cannot be passed to Tk or written as UTF-8.
            if re.search(r"[\x00\ud800-\udfff]", value):
                raise ValueError(f"{task_id}: invalid text in {field}")
            if len(value) > limit or (field != "detail" and not value.strip()):
                raise ValueError(f"{task_id}: invalid {field} (limit {limit} characters)")
        updated = task["updated"]
        try:
            canonical = datetime.strptime(updated, "%Y-%m-%dT%H:%M:%SZ").strftime("%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            canonical = ""
        if not canonical or updated != canonical:
            raise ValueError(f"{task_id}: updated must be an ISO 8601 UTC timestamp")
    return board


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON object key")
    return obj


def read_board(path=PROGRESS):
    with path.open("rb") as stream:
        payload = stream.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError("progress file exceeds its size limit")
    try:
        return validate(json.loads(payload.decode("utf-8"), object_pairs_hook=unique_keys))
    except RecursionError as exc:
        raise ValueError("progress file is nested too deeply") from exc


@contextmanager
def write_guard(path):
    # The OS releases this lock if the writer crashes. Leave the lock file in place
    # so different processes always lock the same file.
    with path.with_suffix(".lock").open("a+b") as lock:
        try:
            if os.name == "nt":
                import msvcrt
                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise ValueError("another update holds the board lock, retry shortly") from exc
        yield


def write_board(path, board):
    validate(board)
    payload = (json.dumps(board, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    if len(payload) > MAX_BYTES:
        raise ValueError("progress file exceeds its size limit")
    fd, name = tempfile.mkstemp(prefix=".progress-", suffix=".tmp", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        for attempt in range(5):
            try:
                os.replace(temporary, path)
                return
            except PermissionError:
                if attempt == 4:
                    raise
                time.sleep(.05)
    finally:
        temporary.unlink(missing_ok=True)


def publish_overview(path, board):
    """Keep an adjacent Markdown preview for editors without a web pane."""
    import html
    def field(text):
        return html.escape(" ".join(text.split())).replace("|", "&#124;").replace("[", "&#91;").replace("]", "&#93;").replace("*", "&#42;").replace(chr(96), "&#96;")

    tasks = board["tasks"]
    counts = {key: sum(task["status"] == key for task in tasks) for key in STATUSES}
    rows = ["# KaiYou production", "",
            "[Live dashboard](http://127.0.0.1:8766) · [Agent instructions](README.md) · [Project structure](../docs/development/STRUCTURE.md)", "",
            f"**{counts['done']} of {len(tasks)} completed** · {counts['running']} running · {counts['blocked']} blocked · {counts['queued']} queued", "",
            "Updated on each board command. Reopen this preview if your editor caches it.", ""]
    for state in ("running", "blocked", "queued", "done"):
        if not counts[state]:
            continue
        rows.extend(["## " + state.capitalize(), "", "| Task | Owner | Latest report | Updated UTC |",
                     "| --- | --- | --- | --- |"])
        for task in sorted(tasks, key=lambda t: t["updated"], reverse=True):
            if task["status"] == state:
                rows.append("| " + " | ".join(field(task[k]) for k in ("title", "owner", "detail", "updated")) + " |")
        rows.append("")
    with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=".status-", encoding="utf8", newline="\n", delete=False) as out:
        tmp = Path(out.name)
        out.write("\n".join(rows))
    try:
        os.replace(tmp, path.with_name("STATUS.md"))
    finally:
        tmp.unlink(missing_ok=True)


def change_task(path, task_id, fields, *, add=False):
    with write_guard(path):
        board = read_board(path)
        task = next((task for task in board["tasks"] if task["id"] == task_id), None)
        if add:
            if task is not None:
                raise ValueError(f"task already exists: {task_id}")
            task = {"id": task_id, "status": "queued", "detail": ""}
            board["tasks"].append(task)
        elif task is None:
            raise ValueError(f"unknown task: {task_id}")
        if fields.get("status") == "running" and task["status"] != "running":
            if sum(t["status"] == "running" for t in board["tasks"]) >= MAX_RUNNING:
                raise ValueError("15 production slots are active. Queue the task until another finishes.")
        task.update(fields, updated=utc_now())
        write_board(path, board)
        if path == PROGRESS:
            try:
                publish_overview(path, board)
            except OSError as exc:
                print(f"Board saved. Markdown preview unavailable ({exc}).")
        return task


class BoardHandler(BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        port = self.server.server_port
        if self.client_address[0] != "127.0.0.1" or self.headers.get("Host") not in {
                f"127.0.0.1:{port}", f"localhost:{port}"}:
            self.send_error(403)
            return
        path = self.path.partition("?")[0]
        try:
            if path == "/progress.json":
                payload = json.dumps(read_board(self.server.progress), ensure_ascii=False).encode("utf-8")
                mime = "application/json; charset=utf-8"
            elif path in ROUTES:
                name, mime = ROUTES[path]
                payload = (HERE / name).read_bytes()
            else:
                self.send_error(404)
                return
        except (OSError, ValueError):
            self.send_error(503, "Project progress is temporarily unavailable")
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)


def make_server(port=8766, progress=PROGRESS):
    server = ThreadingHTTPServer(("127.0.0.1", port), BoardHandler)
    server.progress = progress
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    serve = commands.add_parser("serve")
    serve.add_argument("--port", type=int, default=8766)
    commands.add_parser("list")
    for command in ("add", "set"):
        task = commands.add_parser(command)
        task.add_argument("id")
        task.add_argument("--title", required=command == "add")
        task.add_argument("--owner", required=command == "add")
        task.add_argument("--status", choices=STATUSES, required=command == "set")
        task.add_argument("--detail")
    args = parser.parse_args(argv)
    try:
        if args.command == "serve":
            if not 1 <= args.port <= 65535:
                raise ValueError("invalid TCP port")
            read_board()
            with make_server(args.port) as server:
                print(f"Project board: http://127.0.0.1:{server.server_port}", flush=True)
                server.serve_forever()
        elif args.command == "list":
            for task in read_board()["tasks"]:
                print(f"{task['status']:<7} {task['id']:<24} {task['owner']}  |  {task['title']}")
        else:
            fields = {key: getattr(args, key) for key in ("title", "owner", "status", "detail")
                      if getattr(args, key) is not None}
            task = change_task(PROGRESS, args.id, fields, add=args.command == "add")
            print(f"{task['id']}: {task['status']}")
    except KeyboardInterrupt:
        return
    except (OSError, ValueError) as exc:
        parser.exit(1, f"project board: {exc}\n")


if __name__ == "__main__":
    main()
