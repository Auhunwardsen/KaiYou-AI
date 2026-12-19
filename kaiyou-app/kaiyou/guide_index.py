"""Local specialist queues for the suite's own Markdown guides."""

from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import contextmanager
import errno
import os
from pathlib import Path
import threading
import time

from kaiyou import brain, learn, polite


MAX_JOBS = 15
# Keep guide and study batches within a single admission budget in this hub.
BATCH_GATE = threading.Lock()
MAX_GUIDE_BYTES = 1024 * 1024
FILE_WORKERS = min(4, max(1, (os.cpu_count() or 1) // 2))


@contextmanager
def _index_lease(database):
    """Only one process per profile scans and updates guide sources at a time."""
    path = Path(database).with_name("guide-index.lock")
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise
            yield False
        else:
            yield True
    finally:
        os.close(fd)


def _fingerprint(info):
    return info.st_dev, info.st_ino, info.st_mtime_ns, info.st_size


class GuideWorkers:
    def __init__(self, suite, svc):
        self.suite, self.service = Path(suite).resolve(), svc
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.lock = threading.Lock()
        self._commit_lock = threading.Lock()
        self._cycle_lock = threading.Lock()
        self._limit = 2
        self.states = {}
        self.thread = threading.Thread(target=self.run, name="suite-index", daemon=True)

    @property
    def limit(self):
        return self._limit

    @limit.setter
    def limit(self, slots):
        if not isinstance(slots, int) or not 0 <= slots <= MAX_JOBS:
            raise ValueError(f"Guide worker slots must be between 0 and {MAX_JOBS}")
        with self._commit_lock:
            if slots != self._limit:
                self._limit = slots
                self.wake.set()

    @property
    def parallelism(self):
        return min(self.limit, FILE_WORKERS)

    def plans(self):
        base = self.suite
        project_docs = base / "docs"  # docs/history is left out on purpose: old plans are not current facts
        product_docs = base / "kaiyou-app" / "docs"
        groups = {
            "Suite guides": [base / "START HERE.md", base / "kaiyou-app" / "README.md"],
            "Music": [base / "fl-companion" / "README.md"],
        }
        for folder in (project_docs, project_docs / "reference", product_docs):
            try:
                if folder.resolve() != folder:
                    continue
                paths = sorted(folder.glob("*.md"))
            except (OSError, RuntimeError):
                continue
            for path in paths:
                if path.name.startswith("."):
                    continue
                stem = path.stem.upper()
                if stem.startswith("FL_"):
                    domain = "Music"
                elif stem.startswith("GPU_"):
                    domain = "Video"
                elif stem == "CREATE":
                    domain = "Creative"
                elif stem == "MODEL3D":
                    domain = "3D"
                elif stem == "SKIN_STUDIO":
                    domain = "Skin Studio"
                elif stem in {"LEARNING_STORAGE", "ON_DEVICE", "SPEC", "KAIYOU_SELF", "LANGUAGE", "ROADMAP_BLUEPRINT"}:
                    domain = "Knowledge"
                elif stem in {"REGRESSION", "WINDOWS"}:
                    domain = "Verification"
                elif stem[:2].isdigit():
                    domain = "Handoff"
                else:
                    domain = "Suite guides" if folder in (project_docs, project_docs / "reference") else "Creative"
                groups.setdefault(domain, []).append(path)
        return groups

    def set_state(self, name, state, task):
        with self.lock:
            if self.states.get(name, ())[:2] == (state, task):
                return
            self.states.pop(name, None)
            self.states[name] = (state, task, time.time())
            if len(self.states) > MAX_JOBS:
                for old, (status, _, _) in self.states.items():
                    if status != "running" and old != name:
                        del self.states[old]
                        break

    def reports(self):
        with self.lock:
            return [(name, state, task, max(0, int(time.time() - stamp)))
                    for name, (state, task, stamp) in reversed(self.states.items())]

    def _pending(self):
        store = self.service.store
        names = set()
        for domain, paths in self.plans().items():
            for path in paths:
                if self.stop.is_set() or not self.limit:
                    return
                name = f"{domain} · {path.stem.replace('_', ' ')}"
                if path.name == "README.md":
                    name = f"{domain} · {path.parent.name} README"
                try:
                    if path.resolve() != path or not path.is_file():
                        continue
                    info = path.stat()
                except (OSError, RuntimeError):
                    continue
                if name in names:
                    name = f"{name} ({path.parent.name})"
                names.add(name)
                if info.st_size > MAX_GUIDE_BYTES:
                    self.set_state(name, "blocked", "Guide exceeds the 1 MiB indexing limit")
                    continue
                key = "guide-empty:" + str(path)
                if store.file_mtime(str(path)) == info.st_mtime or store.kv_get(key) == str(info.st_mtime_ns):
                    continue
                yield name, path, info, key

    def _index(self, job):
        name, path, info, empty_key = job
        if self.stop.is_set() or not self.limit:
            self.set_state(name, "queued", "Paused in hub settings")
            return
        self.set_state(name, "running", "Indexing " + path.name)
        try:
            if path.resolve() != path:
                self.set_state(name, "blocked", "Guide moved outside its original path")
                return
            with path.open("rb") as source:
                data = source.read(MAX_GUIDE_BYTES + 1)
                if len(data) > MAX_GUIDE_BYTES or _fingerprint(os.fstat(source.fileno())) != _fingerprint(info):
                    self.set_state(name, "queued", "Guide changed while being read")
                    return
            chunks = brain.chunk_text(data.decode("utf-8-sig"))
            with self._commit_lock:
                if self.stop.is_set() or not self.limit:
                    self.set_state(name, "queued", "Paused in hub settings")
                    return
                if path.resolve() != path or _fingerprint(path.stat()) != _fingerprint(info):
                    self.set_state(name, "queued", "Guide changed before indexing")
                    return
                store = self.service.store
                previous = store.file_mtime(str(path))
                updated = previous != info.st_mtime and bool(chunks or previous is not None)
                if updated:
                    store.replace_file_chunks(str(path), info.st_mtime, chunks)
                if not chunks:
                    store.kv_set(empty_key, str(info.st_mtime_ns))
            if updated:
                self.service.brain.log_activity(name, "Updated local guide" if chunks else "Cleared empty local guide")
                learn.note("knowledge", "index", kind=name, size=1)
            self.set_state(name, "done", "Guide indexed" if chunks else "Guide is empty")
        except Exception as exc:
            self.set_state(name, "blocked", "Indexing failed: " + type(exc).__name__)

    def _cycle(self):
        if self.stop.is_set() or not self.limit or not polite.ok_to_work()[0]:
            return
        with BATCH_GATE, _index_lease(self.service.store.path) as acquired:
            if not acquired:
                return
            pending = iter(self._pending())
            batch = deque()
            with ThreadPoolExecutor(max_workers=FILE_WORKERS, thread_name_prefix="guide",
                                    initializer=polite.background_thread) as pool:
                active = set()
                while not self.stop.is_set():
                    ok, reason = polite.ok_to_work() if self.limit else (False, "Paused in hub settings")
                    if self.stop.is_set():
                        return
                    if not ok:
                        for name, *_ in batch:
                            self.set_state(name, "queued", reason)
                        return
                    if not batch and not active:
                        for job in pending:
                            batch.append(job)
                            self.set_state(job[0], "queued", "Waiting for a guide worker")
                            if len(batch) >= self.limit:
                                break
                        if not batch:
                            return
                    while batch and len(active) < self.parallelism:
                        active.add(pool.submit(self._index, batch.popleft()))
                    if active:
                        done, active = wait(active, return_when=FIRST_COMPLETED)
                        for future in done:
                            future.result()

    def cycle(self):
        if self._cycle_lock.acquire(blocking=False):
            try:
                self._cycle()
            finally:
                self._cycle_lock.release()

    def run(self):
        while not self.stop.is_set():
            self.wake.clear()
            try:
                self.cycle()
            except Exception as exc:
                self.service.brain.log_activity("Index", type(exc).__name__)
            self.wake.wait(60)

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.thread.is_alive():
            self.thread.join(timeout=4)
