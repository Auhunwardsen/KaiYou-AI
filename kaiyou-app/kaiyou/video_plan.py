"""A video the same way as any other compute: ask first, then atoms, then a leased slice per atom.

A video is not a special case - it is a job with a very convenient shape. **Every frame is an atom**, and every
frame can be made on its own, in any order, as many at a time as the machine has room for. So the whole stack
applies to it unchanged:

  1. **Ask the virtual machine first.** The same prompt, the same settings, the same seed: that video already
     exists. A clip made before is a memo hit - no model, no GPU, no time.
  2. **Derive what follows.** A clip at 1080p is a scaled 720p clip that already exists; a clip at 30 fps is the
     24 fps clip interpolated; a different seed is *not* derivable (it is a different picture), so it is computed.
  3. **Cut the clip into frames and place each one.** The fabric splits the job into atoms - one per frame -
     prices them, and places each on the cheapest tier that can hold it.
  4. **One leased slice per atom.** A frame runs inside a slice (threads capped, VRAM capped, timeout capped) and
     the slice is given back. The machine never holds the whole clip: peak load is *one frame*, not ten seconds
     of video.
  5. **Remember what was made.** A frame already rendered is skipped next time; the finished clip is remembered
     under the fingerprint of what was asked, so asking again is free.

What this module is *not*: it does not run a diffusion model itself. It is the **plan** - the frame list, the
price of each frame, the placement, the resume point - and it hands each frame to whatever renders it
(`render_frame(frame)`), which is the existing `videogen` pipeline, an ffmpeg call, or a test double. That keeps
the scheduling honest and testable without a GPU.

Public API:
  Frame(index, t, prompt, seed, width, height)       one frame: the atom
  plan_video(prompt, seconds, fps, width, height, ...) -> VideoPlan
  VideoPlan  .frames  .fingerprint  .cached(store)  .run(render_frame, ...)  .resume_from  .describe()
  render(plan, render_frame, store=None, ...)        one call: ask, then frames on leased slices
  describe(plan) / describe_result(result)
  VIDEO_KEY = "video:"
"""
from __future__ import annotations

import hashlib
import json
import os
import time

from . import compute_fabric, hexstore, virtual_compute

VIDEO_KEY = "video:"
MAX_FPS = 120
MAX_SECONDS = 60
MAX_FRAMES = 3600            # a longer clip is a different job (a batch of clips), not one plan
DEFAULT_FPS = 24
DEFAULT_WIDTH = 512
DEFAULT_HEIGHT = 512


class Frame:
    """One frame: an atom with a time, a seed and a size. Independent of every other frame."""

    def __init__(self, index, t, prompt, seed=0, width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT):
        self.index = int(index)
        self.t = round(float(t), 3)
        self.prompt = str(prompt or "")
        self.seed = int(seed)
        self.width = int(width)
        self.height = int(height)
        self.status = "pending"      # pending | done | failed | skipped
        self.seconds = 0.0
        self.path = ""

    @property
    def label(self):
        return f"frame[{self.index}]"

    def as_dict(self):
        return {"index": self.index, "t": self.t, "seed": self.seed, "width": self.width,
                "height": self.height, "status": self.status, "path": self.path,
                "seconds": round(self.seconds, 3)}


def _digest(*parts):
    blob = "|".join(str(p) for p in parts)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


class VideoPlan:
    """The whole clip as a plan: frames, the fingerprint of the request, and what has been made."""

    def __init__(self, prompt, seconds, fps, width, height, seed=0, model="motion-still"):
        self.prompt = str(prompt or "")
        self.seconds = max(0.1, min(float(MAX_SECONDS), float(seconds or 1)))
        self.fps = max(1, min(MAX_FPS, int(fps or DEFAULT_FPS)))
        self.width = max(16, int(width or DEFAULT_WIDTH))
        self.height = max(16, int(height or DEFAULT_HEIGHT))
        self.seed = int(seed or 0)
        self.model = str(model or "motion-still")
        self.frames = [Frame(i, i / self.fps, self.prompt, self.seed, self.width, self.height)
                       for i in range(min(MAX_FRAMES, int(round(self.seconds * self.fps))))]
        self.fingerprint = _digest(self.prompt, self.seconds, self.fps, self.width, self.height,
                                   self.seed, self.model)
        self.started = 0.0
        self.finished = 0.0
        self.note = ""

    # -- asking before computing -----------------------------------------
    def request(self):
        return virtual_compute.Request("video", {"prompt": self.prompt, "seconds": self.seconds,
                                                 "fps": self.fps, "width": self.width,
                                                 "height": self.height, "seed": self.seed,
                                                 "model": self.model})

    def cached(self, store=None):
        """The clip already made for exactly this request, or None."""
        try:
            store = store if store is not None else hexstore.shared_store()
            raw = store.get(f"{VIDEO_KEY}{self.fingerprint}")
            if not raw:
                return None
            known = json.loads(raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else raw)
            if not all(os.path.exists(p) for p in (known.get("value") or {}).get("paths") or []):
                return None                  # the frames were deleted, so the clip has to be made again
            return known
        except Exception:
            return None

    def remember(self, store=None, value=None, seconds=0.0, author="video"):
        """Store the finished clip under this plan's fingerprint, so asking again is free."""
        try:
            store = store if store is not None else hexstore.shared_store()
            store.put(f"{VIDEO_KEY}{self.fingerprint}",
                      json.dumps({"value": value or {"frames": len(self.frames)},
                                  "seconds": float(seconds), "prompt": self.prompt}),
                      tags=("video", "memo"), author=author)
            return True
        except Exception:
            return False

    # -- what is left ----------------------------------------------------
    def pending(self):
        """The frames still to make: never started, had to wait, or failed and can be tried again."""
        return [f for f in self.frames if f.status in ("pending", "skipped", "failed")]

    def resume_from(self):
        """The first frame that still has to be made. A stopped clip resumes here, not at frame 0."""
        left = self.pending()
        return left[0].index if left else None

    def describe(self):
        done = sum(1 for f in self.frames if f.status == "done")
        return (f"**{self.seconds:g}s at {self.fps} fps, {self.width}x{self.height}** = {len(self.frames)} "
                f"frame(s) · {done} done · peak load is one frame · fingerprint {self.fingerprint}")

    def as_dict(self):
        return {"prompt": self.prompt, "seconds": self.seconds, "fps": self.fps, "width": self.width,
                "height": self.height, "seed": self.seed, "model": self.model,
                "fingerprint": self.fingerprint, "frames": len(self.frames),
                "done": sum(1 for f in self.frames if f.status == "done"), "note": self.note}


