"""HexStore: KaiYou's own HexBin-style knowledge store - one file, verified, versioned, shared.

The idea (the owner's Blackhole/HexBin concept, extended): one compact binary file holds every record as bytes,
every write produces a new immutable *version* whose SHA-256 is its identity, and every version can be verified
and read back without a server. Agents read and write the same file, so a sub-agent sees exactly what the
supervisor learned, and an older version can always be restored.

What this adds over the engine's own snapshot store (kaiyou/engines/blackhole/hexbin.py, which is never edited):
  * **Versioned, not just rewritten**: each commit appends a manifest entry (parent, time, author, records
    added/removed, logical and file size, sha256). The log is the record of what changed and who changed it; an
    exported copy can be put back with `restore`.
  * **Durable, verified**: every version is written with a checksum and fsynced; a version whose checksum or
    record count does not match is refused, never half-read. A missing or corrupt file is an empty store, never
    an error.
  * **Shared**: an append is safe from several threads and several processes (an exclusive lock file, then a
    re-read before writing), so parallel sub-agents can all add what they learn. Cached reads refresh on replacement.
  * **Bounded**: a size budget (default 64 MB) and a record limit. A write that would exceed the budget is
    refused with a clear message instead of filling the disk.
  * **Searchable without an index**: term matching plus the record's own tags/source, so a sub-agent can ask
    "what do we know about X" and get the records, their source and their revision.

Format (little-endian, written once per version, never patched in place):

    magic  b"KHS1"           4 bytes
    rev    uint32            version number, 1, 2, 3 ...
    count  uint32            number of records
    [count times]  key_len uint16, key bytes, val_len uint32, val bytes
    meta   uint32 length, UTF-8 JSON (parent rev, time, author, tags per key, note)
    sha256 of everything above, 32 bytes

Public API:
  store = HexStore(path=None, budget_bytes=..., max_records=...)
  store.rev                         current version number (0 = empty)
  store.put(key, value, tags=(), author="")   -> new rev (or the current one when unchanged)
  store.get(key)                    -> bytes or None
  store.remove(key, author="")      -> new rev
  store.search(query, limit=5)      -> [{"key","text","score","tags","source"}]
  store.records()                   -> [(key, bytes, meta)]
  store.stats()                     -> dict
  store.verify()                    -> (ok, message)
  store.log(limit=20)               -> [(rev, time, author, added, removed, bytes, sha)]
  store.restore(copy, author="")    -> new rev with the records of an exported copy
  store.export(dest)                -> path of a copy
  shared_store()                    -> the profile's store (one per profile, shared by every agent)
"""
from __future__ import annotations

import hashlib
import itertools
import json
import os
import re
import struct
import tempfile
import threading
import time

MAGIC = b"KHS1"
DEFAULT_BUDGET = 64 * 1024 * 1024
DEFAULT_RECORDS = 20000
MAX_KEY = 512
MAX_VALUE = 4 * 1024 * 1024
# Records that only log what happened. The newest ones are kept, so the store cannot fill up and stop saving.
LOG_LIMITS = {"hw:route:": 1100, "fabric:": 100, "chain:": 200, "price:": 1000, "studio:run:": 200, "plan:": 200,
              "agent:log:": 200, "agent:task:": 500}
_SEQ = itertools.count()


def stamp(at):
    """A key part that sorts by time and is never the same twice, also for two records in one millisecond."""
    return f"{int(at * 1000)}-{next(_SEQ) % 1_000_000:06d}"


_LOCK = threading.RLock()
_CACHE = {}
_MISSING = object()
_WORD = re.compile(r"[a-z0-9_]+")


class StoreError(ValueError):
    """A refused or unreadable store operation. Never raised for a missing file."""


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _pack(records, meta, rev):
    out = bytearray(MAGIC)
    out += struct.pack("<II", rev, len(records))
    for key, value in records:
        k = key.encode("utf-8")
        out += struct.pack("<H", len(k)) + k
        out += struct.pack("<I", len(value)) + value
    m = json.dumps(meta, separators=(",", ":"), sort_keys=True).encode("utf-8")
    out += struct.pack("<I", len(m)) + m
    body = bytes(out)
    return body + hashlib.sha256(body).digest()


