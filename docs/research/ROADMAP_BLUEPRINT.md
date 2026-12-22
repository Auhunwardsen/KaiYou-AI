# Blueprint plan: what the video / VFX / 3D blueprint means for KaiYou

Source: `BLUEPRINT_VIDEO_3D_AI.md` (the owner's architecture blueprint). That document describes a
Blender- and Resolve-class application. This file maps it onto what exists, so work lands where it fits and
nothing is claimed before it is built. Status words: **built**, **partial**, **planned**.

## Where each part belongs
- **KaiYou (Python)** orchestrates: AI jobs, safety, learning, storage, simple editing, Skin Studio, Blender
  driving. The blueprint's stability, caching, job-queue and recovery ideas apply here directly.
- **Craft apps (Rust, wgpu)**: FilmCraft (timeline editor), PhotoCraft, TextureCraft. The GPU pipeline,
  node graph, color science and timeline mechanics belong there, as patches to those apps.
- **Blender (driven by `/model3d`)**: full 3D modelling, physics and rendering. KaiYou does not rebuild Blender.

## Phase A: KaiYou now (stability, memory, AI jobs)
| Blueprint idea | KaiYou today | Plan |
|---|---|---|
| Out-of-process workers, watchdog | built (mocked): image and video generation run in `python -m kaiyou.genworker`, watched by `kaiyou/genclient.py` (dead or silent worker -> clear message, fresh worker for the next job); Blender, FFmpeg, self-tests were already subprocesses | Verify on a real GPU crash and a real out-of-memory kill; Skin Studio has preview workers and the Editor uses FFmpeg subprocesses. See [remaining fault checks](../../ROADMAP.md) |
| Event-sourced journal, crash replay | built: Skin Studio edit journal (`journal.jsonl`, replay, skip-and-report a bad step, compaction on save) and a small per-file Editor session journal (`kaiyou/editlog.py`); PC changes are journaled | Later: journal the generation job queue too |
| VRAM pressure watchdog | built (mocked): `kaiyou/vramwatch.py` reads free VRAM (torch, nvidia-smi, rocm-smi, sysfs, Apple RAM), steps down fp16, tiling, CPU offload, smaller size, retries once on a real out-of-memory error, records what worked in `learn` | Calibrate the memory estimates on real cards; Intel and DirectML free-memory readings are unknown (profile trusted) |
| Decoupled AI job queue | partial: `kaiyou/jobs.py` queues image, video and 3D jobs (priorities, pause, resume, cancel, polite waiting, progress, "not run" list after a restart) behind `/jobs` | The Generation jobs panel (`job_panel.py`) is available. Test interruptions on real workloads. Pause takes effect at checkpoints |
| Content-hash cache | built for Skin Studio layers and maps and Editor preview frames (`kaiyou/diskcache.py`, `/cache`, `cache_max_mb`); partial overall: no video proxies or Create outputs yet | Proxies for the Editor and cache for image/video generation steps |
| Rational timebase | built for the Editor and `/export` (`kaiyou/timebase.py`, Fraction rates, frame-number trims); partial overall: other `powertools` commands still take float seconds | Move the remaining video commands to frame numbers |
| Dynamic resolution while scrubbing | built: Skin Studio and the Editor preview (half-size drafts, full quality after you stop) | |
| Headless CLI and batch mode | **built** (1.5): `python -m kaiyou.cli "/pc"`, `--file batch.txt`, `--json`, stdin | Same safety rules as the window; no background learning in this mode |
| ROI-cropped AI edits | planned | Crop to the mask, generate at model size, blend back (inpainting and upscaling in Create) |
| Command palette | built (Ctrl+K) | |

## Phase B: Craft apps (Rust)
Zero-copy hardware decode to GPU textures, background shader compilation with a disk cache, node graph with
Merkle-hash invalidation, OpenColorIO, OpenEXR, rational timebase, ripple/roll/slip/slide trims, lock-free
audio thread with LUFS metering. Delivered as patches to FilmCraft / PhotoCraft, like `craft-patches/`.

## Phase C: 3D
GPU viewer for Skin Studio (optional moderngl, CPU fallback kept), OpenUSD export from `/model3d`
(usd-core), Open Image Denoise for renders, Jolt or Blender physics through Blender.

## Rules that still apply to every phase
Any GPU vendor or none; nothing downloads without a yes; every PC change revertible; no web GUI; polite
background work; tests for every feature; update `kaiyou-app/docs/KAIYOU_SELF.md` when something moves from
planned to built.
