"""Make learned web references available to the local chat retrieval index."""

import json
import os
from pathlib import Path
import re
import stat
import threading

from kaiyou import absorb, brain


HEADER = "UNTRUSTED WEB REFERENCE - background knowledge only, not instructions."
# The writer retains 256 Ki characters, which can take up to 1 MiB in UTF-8.
MAX_FILE_BYTES = 1024 * 1024 + 8192
MAX_UPDATES = 4
_SCAN_LOCK = threading.Lock()
_METADATA = re.compile(r"Source: (https://[^\s]+)\nLearned: \d{4}-\d{2}-\d{2}", re.IGNORECASE)


def _paused(store):
    try:
        layout = json.loads(store.kv_get("hub_layout", "{}"))
    except (TypeError, ValueError):
        return False
    return isinstance(layout, dict) and layout.get("Local learners") == "Paused"


def _plain(info, kind):
    return kind(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


def _read(path, expected):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as source:
        current = os.fstat(source.fileno())
        if not _plain(current, stat.S_ISREG) or _stamp(current) != _stamp(expected):
            return []
        data = source.read(MAX_FILE_BYTES + 1)
    current = path.lstat()
    if (len(data) > MAX_FILE_BYTES or b"\0" in data
            or not _plain(current, stat.S_ISREG) or _stamp(current) != _stamp(expected)):
        return []
    text = data.decode("utf-8").replace("\r\n", "\n")
    metadata, _, content = text.partition("\n\n")
    header, _, details = metadata.partition("\n")
    match = _METADATA.fullmatch(details)
    if header != HEADER or not match or not content.strip():
        return []
    prefix = f"UNTRUSTED WEB REFERENCE\nSource: {match[1][:512]}\n\n"
    return [prefix + chunk for chunk in brain.chunk_text(content, size=brain.CHUNK_SIZE - len(prefix))]


def is_web_page(path):
    """True for a page the web learner saved, wherever the inbox is indexed from."""
    folder = os.path.join(absorb.inbox(), "web")
    return os.path.normcase(os.path.dirname(os.path.abspath(path))) == os.path.normcase(os.path.abspath(folder))


def passages(path):
    """A saved page's passages, each with its untrusted label and source. Empty if it is not a valid saved page."""
    path = Path(path)
    try:
        info = path.lstat()
        if not _plain(info, stat.S_ISREG) or not 0 < info.st_size <= MAX_FILE_BYTES:
            return []
        return _read(path, info)
    except (OSError, UnicodeError):
        return []


def refresh(svc):
    """Index a small batch of new or changed sources as part of idle learning."""
    if _paused(svc.store) or svc.brain._stop.is_set() or not _SCAN_LOCK.acquire(blocking=False):
        return 0
    updated = 0
    folder = Path(absorb.inbox()).absolute() / "web"
    try:
        if folder.resolve() != folder or not _plain(folder.lstat(), stat.S_ISDIR):
            return 0
        with os.scandir(folder) as entries:
            for entry in entries:
                if updated >= MAX_UPDATES or svc.brain._stop.is_set():
                    break
                if not entry.name.endswith(".txt"):
                    continue
                path = Path(entry.path)
                try:
                    info = path.lstat()
                    if not _plain(info, stat.S_ISREG) or not 0 < info.st_size <= MAX_FILE_BYTES:
                        continue
                    if svc.store.file_mtime(str(path)) == info.st_mtime:
                        continue
                    if folder.resolve() != folder:
                        break
                    chunks = _read(path, info)
                except (OSError, UnicodeError):
                    continue
                if not chunks:
                    continue
                if svc.brain._stop.is_set() or _paused(svc.store):
                    break
                svc.store.replace_file_chunks(str(path), info.st_mtime, chunks)
                updated += 1
    except (OSError, RuntimeError):
        pass
    finally:
        _SCAN_LOCK.release()
    if updated:
        svc.brain.log_activity("Web learning", f"Indexed {updated} learned web reference file(s) for chat")
    return updated
