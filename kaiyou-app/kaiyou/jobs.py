"""One queue for KaiYou's heavy AI jobs: pictures (/image), video (/makevideo) and 3D (/model3d, Blender).

  /jobs                         list jobs: id, kind, state, priority, progress
  /jobs pause <id>              pause (a queued job waits its turn out; a running one stops at its next step)
  /jobs resume <id>
  /jobs cancel <id>             a queued job is dropped; a running image or video job is stopped (its worker process
                                is ended and the next job starts a fresh one); a 3D job stops after the current
                                Blender run
  /jobs priority <id> high|normal|low
  /jobs clear                   forget finished, cancelled and not-run jobs

How it works: a command wraps its work in `submit_run(kind, title, cmd, factory)`, which returns a generator of the
same text pieces the command streamed before. The job takes its place in the queue when the generator is first
iterated, waits until it is the best waiting job (priority, then first come) and nothing else is running, waits again
while polite mode says the PC is busy (a game, FL Studio or another DAW, battery), then runs in the caller's thread.
One heavy job runs at a time. The GPU work itself happens in the generation worker process (kaiyou/genworker.py).

Jobs survive nothing fancy: the queue is saved to data/jobs.json, and after a restart jobs that had not finished are
listed as "not run" with the command to type again. Nothing is silently lost, nothing re-runs by itself.
"""
import json
import os
import re
import threading
import time
from types import SimpleNamespace

from kaiyou import config
from kaiyou.replies import reply as _r

COMMANDS = {"jobs": {"usage": "/jobs [pause|resume|cancel <id> | priority <id> high|normal|low | clear]",
                     "desc": "Show and control the picture, video and 3D job queue", "group": "Create"}}

PRIORITIES = {"high": 2, "normal": 1, "low": 0}
PRIO_NAME = {v: k for k, v in PRIORITIES.items()}
ACTIVE = ("queued", "running", "waiting", "paused")
FINISHED = ("done", "failed", "cancelled", "not run")
KEEP = 60                 # finished jobs kept in the list and the file
STALE_SECONDS = 30        # a queued job whose generator nobody iterates any more is ignored
POLITE_MAX_WAIT = 1800


class Job:
    def __init__(self, jid, kind, title, cmd="", priority="normal", polite=True):
        self.id, self.kind, self.title, self.cmd = jid, kind, title, cmd
        self.priority = PRIORITIES.get(priority, 1)
        self.polite = polite
        self.state = "queued"
        self.paused = False
        self.cancel = False
        self.progress = ""
        self.percent = None
        self.note = ""
        self.created = time.time()
        self.started = self.finished = None
        self.seen = time.time()

    def to_dict(self):
        return {"id": self.id, "kind": self.kind, "title": self.title, "cmd": self.cmd, "priority": self.priority,
                "state": self.state, "note": self.note, "created": self.created, "started": self.started,
                "finished": self.finished}

    @property
    def shown_state(self):
        return "paused" if self.paused and self.state in ("running", "queued", "waiting") else self.state


