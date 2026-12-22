# Imaginary hardware: answering before computing

**A white paper on the layer that makes a heavy job cheap**

KaiYou · 2026 · status: built and tested (`kaiyou-app/kaiyou/virtual_compute.py`, `hardware_layer.py`,
`compute_fabric.py`, `dispatch.py`, `video_plan.py`)

---

## Abstract

Every ordinary program answers a request by doing the work. This paper describes a layer that answers a request
by first asking whether the work is needed at all, then, if it is, describing the *smallest* machine that could
do it and renting exactly that much of the real machine for exactly as long as one piece of the job takes.

The layer has four parts: a virtual machine that derives or remembers an answer before computing it, a hardware
layer that treats a machine as a contract rather than a resource, a fabric that cuts a job into independent
atoms and places each one on the cheapest tier that can hold it, and one entry point that walks the three in
order and records what it did. A video is used as the worked example because every frame is an atom.

Nothing in the layer is simulated. Where the real machine cannot back a request, the layer refuses and says
which number was missing. That refusal is the feature: it is what makes the rest of the layer trustworthy.

---

## 1. The problem

A modern desktop is asked to do things that are far larger than it: render a clip, build a 3D scene, run a
diffusion model, compile a project. The usual answers are all bad in the same way:

- **Run it and hope.** The job takes the whole machine, the owner's other work stalls, and if it fails halfway
  the work is lost and repeated.
- **Throttle it after the fact.** The job still runs at full blast for a while, and the throttle is a guess made
  after the damage to responsiveness.
- **Refuse it.** "Your machine cannot do this" is honest but useless when the machine could do a tenth of it.

What is missing is a layer that knows what the machine can do *now*, knows what has already been done, and can
describe a job as a set of pieces small enough that the answer to "can this machine do it" is almost always yes.

## 2. The idea in one sentence

> Describe the work as atoms, describe the machine as a ceiling, and answer from memory before doing anything.

Three claims follow, and each is a separate module.

### 2.1 Ask before computing (`virtual_compute.py`)

A request is a tuple: an operation name, its parameters, and a quality word. Two things can answer it without
running anything.

**Derivation.** Some parameters follow from others by a rule that was learned from work that already succeeded:
`height = width * 9/16`. If the request is missing `height` and has `width`, the answer is a multiplication, and
the rule and the value it came from travel with the answer so the caller can check it. A derived answer is
*proved*, not guessed: the chain `width=1920 -> height=1080` is part of the result.

**Memoisation.** A request that was computed once is stored under a fingerprint of its operation, its sorted
parameters and its quality word. The clock is never part of the fingerprint, so the same question asked tomorrow
is the same question. A memo hit carries the cost it saved: "remembered, saved 1.9 s".

Only when neither applies does the layer compute, and it remembers what that cost. The order is fixed:
**derived -> remembered -> computed -> refused**. It never fakes a result.

### 2.2 Describe the machine, do not trust it (`hardware_layer.py`)

A `Device` is a contract: so many cores, so much RAM, so much VRAM, for so long. It is clamped to what a real
machine could plausibly give (64 cores, 1 TB RAM, 256 GB VRAM, 24 h) so a typo cannot ask for a machine that
does not exist.

A `Lease` is the only thing that authorises a launch. It is `held`, `released`, `deferred` or `refused`, and a
refusal names the missing number: *"RAM 6144 MB > 2048 MB free"*. **No lease, no launch.**

The router places a request in one order: local now, local deferred (the machine is busy; wait, do not fail),
remote (only if the owner has named a machine that can back it), refused.

Slice limits are enforced with real arguments the OS scheduler honours: `--threads N`, `-noaudio`, `-nullrhi`,
`--factory-startup`, `OMP_NUM_THREADS`, `KAIYOU_SLICE_CORES`. The layer does not ask a program to be gentle; it
tells it how many threads it may have.

### 2.3 Cut the job into atoms (`compute_fabric.py`)

A job is split into atoms with a price each: RAM, VRAM, seconds. Prices are remembered, so the second job of the
same shape is priced from memory. Each atom is placed on the cheapest tier that can hold it, and then run one
at a time inside its own leased slice, which is released immediately after.

The consequence is the headline number: **peak load is the largest atom, not the sum.** A ten-second clip at
24 fps is 240 atoms and a peak of one frame.

An atom already `done` is skipped (reuse, not recompute). A refused atom runs nothing and fails the job with its
reason rather than running anyway.

### 2.4 One entry point (`dispatch.py`)