def plan_video(prompt, seconds=3, fps=DEFAULT_FPS, width=DEFAULT_WIDTH, height=DEFAULT_HEIGHT, seed=0,
               model="motion-still"):
    """A clip as a plan. The frames are the atoms; nothing is rendered here."""
    return VideoPlan(prompt, seconds, fps, width, height, seed, model)


def describe(plan):
    return plan.describe() if plan is not None else "no video plan"


def describe_result(result):
    """One line for the chat about a finished (or refused) clip."""
    if not result:
        return "no result"
    source = result.get("source", "refused")
    word = {"memo": "remembered (no compute)", "computed": "rendered frame by frame on leased slices",
            "refused": "refused"}.get(source, source)
    line = f"**{word}**"
    if result.get("saved"):
        line += f" · saved {result['saved']:.1f}s"
    if result.get("frames"):
        line += f" · {result['frames']} frame(s)"
    if result.get("note"):
        line += f" · {result['note']}"
    return line


def render(plan, render_frame, store=None, sample=None, router=None, author="video"):
    """Ask first, then make only the frames that are left, one leased slice per frame.

    `render_frame(frame)` does the real work for one frame and returns True (or an object with .ok) and may set
    `frame.path`. It is never called for a clip already made, and never for a frame already done.
    Returns a plain dict: {"source", "frames", "saved", "note", "fingerprint"}.
    """
    store = store if store is not None else hexstore.shared_store()
    known = plan.cached(store)
    if known is not None:
        return {"source": "memo", "frames": int((known.get("value") or {}).get("frames", len(plan.frames))),
                "saved": float(known.get("seconds") or 0.0), "note": "already made", "fingerprint": plan.fingerprint}
    plan.started = time.time()
    from . import hardware_layer as HL
    fab = compute_fabric.Fabric(router=router, store=store, sample=sample)
    # one atom per frame: the fabric prices it, places it, and leases a slice for it
    work_desc = {"label": f"frame {plan.width}x{plan.height}", "seconds": 1.0 * len(plan.frames),
                 "ram_mb": compute_fabric.DEFAULT_ATOM_RAM_MB, "vram_mb": 0}
    fab.plan(work_desc, atoms=len(plan.frames))
    by_index = {p.atom.data.get("atom", 0): p for p in fab.plan_}
    plan.note = ""
    for i, frame in enumerate(plan.frames):
        if frame.status == "done":
            continue
        placement = by_index.get(i)
        if placement is not None and placement.route == "refused":
            frame.status = "failed"
            plan.note = f"refused frame {i}: {placement.reason}"
            continue
        if placement is not None and placement.route == "local-deferred":
            frame.status = "skipped"
            plan.note = f"waiting: {placement.reason}"
            continue
        frame.status = "running"
        started = time.time()
        from . import slices as _slices
        ticket = _slices.acquire(f"video:{frame.label}")
        if ticket is None:                       # one heavy job at a time: this frame waits its turn
            frame.status = "skipped"
            plan.note = f"waiting: {_slices.busy()} holds the slice"
            continue
        lease_ = None
        try:                      # the slice for this one frame: threads capped, given back right after
            lease_ = HL.lease(HL.Device(cores=min(2, placement.cores if placement else 1),
                                        ram_mb=compute_fabric.DEFAULT_ATOM_RAM_MB, vram_mb=0, seconds=120),
                              sample=sample, store=store, author="video", router=router)
        except Exception:
            lease_ = None
        if lease_ is None or not lease_.held:    # no lease, no launch: the frame stays to be made later
            _slices.release(ticket)
            frame.status = "skipped"
            plan.note = f"waiting: {lease_.reason if lease_ else 'no slice could be rented'}"
            continue
        try:
            result = render_frame(frame)
            ok = bool(getattr(result, "ok", result))
        except Exception as exc:
            ok = False
            frame.status = "failed"
            plan.note = f"{type(exc).__name__}: {exc}"[:200]
        finally:
            if lease_ is not None:
                try:
                    HL.release(lease_, store=store, author="video")
                except Exception:
                    pass
            _slices.release(ticket)
        frame.seconds = time.time() - started
        if ok:
            frame.status = "done"
        elif frame.status != "failed":
            frame.status = "failed"
            plan.note = plan.note or f"frame {i} failed"
    plan.finished = time.time()
    done = sum(1 for f in plan.frames if f.status == "done")
    result = {"source": "computed" if done else "refused", "frames": done, "saved": 0.0,
              "note": plan.note, "fingerprint": plan.fingerprint}
    if done == len(plan.frames):
        paths = [f.path for f in plan.frames if f.path]
        plan.remember(store, {"frames": done, "paths": paths} if paths else {"frames": done}, seconds=plan.finished - plan.started, author=author)
    return result
