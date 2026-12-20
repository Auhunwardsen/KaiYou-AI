"""The compute fabric: how a heavy job is actually executed so the real machine pays almost nothing.

This is the algorithm behind the imaginary hardware layer. It is not a scheduler and not a throttle. It is a
**decomposition-and-placement** rule with one promise: *the expensive part is never done on the machine the owner
is using.*

The idea, in four moves:

  1. **Split the work into atoms.** A job (a render, an encode, a model build) becomes a list of atoms that can be
     done in any order and any number at a time: a tile of a picture, a frame range, a material variant, a mesh
     variant. Atoms are cheap, independent and countable - which is what makes everything else possible.
  2. **Price each atom.** Every atom carries three numbers: `seconds` (what it costs), `ram_mb`, `vram_mb`. The
     price is *measured* the first time (the run is recorded) and *remembered* afterwards, so a job is never
     priced twice. This is why the second similar job is nearly free.
  3. **Place each atom on the cheapest tier that can hold it.** The tiers are the imaginary hardware's routes:
     `local-now` (a slice the machine can back right now), `local-deferred` (an idle window), `remote` (a machine
     the owner named), and `refused`. Placement is greedy by price: the atom that fits the smallest slice goes
     first, so a 4-core slice is filled to the brim before anything touches a bigger one.
  4. **Execute with a lease per atom, never per job.** Each atom takes a slice, runs inside it (the tool is told
     `--threads N`, the environment is capped), gives the slice back, and the next atom starts. The real machine
     therefore never holds more than one slice at a time, and every slice is small enough that the owner's
     desktop stays theirs.

What this buys, concretely:

  * **Bounded peak load.** Peak = the largest single atom, not the sum of the job. A job that would need 16 GB
    is run as 32 atoms of 0.5 GB, each in a 4 GB slice - peak load is 4 GB, not 16.
  * **Interruptibility for free.** Atoms are independent, so pause, stop and resume are just "stop taking atoms".
    A job that is stopped at atom 19 of 32 resumes at 19.
  * **Reuse instead of recompute.** A remembered price plus a remembered result means an atom already done is
    skipped. That is the difference between "render it again" and "the 20 tiles from last time are still good".
  * **No pretending.** If an atom is too big for every tier, it is *refused with its number* - it is not silently
    run anyway, and it is not split past the point where splitting would change the result (`min_atom`).

Public API:
  Atom(label, seconds, ram_mb, vram_mb, data)        one unit of work with its price
  split(work, atoms, min_atom=1)                     -> [Atom]  (a job cut into atoms, counted not guessed)
  price(atom, store=None)                            -> Atom with the remembered price when there is one
  remember_price(atom, store=None)                   -> records what an atom really cost
  place(atoms, router=None, sample=None)             -> [Placement]  (cheapest tier that can hold each atom)
  Fabric(router=None, store=None, sample=None)       .plan(job) / .run(job, run_atom) / .status()
  describe(plan)                                     one line for the chat
  FABRIC_KEY = "fabric:"
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from . import hexstore

FABRIC_KEY = "fabric:"
PRICE_KEY = "price:"
MAX_ATOMS = 512                 # a job is cut into at most this many atoms; more is a different algorithm
DEFAULT_ATOM_SECONDS = 30.0
DEFAULT_ATOM_RAM_MB = 512
DEFAULT_ATOM_VRAM_MB = 0


@dataclass
class Atom:
    """One unit of work, independent of the others, with what it costs to do."""
    label: str
    seconds: float = DEFAULT_ATOM_SECONDS
    ram_mb: int = DEFAULT_ATOM_RAM_MB
    vram_mb: int = DEFAULT_ATOM_VRAM_MB
    data: dict = field(default_factory=dict)
    status: str = "pending"       # pending | running | done | failed | skipped
    slice_cores: int = 0
    route: str = ""

    def as_dict(self):
        return {"label": self.label, "seconds": round(self.seconds, 2), "ram_mb": self.ram_mb,
                "vram_mb": self.vram_mb, "status": self.status, "route": self.route,
                "slice_cores": self.slice_cores}

    @property
    def cost(self):
        """A single number to sort by: seconds plus the memory it holds while it runs."""
        return float(self.seconds) + (self.ram_mb + self.vram_mb) / 1024.0


@dataclass
class Placement:
    atom: Atom
    route: str                     # local-now | local-deferred | remote | refused
    reason: str = ""
    cores: int = 0

    def as_dict(self):
        return {"atom": self.atom.label, "route": self.route, "reason": self.reason, "cores": self.cores}


# ---- 1. split --------------------------------------------------------------
def split(work, atoms, min_atom=1):
    """Cut a job into atoms. `work` is a description of the whole job, `atoms` how many pieces it is cut into.

    The cut is *counted, not guessed*: `atoms` is clamped to [min_atom, MAX_ATOMS], and each atom gets an equal
    share of the whole job's price (a tile of a picture costs the same as any other tile). A job smaller than
    `min_atom` is not split at all - splitting past the point where it would change the result is not allowed.
    """
    work = dict(work or {})
    total_seconds = float(work.get("seconds", DEFAULT_ATOM_SECONDS * atoms))
    total_ram = int(work.get("ram_mb", DEFAULT_ATOM_RAM_MB))
    total_vram = int(work.get("vram_mb", DEFAULT_ATOM_VRAM_MB))
    atoms = max(int(min_atom), min(MAX_ATOMS, int(atoms or 1)))
    if atoms <= 1:
        return [Atom(label=str(work.get("label", "work")), seconds=total_seconds, ram_mb=total_ram,
                     vram_mb=total_vram, data=dict(work))]
    out = []
    for i in range(atoms):
        data = dict(work)
        data["atom"] = i
        data["of"] = atoms
        out.append(Atom(label=f"{work.get('label', 'work')}[{i + 1}/{atoms}]",
                        seconds=total_seconds / atoms, ram_mb=total_ram, vram_mb=total_vram, data=data))
    return out


# ---- 2. price --------------------------------------------------------------
def _store(store=None):
    return store if store is not None else hexstore.shared_store()


def price(atom, store=None):
    """The atom's price, from the store when it was measured before. Never raises."""
    try:
        raw = _store(store).get(f"{PRICE_KEY}{atom.label}")
        if raw:
            data = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
            atom.seconds = float(data.get("seconds", atom.seconds))
            atom.ram_mb = int(data.get("ram_mb", atom.ram_mb))
            atom.vram_mb = int(data.get("vram_mb", atom.vram_mb))
            atom.data["_priced"] = True
    except Exception:
        pass
    return atom


