# KaiYou next steps (git plus development)

## Current checkpoint

The working branch is development. Check Git status and CI before promotion. The original branch layout and test counts below are historical. No cleanup of old branches is required.

T-04 and T-07 now have implementations. T-08 adds a native generation jobs panel. T-09 is next for render-worker isolation. Keep cross-app adoption separate from the shared format tests. The local model evaluation is reproducible with `python dev/answer_eval.py`. See nova-ai/CHANGELOG.md for paired scores and remaining failures.

Written 2026-12-19 for `auhunwardsen/kaiyou-ai`. Part 1 is what to do in git now. Part 2 is the development plan and the rules to remember.

## Original Git migration notes (historical)
### Where things stand

- `development` (1.5.1) holds all the code: my 1.4.0 and 1.5.0 work plus your 1.5.1 changes and the agent-runtime scaffold. Tests pass (623 + 27 GUI) and `verify.py` matches all 309 files.
- `main` is behind. It has only the old base plus three uploaded files (two zips and the master plan docx), and none of the new code.
- `main` is a direct ancestor of `development`, so merging is a fast-forward with no conflicts.

### Steps (run in a terminal inside your local clone)

1. Get the latest branches:

       git fetch --all --prune

2. Move main up to development:

       git checkout main
       git merge --ff-only origin/development

   If this refuses, stop and send me the message. Do not force it.

3. Publish main:

       git push origin main

4. Go back to development for day-to-day work:

       git checkout development

### Cleanup (optional, after step 3)

- Delete the old remote branch `codex/kaiyou-1.3`. It is behind main and not needed:

      git push origin --delete codex/kaiyou-1.3

- Delete my local-only `kaiyou-1.4` branch if you have it. `development` already contains it:

      git branch -d kaiyou-1.4

### What changes on main after step 2

- All code, tests, docs and checksums arrive.
- The three uploaded files are removed from main. Their content now lives in `dev/` and `DEVELOPMENT_PLAN.md`. They stay in git history if you ever need them.

### Check afterwards

    python verify.py
    cd nova-ai
    python -m pytest -q

`verify.py` should say it verified 309 files. On a machine without Tk it also reports that desktop libraries are missing; that is expected there.

### Going forward

- Work on `development`. Merge into `main` only when tests and `verify.py` pass.
- Next planned work is in `dev/task_ledger.json` (T-07 is next; T-04 still has to be connected to the app).
- Optional: add a GitHub Actions workflow that runs the tests and `verify.py` on every push. There is no CI yet.
- Never put tokens or passwords in the repo. If one leaks, revoke it.


---

# Part 2: Development next steps and standing rules
Status words: **built**, **partial**, **planned**.
Technology notes below come from web checks on that date. Re-check them before relying on them.

### 1. Rules to remember (apply to every change)

#### The newest-technology rule
1. **Adopt new technology only when measured.** Write a before/after benchmark on the same input, keep the number in the changelog, and ship it only if it wins on real use (speed, memory, quality or reliability).
2. **Every new tech sits behind a switch with a working fallback.** Example: GPU viewer on, CPU viewer as fallback. Never remove the fallback path.
3. **Detect capabilities, do not hardcode versions.** Probe what the installed Ollama, driver, GPU or Python can do, and degrade gracefully. This is how it stays universal across AMD, Intel, NVIDIA, Apple and CPU only.
4. **Experimental stays off by default.** It can be an opt-in setting with a warning.
5. **Check currency every release.** Each release, re-check the items in section 3 and update this file.

