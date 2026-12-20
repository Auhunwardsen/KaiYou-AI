"""KaiYou's side of the generation worker: start it, talk to it, watch it, and guard its memory use.

  WorkerClient   starts `python -m kaiyou.genworker <port>`, sends requests, relays progress, and is the watchdog:
                 a dead worker (crash, driver fault, killed for memory) or a silent one (no progress message for
                 `worker_hang_seconds`, default 15 minutes) becomes a plain error with a clear message; the dead
                 process is cleaned up and the next request starts a fresh worker. KaiYou itself never goes down.
  RemoteEngine   the same methods as kaiyou.create.Engine (t2i, i2i, decode_full, unload) but run in the worker.
  GuardedEngine  wraps either engine with the VRAM watchdog (kaiyou/vramwatch.py): check free memory, step down,
                 retry once on a real out-of-memory error, remember what worked.
  get_engine()   what kaiyou.create uses: a GuardedEngine around a RemoteEngine (setting `worker` = process, the
                 default) or around the in-process Engine (`worker` = inprocess, or KAIYOU_GEN_WORKER=inprocess).
"""
import itertools
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from kaiyou import config, owned, vramwatch

IS_WIN = sys.platform == "win32"
NO_WINDOW = 0x08000000 if IS_WIN else 0
START_TIMEOUT = 120
DEFAULT_HANG = 900


class WorkerError(RuntimeError):
    """The worker could not finish a request; str() is a message for the user."""
    maybe_oom = False


class WorkerCrashed(WorkerError):
    pass


class WorkerHung(WorkerError):
    pass


class WorkerOOM(WorkerError):
    maybe_oom = True


class JobCancelled(WorkerError):
    pass


def exit_text(code):
    """Plain words for a process exit code."""
    if code is None:
        return "stopped"
    if code < 0:
        sig = -code
        names = {9: "killed (usually by the system when memory ran out)", 11: "crashed (segmentation fault, often a GPU "
                 "driver fault)", 6: "aborted", 15: "stopped"}
        return names.get(sig, f"ended by signal {sig}")
    if code & 0xFFFFFFFF in (0xC0000005, 0xC0000409, 0xC000001D):
        return f"crashed (error 0x{code & 0xFFFFFFFF:08X}, often a GPU driver fault)"
    return f"exited with code {code}"


def _kind_oom(code):
    return code == -9 or (code is not None and code & 0xFFFFFFFF == 0xC0000017)  # killed / no memory


def _cancel_requested():
    try:
        from kaiyou import jobs
        return jobs.cancel_requested()
    except Exception:
        return False


def _note_progress(text):
    try:
        from kaiyou import jobs
        jobs.note_progress(text)
    except Exception:
        pass