def _unpack(blob):
    """(rev, [(key, value)], meta). Raises StoreError on anything that is not exactly a valid version."""
    if len(blob) < len(MAGIC) + 8 + 32 or blob[:4] != MAGIC:
        raise StoreError("not a HexStore file")
    body, digest = blob[:-32], blob[-32:]
    if hashlib.sha256(body).digest() != digest:
        raise StoreError("checksum does not match (the file was changed or is damaged)")
    pos = 4
    rev, count = struct.unpack_from("<II", body, pos)
    pos += 8
    records = []
    for _ in range(count):
        if pos + 2 > len(body):
            raise StoreError("truncated record table")
        (klen,) = struct.unpack_from("<H", body, pos)
        pos += 2
        key = body[pos:pos + klen].decode("utf-8", "strict")
        pos += klen
        if pos + 4 > len(body):
            raise StoreError("truncated record table")
        (vlen,) = struct.unpack_from("<I", body, pos)
        pos += 4
        if pos + vlen > len(body):
            raise StoreError("truncated record")
        records.append((key, body[pos:pos + vlen]))
        pos += vlen
    if pos + 4 > len(body):
        raise StoreError("truncated metadata")
    (mlen,) = struct.unpack_from("<I", body, pos)
    pos += 4
    if pos + mlen != len(body):
        raise StoreError("trailing data after metadata")
    try:
        meta = json.loads(body[pos:pos + mlen].decode("utf-8"))
    except ValueError as exc:
        raise StoreError(f"metadata is not valid JSON: {exc}") from None
    if not isinstance(meta, dict):
        raise StoreError("metadata is not an object")
    return int(rev), records, meta


def _file_signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


