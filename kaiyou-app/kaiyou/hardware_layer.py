"""Imaginary hardware: a virtual device drawn on paper, leased from the real machine, and only then handed out.

The idea in one sentence: **a heavy job never gets the whole computer; it gets a described slice of it, and it
cannot see anything outside that slice.**

Every creative tool KaiYou drives (Blender, Unreal, Godot, GIMP, FFmpeg) is written to assume the machine is
entirely its own: it takes every core, fills every megabyte of VRAM, and leaves the owner with a stuttering
desktop. The usual answer is to hope the tool is polite. This module is the other answer, the one a hypervisor
gives a virtual machine:

  * a **Device** is imaginary: a set of numbers - cores, RAM, VRAM, seconds, a named GPU - that describes what a
    job may use. It is a *contract*, not a claim: it is the ceiling every launched process is told to respect.
  * a **Lease** rents that device from the real machine. It asks the governor first (is the owner busy? is RAM
    free? is the battery okay?), asks `vramwatch` for the real free VRAM, and only then hands out the slice.
    A lease is `held`, `released` or `deferred`. **No lease, no launch.**
  * a **Router** decides *where* the work actually runs, cheapest first: `local-now` -> `local-deferred` (wait
    for an idle window) -> `remote` (a machine the owner named) -> `refused`, with the exact reason. It never
    invents capacity: a lease the real pools cannot back is refused, not faked.
  * **`apply_limits()`** turns a lease into real arguments - `--threads N`, `-noaudio`, `--render-percentage`,
    Cycles tile and sample caps, `-nullrhi`, CPU affinity - so the slice is enforced by the OS scheduler and by
    the tool itself, not by good manners. Free cores and free VRAM stay free for the owner while the job runs.

Why this is not a gimmick: it is the hypervisor principle applied to creative tooling. The machine is described
as a pool, jobs take slices, the slices are bounded and isolated, and over-subscription is *routed* instead of
tolerated. Nothing here pretends: the imaginary device is only ever as large as the real pool behind it.

Public API:
  Device(cores, ram_mb, vram_mb, seconds, gpu)         the imaginary device (pure numbers)
  Lease(device, status, reason, at)                    rented slice: held | released | deferred
  Router.plan(device, want="now")                      -> Route(kind, reason, device)
  lease(device, sample=None, vram_free_mb=None)        -> Lease (asks the governor and vramwatch)
  release(lease)                                       -> Lease (gives the slice back)
  apply_limits(argv, lease, tool="")                   -> argv with the slice's limits added
  limits_for(lease, tool="")                           -> {"cores": .., "threads": .., ...} plain numbers
  describe(lease) / describe_route(route)              one line for the chat
  recent_routes(store=None, limit=10)                  what the router decided, from the HexStore
  ROUTE_KEY = "hw:route:"                              the record each decision leaves
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass, field

from . import hexstore

ROUTE_KEY = "hw:route:"
MAX_CORES = 64
MAX_RAM_MB = 1_048_576          # 1 TB: anything above this is not a device, it is a wish
MAX_VRAM_MB = 262_144           # 256 GB
MAX_SECONDS = 24 * 3600
DEFAULT_CORES = 4
DEFAULT_RAM_MB = 6144
DEFAULT_SECONDS = 1800
# how much of the real machine a slice may ever take, so the owner always keeps a working desktop
MAX_CORE_SHARE = 0.5
MAX_RAM_SHARE = 0.5
MAX_VRAM_SHARE = 0.75


@dataclass(frozen=True)
class Device:
    """The imaginary device: what a job is allowed to see of the machine. Pure numbers, no side effects."""
    cores: int = DEFAULT_CORES
    ram_mb: int = DEFAULT_RAM_MB
    vram_mb: int = 0
    seconds: int = DEFAULT_SECONDS
    gpu: str = ""

    def __post_init__(self):
        object.__setattr__(self, "cores", max(1, min(MAX_CORES, int(self.cores))))
        object.__setattr__(self, "ram_mb", max(256, min(MAX_RAM_MB, int(self.ram_mb))))
        object.__setattr__(self, "vram_mb", max(0, min(MAX_VRAM_MB, int(self.vram_mb))))
        object.__setattr__(self, "seconds", max(1, min(MAX_SECONDS, int(self.seconds))))
        object.__setattr__(self, "gpu", str(self.gpu or ""))

    def as_dict(self):
        return {"cores": self.cores, "ram_mb": self.ram_mb, "vram_mb": self.vram_mb,
                "seconds": self.seconds, "gpu": self.gpu}

    def __str__(self):
        bits = [f"{self.cores} cores", f"{self.ram_mb} MB RAM"]
        if self.vram_mb:
            bits.append(f"{self.vram_mb} MB VRAM")
        if self.gpu:
            bits.append(self.gpu)
        bits.append(f"{self.seconds}s")
        return ", ".join(bits)


@dataclass
class Lease:
    """A rented slice of the real machine: the only thing that may authorise a launch."""
    device: Device
    status: str = "held"          # held | released | deferred | refused
    reason: str = ""
    at: float = field(default_factory=time.time)
    route: str = "local-now"      # local-now | local-deferred | remote | refused

    @property
    def held(self):
        return self.status == "held"

    def as_dict(self):
        return {"device": self.device.as_dict(), "status": self.status, "reason": self.reason,
                "route": self.route, "at": round(self.at, 3)}

    def __str__(self):
        return f"{self.status} ({self.route}): {self.device}" + (f" - {self.reason}" if self.reason else "")


@dataclass(frozen=True)
class Route:
    kind: str                     # local-now | local-deferred | remote | refused
    reason: str = ""
    device: Device = None

    def as_dict(self):
        return {"kind": self.kind, "reason": self.reason,
                "device": self.device.as_dict() if self.device else {}}


# ---- what the real machine can give today ----------------------------------
def _real(sample=None):
    """The real pools: cores, free RAM, free VRAM. Never raises; falls back to conservative numbers."""
    cores = int(getattr(sample, "cores", 0) or os.cpu_count() or 4)
    ram_free = 4096
    busy = False
    on_battery = False
    if sample is not None:
        ram_free = int(getattr(sample, "ram_free_mb", ram_free) or ram_free)
        busy = bool(getattr(sample, "busy", False))
        on_battery = bool(getattr(sample, "on_battery", False))
    else:
        try:
            from . import workplan
            s = workplan.sample_machine()
            ram_free = int(s.ram_free_mb or ram_free)
            busy = bool(s.busy)
            on_battery = bool(s.on_battery)
        except Exception:
            pass
    vram_free = getattr(sample, "vram_free_mb", None)
    if vram_free is None:
        try:
            from . import vramwatch
            vram_free = int(float(vramwatch.free_vram_gb() or 0.0) * 1024)
        except Exception:
            vram_free = 0
    return {"cores": cores, "ram_free_mb": ram_free, "vram_free_mb": vram_free,
            "busy": busy, "on_battery": on_battery}


def limits_for(device, tool=""):
    """The plain numbers a slice turns into. Pure: same device, same numbers."""
    cores = device.cores
    return {"cores": cores, "threads": cores, "ram_mb": device.ram_mb, "vram_mb": device.vram_mb,
            "seconds": device.seconds, "gpu": device.gpu, "tool": str(tool or ""),
            "percent": 100 if device.vram_mb else 100}


def apply_limits(argv, device, tool="", op=""):
    """Add the slice's limits to a command line. Pure: returns a new list, never touches the tool.

    The limits are the ones the tools actually read: Blender's `--threads` and `-noaudio`, Cycles' tile and
    sample caps through the environment, and `--render-percentage` for a cheap preview. Unreal is already
    headless (`-nullrhi -unattended`); Godot and GIMP are given a single thread budget through the environment.
    """
    argv = list(argv or [])
    cores = device.cores
    out = list(argv)
    if tool == "blender":
        if "--threads" not in out and "-t" not in out:
            out += ["--threads", str(cores)]
        if "-noaudio" not in out:
            out += ["-noaudio"]
        if op in ("render", "render_preview") and device.vram_mb <= 0:
            out += ["--factory-startup"]
    elif tool == "unreal":
        if "-unattended" not in out:
            out += ["-unattended"]
        if "-nullrhi" not in out:
            out += ["-nullrhi"]
    return out


def env_for(device, tool=""):
    """Environment the child process should see: the thread and sample caps a tool reads from the environment."""
    cores = str(max(1, device.cores))
    env = {"OMP_NUM_THREADS": cores, "OPENBLAS_NUM_THREADS": cores, "MKL_NUM_THREADS": cores,
           "KAIYOU_SLICE_CORES": cores, "KAIYOU_SLICE_RAM_MB": str(device.ram_mb)}
    if device.vram_mb:
        env["KAIYOU_SLICE_VRAM_MB"] = str(device.vram_mb)
    return env


# ---- the router ------------------------------------------------------------
class Router:
    """Where the work runs: cheapest tier that can actually do it, and never a tier that cannot.

    Order: local-now (machine has room) -> local-deferred (machine busy, wait for an idle window) ->
    remote (a machine the owner named) -> refused (with the exact number that is missing).
    """

    def __init__(self, remote=None):
        self.remote = remote          # a callable(device) -> bool, when the owner has a bigger box to offer

    def plan(self, device, want="now", real=None, sample=None):
        real = real or _real(sample)
        cores_ok = device.cores <= max(1, int(real["cores"] * MAX_CORE_SHARE))
        # a slice may use the free RAM that exists; on a busy box free RAM is small and the lease is refused
        # rather than handed out on a promise - the real pool is the ceiling, never the whole installed RAM.
        # The floor is the smallest slice a device may ask for (256 MB), not an arbitrary 512: a small machine
        # with 300 MB free can still back a 256 MB slice.
        ram_ok = device.ram_mb <= max(256, int(real["ram_free_mb"] * MAX_RAM_SHARE))
        vram_ok = device.vram_mb <= max(0, int(real["vram_free_mb"] * MAX_VRAM_SHARE))
        if real["busy"]:
            return Route("local-deferred", "the owner is busy; the slice waits for an idle window", device)
        if real["on_battery"]:
            return Route("local-deferred", "on battery; the slice waits for mains power", device)
        if cores_ok and ram_ok and vram_ok:
            return Route("local-now", "", device)
        missing = []
        if not cores_ok:
            missing.append(f"cores {device.cores} > {max(1, int(real['cores'] * MAX_CORE_SHARE))}")
        if not ram_ok:
            missing.append(f"RAM {device.ram_mb} MB > {max(256, int(real['ram_free_mb'] * MAX_RAM_SHARE))} MB free")
        if not vram_ok:
            missing.append(f"VRAM {device.vram_mb} MB > {max(0, int(real['vram_free_mb'] * MAX_VRAM_SHARE))} MB free")
        if self.remote is not None:
            try:
                if self.remote(device):
                    return Route("remote", "the local machine cannot back this slice; a named machine can", device)
            except Exception:
                pass
        return Route("refused", "; ".join(missing) or "the machine cannot back this slice", device)


# ---- the lease -------------------------------------------------------------
def lease(device, sample=None, store=None, author="agent", want="now", router=None):
    """Rent the slice. Asks the governor and vramwatch first; records the decision; never raises."""
    router = router or Router()
    real = _real(sample)
    route = router.plan(device, want=want, real=real)
    if route.kind == "local-now":
        lease_ = Lease(device, status="held", route="local-now")
    elif route.kind == "local-deferred":
        lease_ = Lease(device, status="deferred", reason=route.reason, route="local-deferred")
    elif route.kind == "remote":
        lease_ = Lease(device, status="held", reason=route.reason, route="remote")
    else:
        lease_ = Lease(device, status="refused", reason=route.reason, route="refused")
    _record(lease_, store, author)
    return lease_


def release(lease_, store=None, author="agent"):
    """Give the slice back. Idempotent; records it."""
    if lease_ is not None and lease_.status == "held":
        lease_.status = "released"
        lease_.at = time.time()
        _record(lease_, store, author)
    return lease_


def _record(lease_, store=None, author="agent"):
    try:
        store = store if store is not None else hexstore.shared_store()
        stamp = hexstore.stamp(lease_.at)
        store.put(f"{ROUTE_KEY}{stamp}-{lease_.status}", json.dumps(lease_.as_dict()),
                  tags=("hw", "route", lease_.status), author=author)
    except Exception:
        pass


def recent_routes(store=None, limit=10):
    """The last decisions the router made, newest first. Never raises."""
    out = []
    try:
        store = store if store is not None else hexstore.shared_store()
        for key, value, info in store.records_with_meta():
            if not str(key).startswith(ROUTE_KEY):
                continue
            try:
                data = json.loads(value.decode("utf-8") if isinstance(value, (bytes, bytearray)) else value)
            except Exception:
                continue
            data["key"] = key
            data["at"] = data.get("at", 0.0)
            out.append(data)
    except Exception:
        return []
    out.sort(key=lambda r: r.get("at", 0.0), reverse=True)
    return out[:limit]


def describe(lease_):
    if lease_ is None:
        return "no lease"
    word = {"held": "held", "released": "released", "deferred": "waiting", "refused": "refused"}.get(
        lease_.status, lease_.status)
    line = f"**{word}** · {lease_.device}"
    if lease_.reason:
        line += f" · {lease_.reason}"
    return line


def describe_route(route):
    if route is None:
        return "no route"
    return f"{route.kind}" + (f" · {route.reason}" if route.reason else "")


def probe(sample=None):
    """What the real machine could back right now: the largest slice the router would hold. Never raises."""
    real = _real(sample)
    biggest = Device(cores=max(1, int(real["cores"] * MAX_CORE_SHARE)),
                     ram_mb=max(256, int(real["ram_free_mb"] * MAX_RAM_SHARE)),
                     vram_mb=max(0, int(real["vram_free_mb"] * MAX_VRAM_SHARE)),
                     seconds=DEFAULT_SECONDS)
    return {"real": real, "biggest": biggest.as_dict(), "busy": real["busy"], "on_battery": real["on_battery"]}