class WorkerClient:
    """One worker process, one request at a time."""

    def __init__(self, module="kaiyou.genworker", extra_paths=(), hang_seconds=None, idle_minutes=10,
                 start_timeout=START_TIMEOUT, cancel_fn=None):
        self.module, self.extra_paths = module, list(extra_paths)
        self.hang_seconds = hang_seconds or DEFAULT_HANG
        self.idle_minutes = idle_minutes
        self.start_timeout = start_timeout
        self.cancel_fn = cancel_fn or _cancel_requested
        self.proc = None
        self.conn = None
        self.pid = None
        self.starts = 0
        self.last_message = ""     # last progress line, for /jobs
        self.last_activity = 0.0
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self.env_extra = {}        # extra environment (e.g. slice thread caps) for the worker process
        self._log = os.path.join(config.home(), "data", "genworker.log")

    # -- process life -------------------------------------------------
    def alive(self):
        return self.proc is not None and self.proc.poll() is None and self.conn is not None

    def _env(self, key):
        env = dict(os.environ)
        here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # folder that holds the kaiyou package
        env["PYTHONPATH"] = os.pathsep.join([here] + self.extra_paths + [p for p in sys.path if p and os.path.isdir(p)])
        env["KAIYOU_GENWORKER_KEY"] = key.hex()
        env["KAIYOU_GENWORKER_IDLE"] = str(float(self.idle_minutes))
        env["PYTHONUNBUFFERED"] = "1"
        for k, v in (self.env_extra or {}).items():
            env[str(k)] = str(v)
        return env

    def _tail(self, n=3):
        try:
            with open(self._log, "r", encoding="utf-8", errors="replace") as f:
                lines = [ln.strip() for ln in f.read().splitlines() if ln.strip()]
            return " | ".join(lines[-n:])[-400:]
        except OSError:
            return ""

    def start(self):
        from multiprocessing.connection import Listener
        key = secrets.token_bytes(16)
        os.makedirs(os.path.dirname(self._log), exist_ok=True)
        listener = Listener(("127.0.0.1", 0), authkey=key)
        port = listener.address[1]
        kw = {"creationflags": NO_WINDOW} if IS_WIN else {}
        logf = open(self._log, "wb")
        try:
            proc = subprocess.Popen([sys.executable, "-u", "-m", self.module, str(port)], env=self._env(key),
                                    stdin=subprocess.DEVNULL, stdout=logf, stderr=subprocess.STDOUT, **kw)
        except OSError as e:
            listener.close()
            raise WorkerCrashed(f"The generation worker could not start: {e}") from None
        finally:
            logf.close()
        box = {}

        def accept():
            try:
                box["conn"] = listener.accept()
            except Exception as e:   # authkey mismatch, closed listener
                box["err"] = e
        t = threading.Thread(target=accept, daemon=True)
        t.start()
        end = time.time() + self.start_timeout
        while t.is_alive() and time.time() < end and proc.poll() is None:
            t.join(0.1)
        if "conn" not in box:
            code = proc.poll()
            self._kill(proc)
            try:
                listener.close()
            except Exception:
                pass
            raise WorkerCrashed("The generation worker did not start" +
                                (f" (it {exit_text(code)})" if code is not None else " in time") +
                                (f": {self._tail()}" if self._tail() else "") + ". KaiYou is fine; try again.")
        listener.close()
        owned.track(proc)
        self.proc, self.conn = proc, box["conn"]
        self.starts += 1
        try:   # the worker's first message says it is ready
            if self.conn.poll(self.start_timeout):
                self.conn.recv()
        except (EOFError, OSError):
            pass
        self.pid = proc.pid
        self.last_activity = time.time()

    @staticmethod
    def _kill(proc):
        if proc is None:
            return
        try:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
        except Exception:
            pass

    def _reset(self):
        self._kill(self.proc)
        try:
            if self.conn is not None:
                self.conn.close()
        except Exception:
            pass
        self.proc = self.conn = self.pid = None

    def _ensure(self):
        if self.proc is not None and self.proc.poll() is not None:   # left on its own (idle exit) or died between jobs
            self._reset()
        if self.proc is None:
            self.start()

    def stop(self):
        """Ask the worker to unload and exit (app shutdown, or /create unload when nothing runs)."""
        with self._lock:
            if self.proc is None:
                return
            try:
                if self.conn is not None and self.proc.poll() is None:
                    self.conn.send({"op": "exit"})
                    self.proc.wait(timeout=5)
            except Exception:
                pass
            self._reset()

    # -- requests -----------------------------------------------------
    def request(self, op, payload=None, on_progress=None, hang_seconds=None, poll=0.2):
        with self._lock:
            self._ensure()
            rid = next(self._ids)
            msg = {"id": rid, "op": op, "payload": payload or {}}
            try:
                self.conn.send(msg)
            except (OSError, EOFError, ValueError):   # it exited just now (idle) - start another and send again
                self._reset()
                self._ensure()
                self.conn.send(msg)
            hang = hang_seconds or self.hang_seconds
            last = time.time()
            while True:
                try:
                    ready = self.conn.poll(poll)
                except (OSError, EOFError, ValueError):
                    ready = True
                if ready:
                    try:
                        m = self.conn.recv()
                    except (EOFError, OSError, ValueError):
                        raise self._crashed(op) from None
                    last = time.time()
                    self.last_activity = last
                    if m.get("type") == "bye":
                        self._reset()
                        raise WorkerCrashed("The generation worker had just left after sitting idle; please run it again.")
                    if m.get("id") != rid:
                        continue
                    kind = m.get("type")
                    if kind == "progress":
                        self.last_message = m.get("text", "")
                        _note_progress(self.last_message)
                        if on_progress:
                            on_progress(self.last_message)
                    elif kind == "result":
                        return m.get("value")
                    elif kind == "error":
                        cls = WorkerOOM if m.get("kind") == "oom" else WorkerError
                        raise cls(m.get("message") or m.get("exc") or "the worker reported an error")
                elif self.proc.poll() is not None:
                    raise self._crashed(op)
                # checked on every turn, also while messages keep arriving
                if self.cancel_fn and self.cancel_fn():
                    self._reset()
                    raise JobCancelled("Cancelled. The worker was stopped; the next job starts a fresh one.")
                if time.time() - last > hang:
                    self._reset()
                    raise WorkerHung(f"The generation worker stopped answering for {int(hang)} s (no progress), so "
                                     "KaiYou stopped it. A GPU driver hang or a model too big for this PC can cause "
                                     "this. Your next job starts a fresh worker.")

    def _crashed(self, op):
        try:
            self.proc.wait(timeout=5)
        except Exception:
            pass
        code = self.proc.poll() if self.proc is not None else None
        tail = self._tail()
        self._reset()
        text = (f"The generation worker {exit_text(code)} while working ({op}). KaiYou is fine and still running; the "
                "next job starts a fresh worker." + (f" Last output: {tail}" if tail else ""))
        err = WorkerCrashed(text)
        err.maybe_oom = _kind_oom(code)
        err.exit_code = code
        return err