class JobQueue:
    def __init__(self, path=None, busy_fn=None, clock=time.time, poll=0.5, polite_poll=5.0):
        self.path = os.path.abspath(path or config.path("data", "jobs.json"))
        self.busy_fn = busy_fn
        self.clock = clock
        self.poll, self.polite_poll = poll, polite_poll
        self.polite_max_wait = POLITE_MAX_WAIT
        self.cond = threading.Condition()
        self.jobs = {}
        self.running = None
        self._next = 1
        self._load()

    # -- persistence --------------------------------------------------
    def _load(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError, RecursionError):
            return
        if not isinstance(data, dict):
            return
        next_id = data.get("next_id")
        if type(next_id) is int and next_id > 0:
            self._next = next_id
        rows = data.get("jobs")
        if not isinstance(rows, list):
            return
        for d in rows:
            if not isinstance(d, dict):
                continue
            try:
                j = Job(int(d["id"]), d.get("kind", "?"), d.get("title", ""), d.get("cmd", ""))
                j.priority = int(d.get("priority", 1))
            except (KeyError, TypeError, ValueError, OverflowError):
                continue
            j.state, j.note = d.get("state", "done"), d.get("note", "")
            if (j.id < 1 or j.state not in ACTIVE + FINISHED
                    or not all(isinstance(field, str) for field in (j.kind, j.title, j.cmd, j.note))):
                continue
            j.created, j.started, j.finished = d.get("created", 0), d.get("started"), d.get("finished")
            if j.state in ACTIVE:
                j.note = ("KaiYou was closed while this was running" if j.state == "running"
                          else "KaiYou was closed before this ran")
                j.state, j.finished = "not run", j.finished or self.clock()
            self.jobs[j.id] = j
            self._next = max(self._next, j.id + 1)

    def _save(self):
        try:
            done = sorted((j for j in self.jobs.values() if j.state in FINISHED), key=lambda j: j.id)
            for j in done[:-KEEP]:
                self.jobs.pop(j.id, None)
            data = {"next_id": self._next, "jobs": [j.to_dict() for j in sorted(self.jobs.values(), key=lambda j: j.id)]}
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=1)
            os.replace(tmp, self.path)
        except OSError:
            pass   # the queue works without its file

    # -- scheduling ---------------------------------------------------
    def _best(self):
        now = self.clock()
        waiting = [j for j in self.jobs.values()
                   if j.state == "queued" and not j.paused and not j.cancel and now - j.seen < STALE_SECONDS]
        return min(waiting, key=lambda j: (-j.priority, j.id)) if waiting else None

    def _ahead(self, job):
        return len([j for j in self.jobs.values() if j is not job and (j.state in ("running", "waiting") or (
            j.state == "queued" and not j.paused and (-j.priority, j.id) < (-job.priority, job.id)))])

    def _busy(self):
        fn = self.busy_fn
        if fn is None:
            try:
                from kaiyou import create
                fn = create.busy_reason
            except Exception:
                return None
        try:
            return fn()
        except Exception:
            return None

    def _finish(self, job, state, note=""):
        with self.cond:
            job.state, job.finished = state, self.clock()
            if note:
                job.note = note
            if self.running is job:
                self.running = None
            self._save()
            self.cond.notify_all()

    # -- the generator a command returns ------------------------------
    def submit_run(self, kind, title, cmd, factory, priority="normal", polite=True):
        """factory() -> generator, str or dict (a command result). Returns a generator of text pieces."""
        return self._run(kind, title, cmd, factory, priority, polite)

    def _run(self, kind, title, cmd, factory, priority, polite):
        with self.cond:
            job = Job(self._next, kind, (title or "").strip()[:80], cmd, priority, polite)
            job.created = job.seen = self.clock()
            self._next += 1
            self.jobs[job.id] = job
            self._save()
            self.cond.notify_all()
        told, ticket = False, None
        hw_lease, slice_env = None, {}
        try:
            # 1. wait for our turn
            while True:
                with self.cond:
                    job.seen = self.clock()
                    if job.cancel:
                        break
                    if self.running is None and self._best() is job and not job.paused:
                        job.state, self.running = "waiting", job
                        break
                    ahead = self._ahead(job)
                    self.cond.wait(self.poll)
                if not told:
                    told = True
                    yield f"Queued as job {job.id} ({ahead} ahead). `/jobs` shows the queue.\n"
            if job.cancel:
                self._finish(job, "cancelled", "cancelled while waiting")
                yield f"Job {job.id} cancelled.\n"
                return
            # 2. polite gate: games, FL Studio / DAWs, battery
            waited, said = 0.0, None
            while job.polite and not job.cancel:
                why = self._busy()
                if not why:
                    break
                if why != said:
                    said = why
                    job.progress = f"waiting: {why}"
                    yield f"Job {job.id} is waiting: {why}.\n"
                if waited >= self.polite_max_wait:
                    self._finish(job, "failed", "the PC stayed busy")
                    yield "Stopped waiting: the PC stayed busy. Try again when the game / FL Studio is closed.\n"
                    return
                with self.cond:
                    self.cond.wait(self.polite_poll)
                waited += self.polite_poll
                job.seen = self.clock()
            self._checkpoint(job)
            # 3. the one heavy slot, shared with work plans, the compute fabric and the agents
            from kaiyou import slices
            said = None
            while not job.cancel and (ticket := slices.acquire(f"job:{job.id}")) is None:
                if said != (said := slices.busy()) and said:
                    job.progress = f"waiting: {said} is using the PC"
                    yield f"Job {job.id} is waiting: {said} is using the PC.\n"
                with self.cond:
                    self.cond.wait(self.poll)
                job.seen = self.clock()
            if job.cancel:
                self._finish(job, "cancelled", "cancelled while waiting")
                yield f"Job {job.id} cancelled.\n"
                return
            # 3b. the imaginary-hardware layer: rent a slice of the real machine for this job before it runs.
            # The lease is recorded in the shared route log so `/hw` and `/studio` show real jobs, and its
            # thread caps are given to the generation worker process for the duration of the job.
            hw_lease = None
            try:
                from kaiyou import hardware_layer as HL
                cores = max(1, (os.cpu_count() or 4) // 2)
                device = HL.Device(cores=cores, ram_mb=2048, seconds=int(self.polite_max_wait) + 3600)
                # the polite gate just checked the owner's activity, so reuse that answer instead of sampling
                # the whole machine again (a full sample costs about a second)
                try:
                    import psutil
                    ram_free = int(psutil.virtual_memory().available // (1024 * 1024))
                except Exception:
                    ram_free = 8192
                try:
                    from kaiyou import polite
                    on_bat = bool(polite.on_battery())
                except Exception:
                    on_bat = False
                sample = SimpleNamespace(cores=os.cpu_count() or 4, ram_free_mb=ram_free, busy=bool(said),
                                         on_battery=on_bat)
                hw_lease = HL.lease(device, sample=sample, author="job", want="now")
                if hw_lease.held:
                    job.note = (job.note + " | " if job.note else "") + f"slice: {device}"
                    slice_env = HL.env_for(device, tool="genworker")
                else:
                    job.note = (job.note + " | " if job.note else "") + f"slice: {hw_lease.status} ({hw_lease.reason})"
                    slice_env = {}
            except Exception:
                hw_lease, slice_env = None, {}
            if slice_env:
                try:
                    from kaiyou import genclient
                    genclient.get_client().env_extra = dict(slice_env)
                except Exception:
                    pass
            with self.cond:
                job.state, job.started = "running", self.clock()
                self._save()
            # 4. run it
            out = factory()
            if isinstance(out, dict):
                out = [out.get("text", "")]
            elif isinstance(out, str):
                out = [out]
            try:
                for piece in out:
                    if isinstance(piece, str):
                        self._progress(job, piece)
                    yield piece
                    self._checkpoint(job)
                    if job.cancel:
                        break
            finally:
                close = getattr(out, "close", None)
                if close:
                    close()
            if job.cancel:
                self._finish(job, "cancelled", "cancelled by you")
                yield f"\nJob {job.id} cancelled.\n"
            else:
                self._finish(job, "done")
        except GeneratorExit:
            if job.state in ACTIVE:
                self._finish(job, "cancelled", "the output was closed")
            raise
        except Exception as e:
            if job.cancel:   # the cancel itself stopped the work (the worker was ended): that is not a failure
                self._finish(job, "cancelled", "cancelled by you")
                yield f"\nJob {job.id} cancelled.\n"
                return
            self._finish(job, "failed", f"{type(e).__name__}: {e}"[:200])
            raise
        finally:
            if ticket is not None:
                slices.release(ticket)
            if hw_lease is not None:
                try:
                    from kaiyou import hardware_layer as HL
                    HL.release(hw_lease, author="job")
                except Exception:
                    pass
            if slice_env:
                try:
                    from kaiyou import genclient
                    genclient.get_client().env_extra = {}
                except Exception:
                    pass
            with self.cond:
                if job.state in ACTIVE:   # any other way out: never leave the slot taken
                    job.state = "failed"
                    job.finished = self.clock()
                    job.note = job.note or "ended unexpectedly"
                if self.running is job:
                    self.running = None
                self._save()
                self.cond.notify_all()

    def _checkpoint(self, job):
        """Block while the job is paused (cancel wakes it)."""
        with self.cond:
            while job.paused and not job.cancel:
                self.cond.wait(self.poll)

    @staticmethod
    def _progress(job, text):
        line = (text.strip().splitlines() or [""])[-1]
        if line:
            job.progress = line[:80]
        m = re.search(r"(\d+)/(\d+)", line)
        if m and int(m.group(2)):
            job.percent = int(100 * int(m.group(1)) / int(m.group(2)))

    # -- control ------------------------------------------------------
    def get(self, jid):
        return self.jobs.get(int(jid))

    def pause(self, jid):
        with self.cond:
            j = self.get(jid)
            if j is None or j.state not in ACTIVE:
                return None
            j.paused = True
            self._save()
            self.cond.notify_all()
            return j

    def resume(self, jid):
        with self.cond:
            j = self.get(jid)
            if j is None or j.state not in ACTIVE:
                return None
            j.paused = False
            self.cond.notify_all()
            return j

    def cancel_job(self, jid):
        with self.cond:
            j = self.get(jid)
            if j is None or j.state not in ACTIVE:
                return None
            j.cancel = True
            j.paused = False
            if j.state == "queued":
                j.state, j.finished, j.note = "cancelled", self.clock(), "cancelled while waiting"
            self._save()
            self.cond.notify_all()
            return j

    def set_priority(self, jid, name):
        with self.cond:
            j = self.get(jid)
            if j is None or name not in PRIORITIES:
                return None
            j.priority = PRIORITIES[name]
            self._save()
            self.cond.notify_all()
            return j

    def clear(self):
        with self.cond:
            gone = [j.id for j in self.jobs.values() if j.state in FINISHED]
            for i in gone:
                del self.jobs[i]
            self._save()
            return len(gone)

    def cancel_requested(self):
        j = self.running
        return bool(j and j.cancel)

    def note_progress(self, text):
        j = self.running
        if j is not None:
            self._progress(j, text)

    def listing(self):
        with self.cond:
            return sorted(self.jobs.values(), key=lambda j: j.id)


# ------------------------------------------------------------------ module-level queue
_Q = {"home": None, "q": None}
_LOCK = threading.Lock()


def get_queue():
    """The shared queue; rebuilt when the data folder changes (tests set KAIYOU_HOME per test)."""
    with _LOCK:
        home = config.home()
        if _Q["q"] is None or _Q["home"] != home:
            _Q["q"], _Q["home"] = JobQueue(), home
        return _Q["q"]


def submit_run(kind, title, cmd, factory, priority="normal", polite=True):
    return get_queue().submit_run(kind, title, cmd, factory, priority, polite)


def cancel_requested():
    q = _Q["q"]
    return bool(q and q.cancel_requested())


def note_progress(text):
    q = _Q["q"]
    if q is not None:
        q.note_progress(text)


# ------------------------------------------------------------------ /jobs
def _age(j):
    t = (j.finished or time.time()) - (j.started or j.created)
    return f"{int(t)} s" if t < 120 else f"{int(t // 60)} min"


def table(q=None):
    q = q or get_queue()
    rows = q.listing()
    if not rows:
        return "No jobs yet. `/image`, `/makevideo` and `/model3d` jobs appear here."
    out = ["| Job | Kind | State | Priority | Progress | What |", "|---|---|---|---|---|---|"]
    for j in rows:
        prog = j.progress if j.state in ("running", "waiting") else j.note
        if j.percent is not None and j.state == "running":
            prog = f"{j.percent}% - {prog}"
        out.append(f"| {j.id} | {j.kind} | {j.shown_state} | {PRIO_NAME.get(j.priority, 'normal')} | "
                   f"{(prog or '').replace('|', '/')[:60]} | {j.title.replace('|', '/')[:40]} |")
    nr = [j for j in rows if j.state == "not run"]
    text = "\n".join(out)
    if nr:
        text += "\n\nNot run (KaiYou was closed first); type the command again to run them:\n" + \
            "\n".join(f"- job {j.id}: `{j.cmd}`" for j in nr if j.cmd)
    return text + "\n\n`/jobs pause|resume|cancel <id>`, `/jobs priority <id> high|normal|low`, `/jobs clear`"


def run(name, args=""):
    if name != "jobs":
        return _r(f"Unknown command /{name}")
    q = get_queue()
    words = (args or "").split()
    if not words:
        return _r(table(q))
    sub = words[0].lower()
    if sub == "clear":
        n = q.clear()
        return _r(f"Cleared {n} finished job(s).")
    if sub in ("pause", "resume", "cancel", "priority"):
        need = 3 if sub == "priority" else 2
        if len(words) < need or not words[1].isdecimal():
            return _r("Usage: " + COMMANDS["jobs"]["usage"])
        try:
            jid = int(words[1])
        except ValueError:
            return _r("Usage: " + COMMANDS["jobs"]["usage"])
        if sub == "priority":
            if words[2].lower() not in PRIORITIES:
                return _r("Priority is high, normal or low.")
            j = q.set_priority(jid, words[2].lower())
            return _r(f"Job {words[1]} is now {words[2].lower()} priority." if j else f"No job {words[1]}.")
        j = getattr(q, "cancel_job" if sub == "cancel" else sub)(jid)
        if j is None:
            return _r(f"No active job {words[1]}. `/jobs` lists them.")
        if sub == "pause":
            return _r(f"Job {j.id} is paused" + (" and stops at its next step." if j.state == "running" else "."))
        if sub == "resume":
            return _r(f"Job {j.id} continues.")
        return _r(f"Job {j.id} is being cancelled." if j.state == "running" else f"Job {j.id} cancelled.")
    return _r("Usage: " + COMMANDS["jobs"]["usage"])
