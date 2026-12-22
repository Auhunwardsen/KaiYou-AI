# KaiYou Create - local pictures (and the setup for video and 3D)

Generation runs locally after setup. Installing packages and downloading weights can require network access, storage and acceptance of model terms. Files: `kaiyou/create.py` (pictures, setup, settings),
`kaiyou/hwprofile.py` (hardware detection and profiles), `kaiyou/videogen.py` (`/makevideo`), `kaiyou/model3d.py` (/model3d).

## Commands

| Command | What it does |
|---|---|
| `/image <prompt> [--size 1024 or 1024x576] [--drafts 4] [--steps 1] [--seed 7] [--no-refine] [--model sdxl-turbo] [--now]` | Make a picture with Draft-then-Refine |
| `/image pick <n>` | Refine draft n of the last run instead of the automatic pick |
| `/create setup` | Shows the exact pip packages (right PyTorch build for your GPU brand) and model downloads with sizes and licenses. Installs nothing |
| `/create setup yes` | Installs. Recorded in `/changes`; `/revert` uninstalls the packages it added |
| `/create settings` / `set <key> <value>` / `profile auto\|cpu\|low\|mid\|high` / `reset` | View and change every setting |
| `/create unload` | Free GPU memory now and end the worker process (also happens by itself after 10 idle minutes) |
| `/jobs` / `pause\|resume\|cancel <id>` / `priority <id> high\|normal\|low` / `clear` | The queue of picture, video and 3D jobs |
| `/hardware [refresh]` | CPU, RAM, GPU(s), chosen backend and profile |

## Output names

`{kind}_{yyyymmdd-hhmmss}_{short-prompt-slug}.{ext}`, for example `image_20261218-101500_a-red-fox-in-the.png`,
with a `.json` next to it (prompt, seed, model, profile, every step count and size, versions, and a `reproduce`
command). Drafts go to `drafts/`. Folder: `~/Pictures/KaiYou` (or `create.output_dir`).

## Hardware profiles (any GPU brand)