# ------------------------------------------------------------------ shared client
_CLIENT = [None]
_CLIENT_LOCK = threading.Lock()


def get_client(prof=None):
    with _CLIENT_LOCK:
        if _CLIENT[0] is None:
            prof = prof or {}
            _CLIENT[0] = WorkerClient(hang_seconds=int(prof.get("worker_hang_seconds") or DEFAULT_HANG),
                                      idle_minutes=int(prof.get("idle_unload_minutes", 10)))
        return _CLIENT[0]


def shutdown():
    with _CLIENT_LOCK:
        c, _CLIENT[0] = _CLIENT[0], None
    if c is not None:
        c.stop()


def worker_mode(prof=None):
    """'process' (default) or 'inprocess'. KAIYOU_GEN_WORKER overrides the setting (tests, debugging)."""
    env = os.environ.get("KAIYOU_GEN_WORKER", "").strip().lower()
    if env in ("process", "inprocess"):
        return env
    return (prof or {}).get("worker", "process")


# ------------------------------------------------------------------ the engines
class RemoteEngine:
    """Engine interface (see kaiyou.create.Engine) implemented by the worker process."""

    def __init__(self, client=None):
        self.client = client or get_client()
        self.pipes = {}              # mirrors what the worker reports, so create.on_idle can ask
        self.last_used = 0.0
        self.progress = None
        self._loaded = []
        self._starts = -1

    def _call(self, op, prof, payload):
        payload = dict(payload, prof=prof)
        value = self.client.request(op, payload, hang_seconds=int(prof.get("worker_hang_seconds") or 0) or None,
                                    on_progress=self.progress)
        self.last_used = time.time()
        if isinstance(value, dict) and "loaded" in value:
            self._loaded, self._starts = value["loaded"], self.client.starts
            self.pipes = {m: True for k, m, _ in self._loaded if k == "image"}
        return value

    def is_loaded(self, key, prof):
        from kaiyou import create
        if not self.client.alive() or self._starts != self.client.starts:
            return False   # the worker was restarted since: nothing is loaded
        sig = list(create.Engine.signature(prof))
        return any(k == "image" and m == key and list(s or ()) == sig for k, m, s in self._loaded)

    def t2i(self, key, prof, prompt, seeds, size, steps):
        v = self._call("t2i", prof, {"key": key, "prompt": prompt, "seeds": list(seeds), "size": tuple(size),
                                     "steps": steps})
        return v["drafts"]

    def decode_full(self, key, prof, draft):
        if draft.get("latent") is None:
            return draft["image"]
        return self._call("decode", prof, {"key": key, "token": draft["latent"]})["image"]

    def i2i(self, key, prof, prompt, image, seed, steps, strength):
        v = self._call("i2i", prof, {"key": key, "prompt": prompt, "image": image, "seed": seed, "steps": steps,
                                     "strength": strength})
        return v["image"], v["nsfw"]

    def unload(self):
        if not self.client.alive():
            self.pipes = {}
            return 0
        v = self.client.request("unload", {})
        self.pipes, self._loaded = {}, []
        return int((v or {}).get("unloaded", 0))


