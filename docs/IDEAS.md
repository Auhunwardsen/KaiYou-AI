# Ideas and concepts

The first section records decisions. Later proposals need evidence and owner approval before implementation. Check [Features](FEATURES.md) for what ships.

## Current design decisions

- **Keep knowledge independent of the model.** Preserve primary records, permissions and source history. Validate a procedure again when its inputs change. Evaluate recall and corrections after restart.
- **Remove the Ollama dependency.** The current installation still uses it. Compare local inference and embedding options before selecting a replacement. NVIDIA Nemotron is a model candidate.
- **Evaluate NOCA where direct control is missing.** First evaluate the [synthetic task](../dev/evaluations/noca/README.md). Prefer commands and APIs for repeatable operations. A saved procedure needs fresh permission and outcome checks.
- **Measure desktop performance separately.** Test chat input latency during streaming, then measure the Skin Studio rasterizer independently. Keep UI callbacks bounded and confirm visual parity, cancellation and a portable fallback.

See the [AI design](AI.md) for current limitations and the [roadmap](ROADMAP.md) for ordering.

## Language choices by subsystem

Use the language that fits each subsystem while keeping shared contracts explicit.
Keep Python for orchestration, AI workflows and the existing native desktop UI.
TypeScript can support non-GUI tooling where it provides a clear benefit.
Evaluate Rust or C++ for measured CPU, rendering, media and native integration bottlenecks.
Consider C#/.NET for native desktop tools where platform support and maintenance justify it.
Treat external tools such as llama.cpp and NOCA as optional integrations with bounded resources.
Benchmark representative workloads, verify platform fallbacks and retain rollback paths.
The native UI rule still excludes Electron and Tauri. See `docs/RULES.md`.

## Concepts that guide KaiYou

- **One place for everything.** A personal command center instead of twenty separate tools.
- **It grows with you.** It learns what works for this person on this PC and uses that everywhere.
- **Invisible until needed.** Fast, light, and quiet while gaming or making music.
- **Plan for recovery.** Prefer reversible changes and disclose the limits before acting.
- **Build on good work.** Use open-source projects and official tools where their license allows it.

## Waiting for a decision

| Idea | Question for the owner |
| --- | --- |
| Optional ffmpeg download with the portable version | Worth the larger optional download? |
| Crash replay stops at the first bad step | Today it skips the bad step and continues. Change it? |
| One window trial with Qt (PySide6) | Docking and a more modern look, but a large download and rewriting each window |
| Watching which apps are used to suggest help | Useful for "learns my habits", but private. Would need to be off by default and stay local |

## The universal application idea

KaiYou is meant to be one native app that drives the whole machine: hardware, operating system, files, media and the
apps on it, on any PC. The sections below are the concepts and decisions that follow from that. They are the
reference for what gets built and for what gets refused.

### What "universal" means here

- **One surface for every capability.** Anything KaiYou can do is a registered command, with one usage line, one
  description, one group and one effect. `capabilities.py` is the single list; the window, the palette, `/help`,
  the plugin API and the chat model all read it.
- **Nothing is hard-coded to one machine.** Hardware is detected (`hwprofile.py`, `vramwatch.py`, `hwenc.py`), not
  assumed: NVIDIA, AMD, Intel, Apple or CPU only; Windows, macOS or Linux.
- **Nothing is hard-coded to one job.** KaiYou is not a music tool, a game tool or a media tool. Gaming, music and
  creative work are *priorities* for when background work must stop (`polite.py`), not the only uses.
- **The same three rules everywhere.** Design PC changes with journal and recovery support (`journal.py`),
  anything destructive needs a typed `yes`, and anything that touches files moves to quarantine instead of deleting.
- **The model is not the app.** Chat and agent roles share one configured local model; every specialist tool
  (ffmpeg, Blender, Whisper, yt-dlp, Blender, FL Companion) is a feature backend, never a second assistant.
- **Works offline first.** Core features run with local models and no credits. Optional downloads are offered and
  sized, never installed without a yes.

### The layers, and who owns each one

| Layer | Owner | Rule |
| --- | --- | --- |
| Hardware facts | `hwprofile.py`, `vramwatch.py`, `hwenc.py`, `pctools.py` | Detect, never assume. Every capability check asks this layer |
| OS and settings | `pctools.py`, `optimize.py`, `journal.py`, `safemode.py` | Read freely; change only through the journal, and only after a yes |
| Files | `powertools.py`, `diskcache.py`, `safe_archive.py` | Quarantine, never delete; keep an undo entry |
| Media | `powertools.py`, `export_presets.py`, `editor.py`, `hwenc.py` | One ffmpeg path, GPU encoders when present, CPU always works |
| Knowledge | `store.py`, `webmind.py`, `explorer.py`, `absorb.py`, `learn.py` | Learning stays intact and local; the web is budgeted and bounded |
| Making things | `create.py`, `videogen.py`, `model3d.py`, `craft.py`, `skins.py` | A description in, a file out; workers and queues, never the chat loop |
| The interface | `gui.py`, `hub.py`, `service.py`, `server.py` | Native tkinter only. The window is one of many ways in, not the only one |