Detection needs no vendor tools and no torch: Windows display-adapter registry (`HardwareInformation.qwMemorySize`,
because WMI's `AdapterRAM` stops at 4 GB), then PowerShell CIM / wmic; Linux `/sys/class/drm` + lspci; Apple
Silicon unified memory. nvidia-smi and rocm-smi are used only as extras.

| Vendor | Backend picked |
|---|---|
| NVIDIA | CUDA |
| AMD, Linux | ROCm |
| AMD RX 7000/9000 on Windows with Python 3.12 | AMD's ROCm wheels for Windows |
| Other AMD / Intel on Windows | DirectML (preview; slower) |
| Intel Arc (A/B series) | XPU |
| Apple Silicon | MPS |
| Integrated GPU or none | CPU |

| Profile | VRAM | Picture model | Drafts | Refine | Precision / memory |
|---|---|---|---|---|---|
| cpu | none / integrated | SD-Turbo | 2 x 384 px, 1 step | off | fp32 |
| low | 4-6 GB | SD-Turbo | 4 x 448 px, 1 step | to 768 px | fp16, model CPU offload, VAE tiling, attention slicing |
| mid | 8-12 GB | SDXL-Turbo | 4 x 512 px, 1 step | to 1024 px | fp16 (model offload on 8 GB cards), VAE tiling |
| high | 16 GB+ | SDXL-Turbo (FLUX.1-schnell optional) | 6 x 512 px, 2 steps | to 1024 px | fp16, all on GPU |

Less than 12 GB of system RAM caps the profile at low. Your RTX 3080 10 GB + 32 GB RAM gets **mid**.

When you swap parts, KaiYou notices on the next start (a fingerprint of GPU + VRAM + RAM + CPU in
config.json -> `create`), re-picks the profile, tells you once ("New GPU detected: ... Switched to the low
profile"), and keeps your own settings unless they no longer fit (for example a size above the new maximum).
Other modules can call `hwprofile.get_profile()`, `fingerprint()` and `encoder_hint()` (the last one goes
through `kaiyou/hwenc.py`, which test-encodes NVENC / AMF / Quick Sync before trusting them).

## KaiYou's method: Draft-then-Refine

This is a combination of published techniques, not a new model, and the speed-ups below are the sources'
numbers on their hardware. KaiYou's own timings have **not** been measured yet (the build machine has no GPU).

1. **Few-step distilled model.** SD-Turbo / SDXL-Turbo make a usable image in 1 step with guidance 0
   ([SDXL-Turbo card](https://huggingface.co/stabilityai/sdxl-turbo), [SD-Turbo card](https://huggingface.co/stabilityai/sd-turbo)).
   FLUX.1-schnell needs 1-4 steps ([card](https://huggingface.co/black-forest-labs/FLUX.1-schnell/blob/main/README.md?code=true)).
2. **Small drafts.** Drafts are made at 384-512 px, where the cost per step is lowest, and several at once
   (batch size from the profile). Each draft has its own seed (seed + i), so any draft can be remade alone.
3. **Tiny VAE for previews.** Drafts are decoded with TAESD instead of the full VAE
   ([diffusers AutoencoderTiny](https://huggingface.co/docs/diffusers/api/models/autoencoder_tiny)). FastSD CPU
   reports TAESD cut SD-Turbo from 5 s to 1.7 s per 512 px image on an i7-12700 with OpenVINO
   ([FastSD CPU](https://github.com/rupeshs/fastsdcpu)).
4. **Pick the best.** A cheap contrast + detail score (no download), CLIP if you already have it
   (`scorer clip`), or you choose with `/image pick <n>`. Drafts flagged by a safety checker are never picked.
5. **Refine only the winner.** Upscale it, then a short img2img pass at strength 0.4-0.5 (1-2 real steps; the
   model cards note img2img runs `steps x strength` steps and needs at least 1). With refine off, the winner
   alone gets the full-quality VAE decode.
6. **Reuse.** Prompt embeddings are computed once per prompt; text-to-image and image-to-image share one set of
   weights (`from_pipe`); pipelines stay loaded and are freed after 10 idle minutes or `/create unload`. Before a
   GPU run KaiYou asks Ollama to drop the chat model from VRAM (it reloads itself).
7. **Polite.** Between draft batches it checks for a fullscreen game, FL Studio or another DAW, or battery, and
   stops drafting (`--now` overrides).

Memory tools per profile, from the [diffusers memory guide](https://huggingface.co/docs/diffusers/optimization/memory):
model CPU offload (moves whole models to the GPU only while they run; faster than sequential offload, which saves
the most VRAM but is "extremely slow"), VAE tiling (lower peak memory for big decodes), fp16/bf16. For FLUX on
NVIDIA, 4-bit NF4 via bitsandbytes cut FLUX.1-dev from 31.4 GB to 12.6 GB loaded with no speed loss on an H100
([diffusers quantization blog](https://huggingface.co/blog/diffusers-quantization)).

Looked at and not used by default:
- **LCM-LoRA** (4-8 steps; 3090: 1.4 s vs 7 s for SDXL) and **Hyper-SD** (1-8 step LoRAs, openrail++) - good
  for fine-tuned bases, but Turbo models already run in 1 step ([LCM-LoRA](https://huggingface.co/blog/lcm_lora),
  [Hyper-SD](https://huggingface.co/ByteDance/Hyper-SD)).
- **DeepCache** (2.2-3.2x at 50 steps) and **ToMe** token merging (up to 56 % at 1024 px with xFormers) save
  work across many steps; with 1-2 steps there is little to reuse
  ([DeepCache](https://huggingface.co/docs/diffusers/v0.37.1/optimization/deepcache),
  [ToMe](https://huggingface.co/docs/diffusers/optimization/tome)).
- **SANA-Sprint** (1-4 steps, 0.31 s at 1024 px on an RTX 4090) - its license wasn't stated on the diffusers
  page, so it isn't offered yet ([docs](https://huggingface.co/docs/diffusers/api/pipelines/sana_sprint)).

## Models and licenses

| Model | Used for | Download (approx.) | License | Commercial use |
|---|---|---|---|---|
| stabilityai/sd-turbo | pictures (cpu, low) | about 2.6 GB fp16 | Stability AI Community License | free under $1M yearly revenue ([license](https://stability.ai/license)) |
| stabilityai/sdxl-turbo | pictures (mid, high) | 6.9 GB fp16 | Stability AI Community License | free under $1M yearly revenue |
| black-forest-labs/FLUX.1-schnell | optional, high | about 34 GB | Apache-2.0 | yes |
| madebyollin/taesd, taesdxl | draft previews | about 10 MB | MIT | yes |
| ByteDance/AnimateDiff-Lightning | /makevideo | 908 MB + SD 1.5 base | CreativeML OpenRAIL-M | yes, with use restrictions ([card](https://huggingface.co:443/ByteDance/AnimateDiff-Lightning/raw/main/README.md)) |
| Wan-AI/Wan2.1-T2V-1.3B | /makevideo option | repo 28.9 GB | Apache-2.0; needs 8.19 GB VRAM, about 4 min for 5 s 480p on an RTX 4090 ([card](https://huggingface.co/Wan-AI/Wan2.1-T2V-1.3B-Diffusers)) | yes |
| Lightricks/LTX-Video | /makevideo from a picture (mid, high) | varies | LTXV Open Weights License | not for companies with $10M+ revenue without a paid agreement; AI content must be disclosed ([license text](https://open.windriver.com/info/uni-license-list/licenses/ltxv-owl-2025-04-17.html)) |
| stabilityai/TripoSR | /model3d from a picture | 1.68 GB (pickle checkpoint) | MIT; about 6 GB VRAM ([repo](https://github.com/VAST-AI-Research/TripoSR)) | yes |

None of these forbid personal use. Sizes are from the Hugging Face file listings where shown, otherwise estimates.

## PyTorch per vendor (what /create setup installs)

- NVIDIA: `pip install torch --index-url https://download.pytorch.org/whl/cu128`
- AMD Linux: `--index-url https://download.pytorch.org/whl/rocm6.4`
- AMD Windows (RX 7000/9000): AMD's ROCm 7.2.1 wheels from repo.radeon.com; Python 3.12 and driver 26.2.2
  ([AMD guide](https://rocm.docs.amd.com/projects/radeon-ryzen/en/latest/docs/install/installrad/windows/install-pytorch.html))
- Intel Arc and Core Ultra: `--index-url https://download.pytorch.org/whl/xpu` ([PyTorch XPU](https://docs.pytorch.org/docs/stable/notes/get_start_xpu.md))
- Other AMD/Intel on Windows: `torch-directml` (a preview; last release Sep 2024, [PyPI](https://pypi.org/project/torch-directml))
- CPU only: `--index-url https://download.pytorch.org/whl/cpu`

The CUDA and ROCm index versions move; check pytorch.org if a newer one is out.

## The worker, the job queue and the VRAM watchdog

**Worker process.** The heavy part of `/image` and `/makevideo` (loading models, denoising, decoding) runs in a
separate process, `python -m kaiyou.genworker` (`kaiyou/genworker.py`), started and watched by `kaiyou/genclient.py`. They talk over
a localhost connection protected by a random key, with progress messages. A GPU driver crash, or the system killing a
process that ran out of memory, now ends the worker, not KaiYou. No `fork` is used, so it behaves the same on
Windows, macOS and Linux.

- The model stays loaded in the worker between jobs. After `idle_unload_minutes` (default 10) without work the
  worker unloads everything and exits (this also releases the driver context); the next job starts a new one.
  Before a GPU run KaiYou still asks Ollama to unload the chat model.
- Crash: the job stops with a message that says what happened (for example "crashed ... often a GPU driver fault" or
  "killed (usually by the system when memory ran out)"), KaiYou keeps running, the next job starts a fresh worker.
  For `/makevideo` with an image, a crashed worker falls back to the camera-motion video, as a failed model did before.
- Hang: if the worker sends no progress message for `worker_hang_seconds` (default 900; every denoising step
  counts as progress) it is stopped and the same message and restart follow.
- Cancel: `/jobs cancel <id>` ends the worker; the next job starts a fresh one.
- Setting `worker` = `inprocess` (or the environment variable `KAIYOU_GEN_WORKER=inprocess`) runs everything inside
  KaiYou as before, without crash protection. The tests use it because they mock torch and diffusers.

**Job queue** (`kaiyou/jobs.py`). `/image`, `/makevideo` and `/model3d` go through one queue, one heavy job at a time.
Order is priority (`high`, `normal`, `low`), then first come. `/jobs` lists id, kind, state, priority and progress
(the last progress line and, for steps, a percentage); `/jobs pause <id>` holds a queued job back or stops a running
one at its next step (image drafts, between video steps that report progress; a running worker call itself is not
interrupted); `/jobs resume <id>`; `/jobs cancel <id>`. Polite mode applies: a job waits before it starts while a
fullscreen game, FL Studio or another DAW is open, or the PC is on battery (`--now` on `/image` skips this, `polite`
off in the settings turns it off), and gives up after 30 minutes. The queue is saved to `data/jobs.json`; after a
restart, jobs that had not finished are listed as "not run" with their command, and nothing re-runs by itself. A 3D
job (Blender) cannot be stopped in the middle: a cancel takes effect after the current Blender run.

**VRAM watchdog** (`kaiyou/vramwatch.py`, used by `GuardedEngine` in `kaiyou/genclient.py` and by `/makevideo`). Before
each generation call it reads the free graphics memory: an already-loaded torch (CUDA, ROCm, Intel XPU), else
`nvidia-smi`, `rocm-smi` or amdgpu sysfs; on Apple it is the free RAM (unified memory). Intel without torch loaded,
DirectML and CPU-only runs report "unknown", and unknown means the profile is trusted unchanged. If the estimated need
is above the free memory, it steps down in this order, taking only as many steps as needed:
fp16, VAE tiling and slicing, model CPU offload, sequential CPU offload, smaller size (25 % per step, never below
256 px); if even that does not fit you get a message instead of a crash. DirectML skips the offload steps (its hooks
do not work there). On a real out-of-memory error the call is retried once, one step further down. What worked is
recorded in the learning layer (area `vram`: profile, steps, model, backend, size); after an out-of-memory error the
next run starts at that step even if the reading says everything fits. The numbers are estimates from the model
file sizes, so the out-of-memory retry is the safety net. Settings: `vram_watch` (on), `worker`, `worker_hang_seconds`.

## Safety

- Prompts asking for sexual content involving minors, or sexual or defamatory pictures of real, identifiable
  people, are refused before anything loads. This is a keyword check, so it can miss things or be over-cautious.
- A pipeline's own safety checker is never turned off; with drafts decoded by KaiYou it is run on every draft.
  SDXL-Turbo and FLUX ship without one, so for them the prompt check is the only filter.
- Nothing is installed or downloaded without `/create setup yes`.

## What is verified and what isn't

Verified here (no GPU, mocked pipelines; `tests/test_create.py`, 32 tests): hardware parsing and profile choice
for NVIDIA, AMD, Intel, Apple and no GPU; the hardware-changed notice; Draft-then-Refine control flow (batches,
seeds, sizes, steps x strength, pause, safety-blocked drafts); naming and sidecars; missing-dependency messages;
setup needing yes; settings.

Also verified with mocks and fake workers (`tests/test_genworker.py`, `tests/test_jobs.py`,
`tests/test_vramwatch.py`): real worker subprocesses that crash, hang, are killed or run out of memory (clear message,
the next job works, the app survives); the queue's priority, pause, resume, cancel, polite waiting and restart
listing; the VRAM step-down choices for NVIDIA, AMD (ROCm and DirectML), Intel, Apple and CPU-only; the
out-of-memory retry and what is learned from it.

Not verified: the real diffusers calls in `Engine` (loading, prompt-embedding reuse, TAESD decode, offload
switching between text-to-image and image-to-image), a real CUDA crash or out-of-memory kill of the worker, real
free-memory readings from `nvidia-smi`, `rocm-smi` and torch (only parsers and stand-ins are tested), whether the
memory estimates match real cards, DirectML / ROCm-on-Windows / XPU behavior, actual speed
and VRAM use, and the Windows registry/PowerShell probes on a real PC. First thing to try on the RTX 3080:
`/hardware`, `/create setup`, then `/image a cozy studio desk at night --seed 1`.