`dispatch.work(request)` walks the three in order and records a `chain:` record: what was asked, which source
answered it, what it saved, and what the atoms were. One call, one record, one place to look.

### 2.5 The worked example: a video (`video_plan.py`)

A clip is a job whose atoms are obvious. `plan_video(prompt, seconds, fps, size, seed)` makes one `Frame` per
frame index; `render(plan, render_frame)` asks first (the same prompt, settings and seed is a memo hit), cuts the
clip into frames, runs one frame per leased slice, remembers the finished clip, and resumes at the first frame
still left after a stop. A machine with no room defers the frames instead of failing them.

The module does not run a diffusion model. It is the plan - the frame list, the price of each frame, the
placement, the resume point - and it hands each frame to whatever renders it. That is the point: the layer is
general, and the renderer is a detail.

---

## 3. What was measured

The numbers below come from the test suite and from runs on the development machine (i7-13700K, 31.7 GB RAM,
RTX 3080 10 GB). They are small because the layer is small; the shape of each result is the claim.

| Claim | Evidence |
| --- | --- |
| a derived answer costs no compute | `height = width * 9/16` with `width=1920` answers 1080 with the chain, no run |
| a repeated request costs no compute | a 24-frame clip rendered once; the same request again made **0** frames |
| peak load is one atom | 4 atoms -> 4 held leases and 4 released leases; a 24-frame clip -> 24 and 24 |
| a busy machine waits, never fails | a sample with 300 MB free defers the frames and reports `waiting` |
| a machine that cannot back a slice says so | a 6144 MB slice on a machine with 2048 MB free is `refused` with both numbers |
| a stopped job resumes where it stopped | a clip stopped at frame 2 resumed at frame 2 |
| what worked becomes a recipe | a finished plan is stored keyed by its goal and replayed with explicit overrides |

Test coverage: `tests/test_virtual_compute.py`, `test_hardware_layer.py`, `test_compute_fabric.py`,
`test_dispatch.py`, `test_video_plan.py` (plus `test_workplan.py`, `test_recipes.py`, `test_quantum.py`,
`test_studio_bridge.py`, `test_workers.py`, `test_hexstore.py`, `test_worldtree.py`, `test_approvals.py`,
`test_diagnostics.py`). The new-core set is **130 tests, all passing**.

---

## 4. What the layer does not claim

- **It is not a faster GPU.** It makes a job cheap by not repeating it, not by making one frame render faster.
- **It is not a physical quantum computer.** `quantum.py` is exact arithmetic over a superposition of candidate
  values: amplitude is the square root of a weight, interference reinforces candidates that agree and damps the
  one that does not, and one seeded measurement collapses the space. It is a good way to pick among options and
  a bad way to describe hardware.
- **It does not invent capacity.** A slice the real pools cannot back is refused with the number. Remote
  capacity counts only when the owner names a machine that can back it.
- **It does not drive a tool blind.** A missing tool is reported with the paths that were looked in.
- **It does not decide safety.** Tiers come from what a command can *do* (read, change, system, unknown), never
  from what a plugin says about itself. Anything not proven safe is tier 3.

---

## 5. Why it is safe by construction

Three properties do the work, and each is enforced in code rather than by convention:

1. **A refusal is cheap and explicit.** The layer would rather say "no, and here is the number" than run
   something that might hurt the machine.
2. **Every launch is bounded.** A lease carries the cores, the memory, the VRAM and the seconds, and the program
   is told those limits as arguments.
3. **Everything is recorded.** Leases, fabric runs, chains, plans, recipes, studio runs and worker reports all go
   into one shared `HexStore` with an author and a revision, so "what did it do" is a read, not a guess.

---

## 6. Where it goes next

- Feed researched reference values (PBR roughness, metalness) into the generated studio scripts.
- One job queue (T-43) and one resource policy (T-18) so a plan, a clip and a build compete for the same slices.
- A Studio tab in the hub that shows tools, leases, plans and recipes (built: `/studio`).
- Per-OS backends (T-19) so the same layer speaks to Windows, Linux and macOS pools.

---

## 7. References

- `docs/research/IDEAS.md` - "The invented layer, in one place" and "The studio loop".
- `FEATURES.md` - the built rows for `/hw`, `/fabric`, `/virtual`, `/work`, `/videoplan`, `/studio`.
- `docs/architecture/PRODUCT_RULES.md` - the standing orders (architecture, stability, optimization, universal, self-efficient).
- `kaiyou-app/docs/KAIYOU_SELF.md` - the same ideas in KaiYou's own words.