class HexStore:
    """One verified, versioned file. Safe to open from several threads; see the module docstring."""

    def __init__(self, path=None, budget_bytes=DEFAULT_BUDGET, max_records=DEFAULT_RECORDS):
        if path is None:
            path = os.path.join(_data_dir(), "hexstore.khs")
        self.path = str(path)
        self.budget_bytes = int(budget_bytes)
        self.max_records = int(max_records)
        self._lock = threading.RLock()
        self.rev = 0
        self.records = {}          # key -> bytes
        self.meta = {"records": {}, "history": []}
        self.load_note = ""
        self._load()

    # ---------------------------------------------------------------- load / save
    def _load(self):
        self.load_note, self._unread, self._signature = "", None, None
        try:
            with open(self.path, "rb") as f:
                signature = _file_signature(os.fstat(f.fileno()))
                blob = f.read()
        except FileNotFoundError:
            self._signature = _MISSING
            self.rev, self.records, self.meta = 0, {}, {"records": {}, "history": []}
            return
        except OSError as exc:
            self.load_note, self._unread = f"could not read the store: {exc}", "unreadable"
            self.rev, self.records, self.meta = 0, {}, {"records": {}, "history": []}
            return
        self._signature = signature
        try:
            rev, records, meta = _unpack(blob)
        except StoreError as exc:
            self.load_note = f"the store file is not valid ({exc}); it was left untouched and an empty store is used"
            self._unread = "damaged"
            self.rev, self.records, self.meta = 0, {}, {"records": {}, "history": []}
            return
        self.rev = rev
        self.records = dict(records)
        self.meta = meta if isinstance(meta.get("records"), dict) else {"records": {}, "history": []}
        self.meta.setdefault("records", {})
        self.meta.setdefault("history", [])

    def _refresh_if_changed(self):
        try:
            signature = _file_signature(os.stat(self.path))
        except FileNotFoundError:
            signature = _MISSING
        except OSError:
            signature = None
        if signature is None or signature != self._signature:
            self._load()

    def _write(self, records, meta, rev):
        blob = _pack(sorted(records.items()), meta, rev)
        if len(blob) > self.budget_bytes:
            raise StoreError(f"the store would be {len(blob)} bytes, above the {self.budget_bytes} byte budget")
        if len(records) > self.max_records:
            raise StoreError(f"{len(records)} records is above the limit of {self.max_records}")
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(self.path) or ".", prefix=".khs-")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            # Use the closed temporary file so Windows has finalized its write timestamp.
            try:
                signature = _file_signature(os.stat(tmp))
            except OSError:
                signature = None
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
        self.rev, self.records, self.meta = rev, dict(records), meta
        self.load_note, self._unread, self._signature = "", None, signature
        return blob

    # ---------------------------------------------------------------- writes
    def _commit(self, records, meta, author, added, removed):
        """Write the next revision and append its log entry (time, author, counts, size, digest)."""
        if self._unread == "unreadable":     # often only a moment (antivirus, another writer): do not replace it
            raise StoreError(self.load_note)
        if self._unread == "damaged":        # keep the old file, so what is in it can still be rescued
            os.replace(self.path, f"{self.path}.damaged-{int(time.time())}")
        meta = dict(meta)
        history = list(meta.get("history") or [])
        rev = self.rev + 1
        blob = _pack(sorted(records.items()), meta, rev)
        history.append({"rev": rev, "time": time.time(), "author": str(author or "")[:80],
                        "added": added, "removed": removed, "records": len(records),
                        "bytes": len(blob), "sha": _sha(blob)})
        meta["history"] = history[-200:]
        meta["records"] = {k: v for k, v in (meta.get("records") or {}).items() if k in records}
        self._write(records, meta, rev)
        return rev

    def put(self, key, value, tags=(), author="", note=""):
        """Add or replace one record. Returns the new revision, or the current one when nothing changed."""
        key = str(key)
        if not key or len(key.encode("utf-8")) > MAX_KEY:
            raise StoreError("the record key must be 1 to 512 bytes")
        if isinstance(value, str):
            value = value.encode("utf-8")
        value = bytes(value)
        if len(value) > MAX_VALUE:
            raise StoreError(f"a record may hold at most {MAX_VALUE} bytes")
        with _LOCK, self._lock:
            with _file_lock(self.path):
                self._load()
                if self.records.get(key) == value:
                    return self.rev
                records = dict(self.records)
                existed = key in records
                records[key] = value
                meta = dict(self.meta)
                meta["records"] = dict(meta.get("records") or {})
                meta["records"][key] = {"tags": [str(t)[:40] for t in tags][:12], "at": time.time(),
                                        "author": str(author or "")[:80], "note": str(note or "")[:200]}
                dropped = []
                for prefix, limit in LOG_LIMITS.items():
                    if not existed and key.startswith(prefix):
                        rows = sorted((k for k in records if k.startswith(prefix)),
                                      key=lambda k: (meta["records"].get(k) or {}).get("at", 0))
                        dropped = rows[:max(0, len(rows) - limit)]
                for old in dropped:
                    del records[old]
                return self._commit(records, meta, author, 0 if existed else 1, len(dropped))

    def remove(self, key, author=""):
        with _LOCK, self._lock:
            with _file_lock(self.path):
                self._load()
                if key not in self.records:
                    return self.rev
                records = dict(self.records)
                del records[key]
                meta = dict(self.meta)
                meta["records"] = {k: v for k, v in (meta.get("records") or {}).items() if k != key}
                return self._commit(records, meta, author, 0, 1)

    def restore(self, copy, author=""):
        """Bring the records of an exported copy back as the next revision. Nothing is lost: the revision
        before the restore stays in the log, and its own exported copy can be restored the same way."""
        with _LOCK, self._lock:
            with _file_lock(self.path):
                self._load()
                try:
                    with open(copy, "rb") as f:
                        blob = f.read()
                except OSError as exc:
                    raise StoreError(f"could not read {copy}: {exc}") from None
                _rev, records, copy_meta = _unpack(blob)
                records = dict(records)
                copy_info = copy_meta.get("records")
                if not isinstance(copy_info, dict):
                    copy_info = {}
                current_info = self.meta["records"]
                restored_info = {}
                for key in records:
                    info = copy_info.get(key)
                    if isinstance(info, dict):
                        restored_info[key] = dict(info)
                    elif key in current_info:
                        restored_info[key] = current_info[key]
                    elif key not in self.records:
                        restored_info[key] = {"tags": [], "at": time.time(), "author": str(author or "")[:80],
                                              "note": "restored"}
                if records == self.records and restored_info == current_info:
                    return self.rev
                meta = dict(self.meta, records=restored_info)
                added = len(records.keys() - self.records.keys())
                removed = len(self.records.keys() - records.keys())
                return self._commit(records, meta, author, added, removed)

    # ---------------------------------------------------------------- reads
    def get(self, key):
        with _LOCK, self._lock:
            self._refresh_if_changed()
            return self.records.get(str(key))

    def keys(self):
        with _LOCK, self._lock:
            self._refresh_if_changed()
            return sorted(self.records)

    def records_with_meta(self):
        with _LOCK, self._lock:
            self._refresh_if_changed()
            out = []
            for key in sorted(self.records):
                info = (self.meta.get("records") or {}).get(key) or {}
                out.append((key, self.records[key], info))
            return out

    def search(self, query, limit=5):
        """Records matching the words of `query` (term overlap, weighted by rarity). Newest wins ties."""
        terms = set(_WORD.findall(str(query).lower()))
        if not terms:
            return []
        with _LOCK, self._lock:
            rows = []
            for key, value, info in self.records_with_meta():
                text = value.decode("utf-8", "replace")
                words = set(_WORD.findall(text.lower())) | set(_WORD.findall(key.lower()))
                words |= set(info.get("tags") or [])
                hits = len(terms & words)
                if not hits:
                    continue
                rows.append({"key": key, "text": text[:4000], "score": hits,
                             "tags": list(info.get("tags") or []), "author": info.get("author", ""),
                             "at": info.get("at", 0)})
            rows.sort(key=lambda r: (-r["score"], -r["at"]))
            return rows[:max(0, int(limit))]

    def stats(self):
        with _LOCK, self._lock:
            self._refresh_if_changed()
            try:
                size = os.path.getsize(self.path)
            except OSError:
                size = 0
            return {"path": self.path, "rev": self.rev, "records": len(self.records), "bytes": size,
                    "logical_bytes": sum(len(v) for v in self.records.values()),
                    "budget_bytes": self.budget_bytes, "load_note": self.load_note}

    def verify(self):
        """Read the file again and check it end to end. (ok, message)."""
        try:
            with open(self.path, "rb") as f:
                blob = f.read()
        except FileNotFoundError:
            return True, "the store is empty (no file yet)"
        except OSError as exc:
            return False, f"could not read the store: {exc}"
        try:
            rev, records, _meta = _unpack(blob)
        except StoreError as exc:
            return False, str(exc)
        return True, f"revision {rev} is intact: {len(records)} records, {len(blob)} bytes"

    def log(self, limit=20):
        with _LOCK, self._lock:
            self._refresh_if_changed()
            return list(self.meta.get("history") or [])[-max(0, int(limit)):]

    def export(self, dest):
        """Write a verified copy to `dest`. Returns the path."""
        with _LOCK, self._lock:
            if not os.path.exists(self.path):
                raise StoreError("the store is empty")
            with open(self.path, "rb") as f:
                blob = f.read()
            _unpack(blob)
            os.makedirs(os.path.dirname(dest) or ".", exist_ok=True)
            with open(dest, "wb") as f:
                f.write(blob)
            return dest


class _file_lock:
    """An exclusive lock file next to the store, so two processes cannot write the same version at once."""

    def __init__(self, path, timeout=5.0):
        self.path = path + ".lock"
        self.timeout = timeout
        self.fd = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        end = time.time() + self.timeout
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                try:  # a lock left behind by a dead process is broken after 30 seconds
                    if time.time() - os.path.getmtime(self.path) > 30:
                        os.unlink(self.path)
                        continue
                except OSError:
                    pass
                if time.time() > end:
                    raise StoreError("the store is busy (another process is writing it)") from None
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            os.close(self.fd)
        except Exception:
            pass
        try:
            os.unlink(self.path)
        except OSError:
            pass
        return False


def _data_dir():
    from . import config
    d = config.path("data")
    os.makedirs(d, exist_ok=True)
    return d


def shared_store(path=None):
    """The profile's one store, shared by chat, the agent runtime and every sub-agent. Cached per path."""
    path = path or os.path.join(_data_dir(), "hexstore.khs")
    with _LOCK:
        store = _CACHE.get(path)
        if store is None:
            store = HexStore(path)
            _CACHE[path] = store
        return store


def forget_cache():
    """Drop cached handles (tests, and after a revert outside the store)."""
    with _LOCK:
        _CACHE.clear()