class GuardedEngine:
    """The VRAM watchdog around any engine. Same interface; `take_notes()` hands back what it changed."""

    def __init__(self, inner, free_fn=None):
        self.inner = inner
        self.free_fn = free_fn or vramwatch.free_vram_gb
        self.notes = []
        self.last_decision = None

    # idle handling in create.on_idle looks at these
    @property
    def pipes(self):
        return self.inner.pipes

    @property
    def last_used(self):
        return self.inner.last_used

    def unload(self):
        return self.inner.unload()

    def take_notes(self):
        n, self.notes = self.notes, []
        return n

    def _guarded(self, kind, key, prof, size, call, frames=None):
        """call(prof, size) -> result, run under the watchdog."""
        watch = prof.get("vram_watch", True)
        free = self.free_fn(prof) if watch else None
        loaded = bool(getattr(self.inner, "is_loaded", lambda k, p: False)(key, prof))
        start = vramwatch.learned_start(prof, key, free is not None) if watch else ()
        dec = vramwatch.plan(prof, kind, key, size, free, frames=frames, loaded=loaded, start=start)
        if not dec.fits:
            raise vramwatch.VramError(dec.message)
        msg = vramwatch.describe(dec, size)
        if msg:
            self.notes.append(msg)
        mode = "plan"
        try:
            out = call(dec.prof, dec.size)
        except Exception as e:
            if not watch or not vramwatch.is_oom(e):
                raise
            nxt = vramwatch.one_more(dec, kind, key, frames)
            if nxt is None:
                raise vramwatch.VramError(
                    "The graphics card ran out of memory and there is nothing left to reduce (tried "
                    f"{dec.label}). Close other programs that use the GPU, or run `/create settings profile cpu`."
                ) from e
            self.notes.append("Ran out of graphics memory; trying again with " +
                              vramwatch.describe(nxt, size).split("using ", 1)[-1])
            try:
                out = call(nxt.prof, nxt.size)
            except Exception as e2:
                vramwatch.record(prof, key, nxt, "oom", ok=False)
                if vramwatch.is_oom(e2):
                    raise vramwatch.VramError(
                        f"Still out of graphics memory after stepping down to {nxt.label} at "
                        f"{nxt.size[0]}x{nxt.size[1]}. Close other programs that use the GPU, or run "
                        "`/create settings profile cpu`.") from e2
                raise
            dec, mode = nxt, "oom"
        self.last_decision = dec
        if dec.steps:
            vramwatch.record(prof, key, dec, mode)
        return out

    def t2i(self, key, prof, prompt, seeds, size, steps):
        return self._guarded("image", key, prof, size, lambda p, sz: self.inner.t2i(key, p, prompt, seeds, sz, steps))

    def i2i(self, key, prof, prompt, image, seed, steps, strength):
        size = tuple(image.size)

        def call(p, sz):
            img = image if tuple(sz) == size else image.resize(tuple(sz))
            out, nsfw = self.inner.i2i(key, p, prompt, img, seed, steps, strength)
            if tuple(sz) != size:
                from PIL import Image
                out = out.resize(size, Image.LANCZOS)
            return out, nsfw
        return self._guarded("image", key, prof, size, call)

    def decode_full(self, key, prof, draft):
        return self.inner.decode_full(key, prof, draft)


_ENGINE = [None]


def make_engine(prof=None):
    """A guarded engine for the current mode."""
    if worker_mode(prof) == "inprocess":
        from kaiyou import create
        return GuardedEngine(create.Engine())
    return GuardedEngine(RemoteEngine(get_client(prof)))


# ------------------------------------------------------------------ video through the worker
class _PathFrame:
    def __init__(self, path):
        self.path = path

    def save(self, dest):
        shutil.copyfile(self.path, dest)


class FrameList(list):
    def __init__(self, paths, folder):
        super().__init__(_PathFrame(p) for p in paths)
        self.folder = folder

    def cleanup(self):
        shutil.rmtree(self.folder, ignore_errors=True)


def remote_video_factory(model, prof, progress):
    """pipeline_factory for videogen.generate_video that runs in the worker (same call shape as the in-process one)."""
    client = get_client(prof)

    def run(image, prompt, width, height, frames, fps, steps, seed):
        outdir = tempfile.mkdtemp(prefix="kaiyou_wframes_")
        try:
            v = client.request("video", {"model": model, "prof": prof, "image": image, "prompt": prompt, "width": width,
                                         "height": height, "frames": frames, "fps": fps, "steps": steps, "seed": seed,
                                         "outdir": outdir}, on_progress=progress,
                               hang_seconds=int(prof.get("worker_hang_seconds") or 0) or None)
        except BaseException:
            shutil.rmtree(outdir, ignore_errors=True)
            raise
        return FrameList(v["frames"], outdir)
    return run