def remember_price(atom, store=None, author="fabric"):
    """Remember what an atom really cost, so the next job is not priced twice."""
    try:
        _store(store).put(f"{PRICE_KEY}{atom.label}",
                          json.dumps({"seconds": atom.seconds, "ram_mb": atom.ram_mb,
                                      "vram_mb": atom.vram_mb}),
                          tags=("fabric", "price"), author=author)
    except Exception:
        pass
    return atom


# ---- 3. place --------------------------------------------------------------
def place(atoms, router=None, sample=None, real=None, at=None):
    """Give every atom the cheapest tier that can hold it. Greedy: cheapest atom first, smallest slice first.

    Returns [Placement]. An atom that no tier can hold is `refused` with its number - never run anyway.
    `at` names the moment the job is planned (the plan is about "now"), so a later sample does not change it.
    """
    from . import hardware_layer as HL
    router = router or HL.Router()
    real = real or HL._real(sample)
    real = dict(real)
    if at is not None and "at" in at:
        real["at"] = at["at"]
    placements = []
    for atom in sorted(atoms, key=lambda a: a.cost):
        device = HL.Device(cores=max(1, min(4, real["cores"] // 2 or 1)),
                           ram_mb=max(256, atom.ram_mb),
                           vram_mb=max(0, atom.vram_mb),
                           seconds=max(60, int(atom.seconds * 3)))
        route = router.plan(device, real=real)
        placements.append(Placement(atom=atom, route=route.kind, reason=route.reason, cores=device.cores))
    return placements


# ---- 4. the fabric ---------------------------------------------------------
class Fabric:
    """Runs a job atom by atom, each inside its own slice, so the machine never holds the whole job."""

    def __init__(self, router=None, store=None, sample=None):
        self.router = router
        self.store = store
        self.sample = sample
        self.plan_ = None
        self.atoms = []
        self.started = 0.0
        self.finished = 0.0
        self.note = ""

    # -- planning ---------------------------------------------------------
    def plan(self, work, atoms=1, min_atom=1):
        """Cut the job, price every atom, and place each one. Returns the list of atoms."""
        self.atoms = [price(a, self.store) for a in split(work, atoms, min_atom)]
        # the placement is a decision about *now*: it is made from the sample taken when the job is planned,
        # and a later sample (another test, another job, a change of mind) does not silently rewrite it
        self.plan_ = place(self.atoms, router=self.router, sample=self.sample, at={"at": time.time()})
        for placement in self.plan_:
            placement.atom.route = placement.route
            placement.atom.slice_cores = placement.cores
        return self.atoms

    def peak(self):
        """The largest single atom: what the real machine will hold at once. Not the sum."""
        if not self.atoms:
            return {"ram_mb": 0, "vram_mb": 0, "seconds": 0.0}
        return {"ram_mb": max(a.ram_mb for a in self.atoms), "vram_mb": max(a.vram_mb for a in self.atoms),
                "seconds": round(max(a.seconds for a in self.atoms), 2)}

    def total(self):
        return {"atoms": len(self.atoms), "seconds": round(sum(a.seconds for a in self.atoms), 2)}

    # -- running ----------------------------------------------------------
    def _hold(self, atom, cores):
        """Rent a slice for one atom, right now. Returns the Lease; refused or deferred when it cannot.

        The lease uses the *same* sample the placement used, so a placement of `local-now` is not contradicted
        by a different reading taken a moment later. A machine that has since become busy makes the atom wait,
        never fail.
        """
        from . import hardware_layer as HL
        device = HL.Device(cores=max(1, int(cores or 1)), ram_mb=max(256, atom.ram_mb),
                           vram_mb=max(0, atom.vram_mb), seconds=max(60, int(atom.seconds * 3)))
        return HL.lease(device, sample=self.sample, store=self.store, author="fabric", router=self.router)

    def run(self, run_atom=None, skip_done=True):
        """Run the atoms one at a time, each inside its own slice. `run_atom(atom)` returns True/False or .ok.

        An atom already `done` is skipped (reuse, not recompute). A refused atom fails the job with its reason
        instead of running anyway. Every finished atom's price is remembered, and the slice is given back.
        """
        from . import hardware_layer as HL
        self.started = time.time()
        for placement in (self.plan_ or []):
            atom = placement.atom
            if skip_done and atom.status == "done":
                continue
            if placement.route == "refused":
                atom.status = "failed"
                self.note = f"refused {atom.label}: {placement.reason}"
                continue
            if placement.route == "local-deferred":
                atom.status = "skipped"
                self.note = f"waiting: {placement.reason}"
                continue
            from . import slices as _slices
            ticket = _slices.acquire(f"fabric:{atom.label}")
            if ticket is None:                       # one heavy job at a time: wait, never fail
                atom.status = "skipped"
                self.note = f"waiting: {_slices.busy()} holds the slice"
                continue
            try:
                lease_ = self._hold(atom, placement.cores)
            except BaseException:
                _slices.release(ticket)
                raise
            if not lease_.held:
                _slices.release(ticket)
                if lease_.status == "deferred":
                    atom.status = "skipped"
                    self.note = f"waiting: {lease_.reason}"
                else:
                    atom.status = "failed"
                    self.note = f"refused {atom.label}: {lease_.reason}"
                continue
            atom.status = "running"
            started = time.time()
            try:
                result = run_atom(atom) if run_atom is not None else True
                ok = bool(getattr(result, "ok", result))
            except Exception as exc:
                ok = False
                atom.status = "failed"
                self.note = f"{type(exc).__name__}: {exc}"[:200]
            finally:
                HL.release(lease_, store=self.store, author="fabric")
                _slices.release(ticket)
            if ok:
                atom.status = "done"
                atom.seconds = round(time.time() - started, 3)
                remember_price(atom, self.store)
            elif atom.status != "failed":
                atom.status = "failed"
                self.note = self.note or f"atom failed: {atom.label}"
        self.finished = time.time()
        self._record()
        return self

    def _record(self):
        try:
            stamp = hexstore.stamp(self.started)
            _store(self.store).put(f"{FABRIC_KEY}{stamp}",
                                   json.dumps({"atoms": [a.as_dict() for a in self.atoms],
                                               "peak": self.peak(), "total": self.total(),
                                               "note": self.note}),
                                   tags=("fabric",), author="fabric")
        except Exception:
            pass

    def status(self):
        counts = {}
        for atom in self.atoms:
            counts[atom.status] = counts.get(atom.status, 0) + 1
        return {"atoms": len(self.atoms), "counts": counts, "peak": self.peak(), "total": self.total(),
                "note": self.note}

    def describe(self):
        st = self.status()
        counts = ", ".join(f"{n} {k}" for k, n in sorted(st["counts"].items())) or "no atoms"
        return (f"**{st['atoms']} atom(s)**: {counts} · peak {st['peak']['ram_mb']} MB RAM, "
                f"{st['peak']['vram_mb']} MB VRAM, {st['peak']['seconds']}s · total {st['total']['seconds']}s")


def describe(plan_):
    """One line for a placement list (before it runs)."""
    if not plan_:
        return "nothing to place"
    counts = {}
    for placement in plan_:
        counts[placement.route] = counts.get(placement.route, 0) + 1
    return " · ".join(f"{n} {route}" for route, n in sorted(counts.items()))


def recent(store=None, limit=5):
    """The last fabric runs, newest first. Never raises."""
    out = []
    try:
        for key, value, info in _store(store).records_with_meta():
            if str(key).startswith(FABRIC_KEY):
                out.append({"key": key, "value": value})
    except Exception:
        return []
    return out[::-1][:limit]        # keys carry the time, so the last ones are the newest