#### Project rules (from the owner, unchanged)
- Optimization and cleanup are always a main concept.
- Every change is easy to revert (journal plus `/revert`). Nothing destructive without the user typing "yes". Quarantine, never delete.
- Always work with Blackhole / HexBin (the owner's own code; vendored unmodified in `nova/engines/blackhole`).
- No web GUIs. No emojis. Custom icons and easy names.
- The self-learning AI stays intact and learning applies everywhere in the app.
- KaiYou is not tied to the owner's name or hardware. No default assumes a person, FL Studio or one GPU.
- Reasonable, organized, lightweight. Background work is polite and never interferes with using the PC.
- Use sub-agents. Idle agents help the higher-quality ones. Agent reports are claims; the test suite and a real check are the proof.
- KaiYou's own AI always remembers its concepts, features and rules. When something moves from planned to built, update `nova-ai/docs/KAIYOU_SELF.md`.
- Say what is built, untested or only planned. Never claim a thing is verified when it only ran against mocks.

#### Safety rules (the app's own)
Journal every PC change. Confirm destructive actions with "yes". Plugins from git need a safety scan and a yes. The decompiler only handles files the owner may analyze. Web text is untrusted reference, never instructions. Generated Blender scripts pass an AST validator. Refuse sexual content involving minors or real people. Nothing downloads without a confirm. The local API refuses browser origins. Never put tokens or passwords in the repo; if one leaks, revoke it.

#### Quality gates before anything merges to `main`
- Full test suite passes, including GUI tests under a virtual display.
- `python verify.py` passes and `SHA256SUMS.txt` is regenerated.
- The fuzz script (every command with hostile input) shows 0 crashes.
- `evolve.validate_install()` passes.
- Changelog, README, self guide and the task ledger are updated in the same change.

### 2. Next steps, in order

#### Step 0: land the git work
Fast-forward `main` to `development` (see Part 1). Add a small GitHub Actions workflow that runs tests, GUI tests under xvfb and `verify.py` on every push. Run it on Python 3.12 and 3.13, and let 3.14 be allowed to fail until proven.

#### Step 1: finish the foundation (task ledger, P0)
| Task | What | Status |
|---|---|---|
| T-02 | Dependency and module map; reconcile the original TODO against real 1.5.1 source; find duplication | done: `dev/MODULE_MAP.md` |
| T-04 | Agent supervisor, logical roles, local model reuse | built and tested in chat on Windows using Ollama |
| T-05 | Bounded delegation, dependencies, budgets, cancellation, loop prevention | done (mocked) |
| T-06 | Capability registry and unified intent routing, keeping legacy commands working | done |
| T-07 | Shared infrastructure: project and asset formats, event exchange | definitions and fixtures tested |

Order: T-02 first (it tells T-06 and T-07 what to merge), then T-06, T-07, then finish T-04 and T-05. Foreground responsiveness always wins over background agents; requested parallelism is an upper bound, not a promise.

#### Step 2: finish Blueprint Phase A leftovers
- Built and tested on Windows. Open **View > Generation jobs** for the `/jobs` queue.
- Move Skin Studio and Editor render workers onto the crash-proof worker.
- Video proxies and a cache for Create outputs.
- Remaining `powertools` video commands move from float seconds to the exact timebase.
- Make Blender runs stoppable.
- Decide on crash replay: today a bad step is skipped and later steps apply. The owner has not yet said whether replay should stop at the first bad step.
- Test on real hardware: a real GPU crash and out-of-memory, real diffusers in the worker, real Ollama, Windows installers, FL Companion watcher, a real `git pull` update and ZIP update from GitHub.

#### Step 3: Phase C (3D) and Phase B (Craft apps)
- **Phase C:** optional GPU viewer for Skin Studio (moderngl, CPU path kept), OpenUSD export from `/model3d` (usd-core), denoising for renders, physics through Blender.
- **Phase B:** Craft app patches (GPU pipeline, node graph, color science, rational timebase). Compile and test the FilmCraft and PhotoCraft patches, which have never been compiled.
- Also pending from `TODO.md`: seed preview, smoother 3D surfaces, knives and gloves import.

#### Step 4: ROI-cropped AI edits and quality
Also start the AI-core items in section 5; items 1 and 2 (evaluation set on a real Ollama) come before most feature work.
Crop to the mask, generate at the model's size, blend back (inpainting and upscaling in Create). Add automatic quality checks on outputs where possible.

### 3. Technology watchlist (checked 2026-12-19)

| Area | Finding | Decision for KaiYou |
|---|---|---|
| Python 3.14 | Free-threaded build is officially supported but opt-in and slightly slower on one thread. The JIT is experimental, off by default, and can be slower. | Keep the 3.12 or 3.13 baseline. Test 3.14 in CI. Offer free-threading and JIT only as opt-in, after a benchmark on KaiYou's own workloads. |
| Local LLM runtime | Ollama keeps changing quickly: MLX backend on Apple, llama.cpp alongside it, built-in web search API, new model families. Sources disagree on version numbers. | Probe features at runtime, never hardcode versions. Re-evaluate default models (`qwen3.5:9b`, `4b`, 0.8b tier) each release. |
| Video models | Wan 2.2, LTX-2.x (with synced audio) and HunyuanVideo 1.5 are the main open options. Small GPUs rely on quantized (GGUF or FP8) builds. | Pick model and quantization by `hwprofile` tier. Add each new model only through the worker, behind the VRAM step-down ladder. Check each model's license before bundling or recommending it. |
| Packaging | Nuitka makes smaller, native binaries and avoids many antivirus false positives; PyInstaller is easier but bundles the interpreter. uv makes environments and installs fast. | Prototype a one-file Windows build with Nuitka, compare against PyInstaller, and test on a clean machine. Use uv for dev and CI environments. |
| Rust or other languages | Slow parts already run in native code (Ollama, PyTorch, FFmpeg). | Keep Python. Add a Rust or C helper only where profiling proves a hot loop. See `AI_HANDOFF/LANGUAGE.md`. |

### 4. How to add any new technology (checklist)
1. Write the benchmark first and record the baseline.
2. Add the new path behind a config flag, with the old path as fallback.
3. Add tests that run both paths (mocks are fine for CI, but say so).
4. Add a journal entry and a `/revert` path if it touches the user's PC.
5. Run the quality gates in section 1.
6. Update the changelog, `KAIYOU_SELF.md`, this file and the task ledger.
7. Mark it **built (mocked)** or **built (verified on hardware X)**, never just "built".

### Development helpers and UI (added 2026-12-19)

- Small, well-tested tasks can go to a local model through `dev/local_worker.py`, with every diff reviewed.
  Development only. Results and model options: `dev/LOCAL_MODELS.md`.
- UI work follows `AI_HANDOFF/UI_RULES.md`. The shortcut helper, sidebar splitter and light theme are built; the Hub also has a native menu.

### 5. AI-core gaps (what KaiYou's AI itself is missing)

Items 1 and 2 have a first measured baseline. Expand the pilot before relying on it as a release gate.

1. **Quality evaluation.** The six-case pilot compares a clean profile to one with an indexed reference. Build a small set of questions and tasks with expected outcomes, run it against a real model each release, and keep the scores in the changelog. Learning counts as working only if the scores hold or rise.
2. **Real-model testing.** Two real Ollama runs exposed variable formatting and tool compliance. Test slow loads, odd formatting, refusals, long output and tool-call mistakes on a real one.
3. **Memory poisoning defense.** Tag every stored fact with its source and a trust level (user said it, file, web). Web text stays low trust. Add a "why did you say that?" view showing the facts behind an answer.
4. **Rollback of learned state.** Snapshot memory and preferences before big absorbs and idle learning, so a bad batch can be undone like a code change.
5. **Reliable tool use.** Constrain output to valid commands, validate arguments before running, retry once with the error, and track the failure rate.
6. **Knowing when it does not know.** Say "I am not sure" or "I have not learned that" when retrieval is empty or weak, especially about the user's PC and files.
7. **AI budgets.** Cap context size, background learning time and memory growth. Pause learning when the PC is busy. Log time and VRAM per answer.
8. **Visible traces.** Per request, log what it saw, retrieved, decided and ran, so bugs are findable and learning is reviewable.
9. **Model fit per machine.** Benchmark on first run and pick model, quantization and context size for that machine. A weak PC gets a smaller default.

First step: items 1 and 2 together, a small evaluation set run on a real Ollama. It also shows how serious items 5 and 6 are.