### Decisions that shape it

- **One checkout, branches only.** Work on `main` in `KaiYou-AI/`. `Kai-v1` remains separate. Secondary worktrees are retired.

- **Tiers are derived, never declared.** A plugin cannot claim to be safe: the tier comes from the effect, and
  anything unproven is tier 3 (confirm).
- **The gate asks only where the owner says so.** `commands.GATED_TIERS` is the list; it starts empty.
- **Commands that already ask for a typed `yes` are tier 2, not tier 3.** They hold a preview behind the word.
- **Research is reference, not a task list.** The v5 document is read for ideas; only gaps that are testable become
  `T-##` tasks in `dev/task_ledger.json`.
- **Say what was checked.** Every status in `FEATURES.md` names the test or the measurement behind it.

### Where a new capability goes

1. Ask whether an existing module already owns that layer (table above). Extend it.
2. Otherwise add a module with a `COMMANDS` table and a `run()`; register it in `commands.py`.
3. Give it a test in `kaiyou-app/tests/` and a row in `FEATURES.md` with what was checked.
4. If it changes the PC, it must journal and offer `/revert`; if it is destructive, it needs a typed `yes`.
5. If it needs a new dependency or download, it is optional and sized, never silent.

### Standing orders

The owner's four words, always on (see `docs/RULES.md`): **architecture, stability, optimization, universal,
self-efficient**. Each new piece of work is checked against them in that order; safety and reversibility come
first when they pull apart. Concretely: new code goes in the layer that owns the job, a change never breaks what
works, the touched thing gets cheaper, no assumption about one PC, and KaiYou cleans up after itself.

### Shared knowledge: HexStore (built prototype)

`kaiyou/hexstore.py` is the one file every part of KaiYou can read and write: one record per fact as bytes, each
write a new immutable revision whose SHA-256 is in the log, a lock file so parallel agents can append, a size and
record limit, and a missing or damaged file that reads as empty instead of failing. It is the storage under the
self-learning agents: a sub-agent writes what it found, the supervisor and the chat read the same file. Protected
from self-edit (`selfrepair.PROTECTED`) because every agent's knowledge depends on it.

### The World Tree

A tab in the Command Center that draws KaiYou's growth: one tree, each leaf something learned, built, fixed or
reverted, swaying gently while it is on screen. Built from the activity feed only (`kaiyou/worldtree.py`), so it is
a picture of what already happened, never a control panel. Deterministic for the same profile, capped so it stays
readable, drawn with the native Canvas in the theme colours, and animated only while visible.

### The studio loop: research, plan, measure, record, remember

The newest idea in KaiYou is not a feature, it is a loop that closes on itself. It was built in six pieces and
each one is a module with its own tests:

| Piece | Module | What it does |
| --- | --- | --- |
| Research | `references.py` | Look a technique up (Wikipedia's open API), keep the source, the first paragraph and the time in the shared HexStore as `ref:<slug>`, reuse it for 30 days. Only while the PC is idle; offline returns what is stored |
| Plan | `workplan.py` | A big job is a list of steps; a **governor** starts each step only when free RAM, CPU load, battery and the owner's activity allow it; pause, resume, stop; a failed step fails the plan with its reason |
| Measure | `quantum.py` | A step may hold a **grid** of candidate values at once: an amplitude per candidate from its evidence and its cost, **interference** so the values most candidates agree on reinforce and the loner damps, then **one seeded measurement** picks the value to run |
| Act | `studio_bridge.py` | Drive other software headless: Blender (`-b --python`), Unreal (`-ExecutePythonScript= -unattended -nullrhi`), Godot, GIMP, FFmpeg. Named, tiered operations only; a tool that is not installed is reported with the places it looked in |
| Record | `hexstore.py` | Every run, every reference, every recipe is a revision with an author; `studio:run:<n>`, `ref:<slug>`, `recipe:<slug>`, `plan:<id>` |
| Remember | `recipes.py` | When a plan finishes, its exact step list, the reference it used and how often it worked become a recipe; `find()` matches the goal in different words, `adapt()` replaces only the named fields, `plan_from()` replays it under the same governor |

The loop in one line: **look it up -> plan it -> measure the best option -> run it when the machine has room ->
record it -> remember what worked -> start from the recipe next time and adapt only the difference.**

What makes it "quantum" and what does not: the candidate space, the amplitude, the interference and the
measurement are real and exact arithmetic, written so anyone can check every number. It is not a physical
quantum computer and claims nothing about one. It is a way to keep many options alive at once and let evidence,
not guesswork, cancel the weak ones.

What is still open in the loop: an **experiment step** that varies a proven recipe, runs both under the governor
and keeps the winner; a **Studio tab** in the hub that shows the installed tools, the running plan and the recipe
library; and a **shared capability probe** at startup (encoders, GPU, disk, model size) that `/help` and the model
can consult.

### Imaginary hardware: a slice, not the machine

The newest answer to "how does a heavy job run extremely well without loading the PC" is not a throttle. It is
a **contract**, and it has three parts (`kaiyou/hardware_layer.py`, `/hw`):

- **A Device is imaginary** - a set of numbers: cores, RAM, VRAM, seconds, a named GPU. It is what a job may
  *see* of the machine, and it is a ceiling, not a claim.
- **A Lease rents it from the real machine.** The governor is asked first (owner busy? RAM free? on battery?),
  `vramwatch` reports the real free VRAM, and only then is the slice handed out. A lease is `held`, `released`,
  `deferred` or `refused` - a refused lease names the number that is missing (`RAM 6144 MB > 2048 MB free`).
  **No lease, no launch.**
- **The Router picks where the work runs**, cheapest first: `local-now` -> `local-deferred` (an idle window) ->
  `remote` (a machine the owner named) -> `refused`. It never invents capacity: a slice the real pools cannot
  back is refused, not faked.

The slice becomes real arguments (`apply_limits`): `--threads N`, `-noaudio`, `-nullrhi`, `--factory-startup`,
plus a thread-capped environment (`OMP_NUM_THREADS`, `KAIYOU_SLICE_CORES`), so the OS scheduler enforces the
slice instead of trusting the tool to be polite. Free cores and free VRAM stay free for the owner.

### The compute fabric: the algorithm that makes it cheap

`kaiyou/compute_fabric.py` (`/fabric`) is the algorithm on top of the lease. Four moves:

1. **Split** a job into *atoms* that can be done in any order and any number at a time: a tile of a picture, a
   frame range, a material variant. Atoms are counted, not guessed, and a job is never split past the point
   where splitting would change the result.
2. **Price** each atom (seconds, RAM, VRAM). The price is measured the first time and *remembered*, so a job is
   never priced twice.
3. **Place** each atom on the cheapest tier that can hold it, cheapest atom first, so a small slice is filled
   before anything touches a bigger one. An atom no tier can hold is `refused` with its number.
4. **Run one slice per atom** and give it back: the machine never holds the whole job.

What that buys: **bounded peak load** (the largest atom, not the sum - a 16 GB job runs as 32 atoms in 4 GB
slices), **pause/stop/resume for free** (atoms are independent), and **reuse instead of recompute** (a done atom
is skipped). What it cannot do: it cannot invent compute. A slice larger than the real pool is refused, never
pretended - that is the line that keeps the whole idea honest.

### Virtual compute: answer before computing

`kaiyou/virtual_compute.py` (`/virtual`) is the surface that makes the imaginary hardware feel *instant*. It
answers in three ways, cheapest first, and always says which one it used:

1. **Derived** - a parameter that follows from one the request already has, through a rule that was *learned*
   from what worked (`render`: `height = width * 0.5625`). The answer comes with its chain
   (`width=1920 -> height=1080`) and no compute at all.
2. **Remembered** - a memo keyed by a fingerprint of *what was asked* (op + sorted parameters + quality), never
   the clock or the path. The same question twice costs nothing the second time, and the seconds it saved are
   reported.
3. **Computed** - only when neither applies: a real atom on a leased slice, exactly as the fabric does. An
   unknown request with no way to compute it is **refused, never invented**.

This is the sense in which the layer "mimics real computing and does more with less": it does not fake a result,
it makes a result that already exists - or that follows from one that exists - cost nothing to obtain. The saving
is real because most heavy work in practice is a repeat of something close to what was already done.

### One entry point: `work(request)`

The four layers below are only useful if nobody has to know they exist. `kaiyou/dispatch.py` is the single call
that walks them, cheapest first: **virtual compute** (derived, then remembered) -> **compute fabric** (split into
atoms, place each on the cheapest tier) -> **hardware layer** (a leased slice per atom) -> **remember what was
computed**. It returns a `Chain`: what answered, what ran, what the machine did not spend. A request that cannot
be answered and cannot be computed is refused, never invented.

### A video is the same idea, and that is the point

`/videoplan` estimates work and proposes settings. The planning code models frames as individual units and can simulate checkpoint recovery with a renderer callback. A compatible plan can suggest `/makevideo`. The user reviews and submits it separately. One-frame peak memory and per-frame resume remain goals for the actual generation pipeline.

### What would make it more universal (not committed)

- One registry-driven **capability manifest** the chat model can read (built: `kaiyou/manifest.py`, `/manifest`).
- **A hardware-independent capability probe** at startup (what can this PC actually do today: encoders, GPU, disk
  space, model size) that `/help` and the model can consult.
- **One job queue for every long task** (already in `jobs.py`): make it the only place work is scheduled so gaming
  and audio pauses apply to everything.
- **Per-OS backends behind one interface** for the few places that are Windows-only today (`pctools`, `optimize`,
  `winplace`, `winstyle`), so macOS and Linux get the same commands with a clear "not on this OS yet".

## Good candidates

- GPU 3D viewer for Skin Studio, with the current renderer as fallback.
- Stickers placed directly on the 3D weapon; paint brush and eraser; wear presets.
- OpenUSD export and denoised renders from `/model3d`.
- Edit only the masked part of a picture at full quality, then blend it back.
- First-run benchmark that picks the model, context size and quantization for the PC.
- One-file Windows build, compared against the portable ZIP on a clean PC.

## Parked

- A universal texture and material tool for other games and 3D work. Do not start without the owner's yes.

## Declined

- Decompiling paid plugins to copy them.
- Web-based interfaces, including Tauri and Electron.
- Bundling Valve models or other copyrighted assets.
- Rebuilding Unreal or Blender inside KaiYou.
- Rewriting KaiYou in another language. Only a measured slow spot justifies native code
  ([why](reference/LANGUAGE.md)).

## Technology to re-check each release

| Area | Current position |
| --- | --- |
| Python | 3.12 or 3.13. 3.14 is tested in CI but optional |
| Inference providers and models | Probe supported operations and test the selected defaults. Keep existing Ollama behavior covered through migration. |
| Video models | Only through the worker, behind the memory step-down, after checking the license |
| Packaging | Try Nuitka against the portable ZIP |

## The invented layer, in one place

Everything built this session is one idea with four faces, and each face is a file with tests:

| Face | What it does | Where |
| --- | --- | --- |
| **Ask before computing** | a request is answered from what was *derived* (a learned rule) or *remembered* (a fingerprint of op + params + quality) before anything runs | `virtual_compute.py` |
| **Describe the machine, do not trust it** | a `Device` is a ceiling; a `Lease` is the only thing that authorises a launch; a slice the real pools cannot back is refused with the number | `hardware_layer.py` |
| **Cut the job into atoms** | split -> price (remembered) -> place (cheapest tier) -> one leased slice per atom, released right after; peak load is the largest atom, not the sum | `compute_fabric.py` |
| **One entry point** | `dispatch.work(request)` walks derived -> remembered -> atoms -> store and records a `chain:` record | `dispatch.py` |

Two consequences worth stating plainly, because they are the invention and not a side effect:

1. **Frame scheduling is a prototype.** The planning layer can assign and resume individual frames. Check the real renderer before claiming end-to-end savings.

2. **Nothing is invented.** A slice the real pools cannot back is `refused` with the number; an unknown request
   with no way to compute is `refused`, never faked; "quantum" is exact arithmetic on a superposition of
   candidates, never a claim about a physical quantum computer.

### One resource policy (T-18)

`kaiyou/slices.py` is the single place that decides whether a heavy slice may be held *right now*. The rule is
absolute: **one slice held at a time**. The fabric, the video plan and the governed plan all take the same
ticket before they lease, and a second request **waits** instead of failing. That is the same rule
`jobs.JobQueue` already applies to `/image`, `/makevideo` and `/model3d` - now the rest of the stack stands in
that queue too, instead of three private ones.

### The neural system is wired to the same memory

`agent_runtime/neural.py` is the bridge: a task that ends is written into the shared HexStore (one record keyed by
task id plus a log line), a running task holds the one heavy slice and gives it back, and a held slice makes the
next task **wait** rather than fail. So the agent runtime, the fabric, the video plan and the governed plan all
stand in one queue and all write to one memory. `context_refs()` hands a task pointers to what the store already
knows about its objective (a matching recipe or research reference) instead of copying it in.
