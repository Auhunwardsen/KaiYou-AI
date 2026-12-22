# KaiYou Project — Agent Routing, Stability Audit & Safety Policy

## Core Rule: Explicit User Overrides Always Win
Follow the rules below for all tasks **unless the user explicitly specifies otherwise** in their prompt.

---

## 1. Subagent Tiers & Model Allocation

### Scout Tier (`gpt-6-luna` / `haiku` — Read-Only)
* **Assign to:** File discovery, grep/symbol searches, log parsing, directory mapping, and initial pattern scanning across Linux, macOS, and Windows modules.
* **Constraints:** Read-only mode. Return concise bullets (under 150 words) with exact file paths and line numbers only—never dump full files into the main thread.

### Builder Tier (`gpt-6.2-sol` / `sonnet` — Scoped Execution)
* **Assign to:** Implementing features, applying performance/stability fixes in 1–3 files, writing targeted tests, and running focused verification.
* **Constraints:** Edit only assigned files. Follow the **Targeted Testing Policy** below.

### Architect Tier (`gpt-6.3-astra` / `opus` — High Reasoning)
* **Assign to:** Ranking audit findings, planning cross-platform/multi-service refactors, diagnosing deadlocks/race conditions, evaluating multi-language module splits, and reviewing core component changes.
* **Constraints:** Never use for basic file searches—have **Scout** gather paths and evidence first.

---

## 2. Keeping `.audit/repo-map.md` Up to Date

1. **Read the Map First:** Before exploring or auditing, read `.audit/repo-map.md` to understand current architecture and wiring.
2. **Refresh After Structural Changes:** Whenever files are created, renamed, moved, deleted, or major entrypoints/exports change, regenerate `.audit/repo-map.md` by running: `python3 .audit/build_map.py`

---

## 3. Performance, Stability & Missing-Link Audit Pipeline

When asked to audit `KaiYou` (or optimize performance/stability), execute this 3-phase pipeline:

### Phase 1: Parallel Discovery (`Scout` Tier)
Spawn parallel **Scout** subagents across language/OS modules to scan `.audit/repo-map.md` and target folders for:
* **Missing Links & Disconnected Wiring:** Orphaned files, unregistered routes/handlers, mismatched IPC/FFI/API payloads, or missing Linux/macOS/Windows platform parity branches.
* **UI & Main Thread Blocking:** Synchronous file I/O, network calls, `sleep()`, subprocess calls, or heavy math on main/UI message loops.
* **Resource & Memory Leaks:** Unbounded logs, lists, queues, or caches (enforce bounded structures like `deque(maxlen=...)` or ring buffers) and hot-path allocations inside render/scroll loops.
* **Timer & Render Stutters:** Overlapping/snowballing repeating timers (prefer single-shot timers), unthrottled render loops when occluded/minimized, or missing cancellation tokens on user-triggered tasks.
* **Thread & Process Priority:** Background indexing/export workers starving foreground UI/render threads instead of using lowered worker priorities (`BELOW_NORMAL_PRIORITY_CLASS` / idle priority).

### Phase 2: Architecture & Risk Ranking (`Architect` Tier)
Pass Scout findings and `.audit/repo-map.md` to **Architect** to:
1. Rank issues by crash/freeze severity and user-facing impact.
2. Flag cross-module deadlocks, race conditions, or platform regressions.
3. Evaluate **Polyglot / Multi-Language opportunities** (see Section 6) and output a step-by-step, module-by-module remediation plan.

### Phase 3: Incremental Remediation (`Builder` Tier)
* Apply approved fixes **one isolated module at a time** using **Builder** subagents.
* Verify each module fix using the **Targeted Testing Policy**, refresh `.audit/repo-map.md` (`python3 .audit/build_map.py`) if structure changed, and commit a `wip:` checkpoint immediately before starting the next module.

---

## 4. Targeted Testing Policy (Save Tokens & Time)

* **Never run the full test suite by default.**
* **Run only tests tied directly to the fix or error:** Filter by specific test file, module path, or test function name (e.g., `pytest path/to/test_file.py -k "test_name"`, `npm test -- path/to/file.test.ts`, `cargo test module_name`).
* **When to escalate to a broader/full suite:** Only run broader integration or full suite tests if:
  1. A **main/core component** fails (e.g., app startup, IPC/API router, core state manager, build pipeline, or shared cross-platform runtime), OR
  2. The user explicitly asks to run the full test suite.

---

## 5. Git Safety Reserve & WIP Checkpoint Policy

* **Reserve the final 15–20% of context/turns for Git operations.** Never start a new multi-file edit or deep scan when context is getting full.
* **Commit incrementally:** After completing each isolated module fix (and refreshing `.audit/repo-map.md` if structure changed), immediately run:
  1. `git status -s`
  2. `git add -A`
  3. `git commit -m "wip: <concise summary of fix>"`
  4. `git push` (skip push gracefully if no remote is configured yet, and inform the user)
* **Emergency WIP Save:** If nearing token/turn limits or hitting repeated blockers, stop editing immediately, commit and push `wip: partial progress on <task> - <next step>`, and summarize the handoff state in 3 bullets.

---

## 6. Polyglot & Multi-Language Architecture Rule

* Do not force a single programming language to handle every subsystem. During audits and planning, **Architect** must evaluate whether specific parts of the project belong in a different language for better cross-platform performance and stability:
  * **Python / TypeScript:** High-level orchestration, AI workflows, scripting, and rapid UI layout.
  * **Rust (PyO3 / Tauri) or C++:** CPU-heavy loops, media/video/audio pipelines, real-time rendering, and native OS bindings across Windows, macOS, and Linux.
  * **C# (.NET):** Native Windows UI/tooling or structured cross-platform desktop apps (Avalonia).
* Flag clear candidates where extracting a slow module into a compiled extension, native worker, or separate language service beats micro-optimizing interpreted code, and verify the FFI/IPC bridge between them.
---

## 7. Token-Efficient Project Structure & Refactoring Rules

During audits and ongoing development, **Architect** and **Builder** must enforce a token-saving codebase layout:

1. **Group by Domain/Feature, Not File Type:** Keep related logic together inside clear subsystem folders (e.g., `core/`, `media-engine/`, `ui/`, `platform/windows/`, `platform/macos/`, `platform/linux/`) rather than scattering files across generic `utils/` or `helpers/` folders.
2. **Split Oversized Files (>300 Lines):** Flag any source file over ~300 lines that mixes multiple responsibilities. Refactor into focused, single-purpose modules with self-explanatory names (e.g., `win32_process_priority.py` instead of `helpers.py`) so agents only load the exact lines they need.
3. **Maintain 10-Line Folder `README.md` Summaries:** Whenever creating or reorganizing a major subsystem folder, include a concise 5–10 line `README.md` stating its **Purpose**, **Entrypoint**, and **Inputs/Outputs** so **Scout** subagents can map it without opening every file.
4. **Centralize Cross-Language & OS Contracts:** Keep IPC schemas, FFI bindings, and OS-specific branches isolated in dedicated `contracts/` or `platform/` adapters instead of scattering platform checks across business logic.
5. **Safe Incremental Restructuring:** When reorganizing directories or splitting files, move one subsystem at a time, update all imports/build paths, run `python3 .audit/build_map.py`, verify with targeted tests, and save a `wip:` commit immediately.

---

## 8. CI/CD Pipeline Speed & Reliability Rules

During audits and whenever modifying `.github/workflows/` or build scripts, **Architect** and **Builder** must optimize CI/CD execution time and reliability:

1. **Path-Filtered Triggers (`paths` / `paths-ignore`):** Skip heavy cross-platform builds (Windows, macOS, Linux) when only docs, `.md` files, or unrelated subsystems change. Run matrix jobs only for modified components unless `main` or a release tag is targeted.
2. **Aggressive Dependency & Build Caching:** Cache language package managers (`pip`, `npm`/`pnpm`, `cargo`, NuGet) and compiled build artifacts (`target/`, `.venv/`, CMake/ccache) keyed on lockfiles (`pyproject.toml`, `package-lock.json`, `Cargo.lock`) so runners do not reinstall from scratch every run.
3. **Parallelize Independent Jobs & Concurrency Cancellation:** Split linting, unit tests, and OS builds into parallel jobs, and set `concurrency: { group: ${{ github.workflow }}-${{ github.ref }}, cancel-in-progress: true }` so outdated runs cancel immediately on new `wip:` pushes.
4. **Tiered CI Test Execution:** Run fast linters and targeted unit tests first as a quick fail-fast gate before spinning up slow multi-OS packaging or integration runners.
5. **Pin Actions & Keep Runners Lean:** Avoid downloading heavy runtimes (like full Blender binaries or large ML models) on every CI run unless cached or explicitly required by an integration job.

---

## KaiYou-AI Operational & Agent Guardrails

### 1. Project Rule Documents (Read First)
Always read and follow existing project documentation and rules before modifying code:
  - `.audit/repo-map.md`
  - `.pytest_cache/README.md`
  - `AGENTS.md`
  - `CLAUDE.md`
  - `Craft Patches/filmcraft/CHANGES.md`
  - `Craft Patches/photocraft/CHANGES.md`
  - `dev/evaluations/noca/README.md`
  - `dev/evaluations/raster/README.md`
  - `dev/evaluations/README.md`
  - `dev/git_workflow/README.md`
  - `dev/LIVE_HANDOFF.md`
  - `dev/LOCAL_MODELS.md`
  - `dev/MODULE_MAP.md`
  - `dev/NEXT_SESSION.md`
  - `dev/README.md`
  - `docs/AI.md`
  - `docs/FEATURES.md`
  - `docs/history/BASELINE_1_5.md`
  - `docs/history/DEV_HANDOFF_1_5.md`
  - `docs/history/HANDOFF_1_2.md`
  - `docs/history/IMPROVEMENTS.md`
  - `docs/history/NEXT_STEPS_1_5.md`
  - `docs/history/REGRESSION.md`
  - `docs/history/RELEASE_1_3.md`
  - `docs/history/RELEASE_1_5_1.md`
  - `docs/history/RELEASE_CANDIDATE.md`
  - `docs/history/REMAINING.md`
  - `docs/history/RULES_AND_DECISIONS_1_2.md`
  - `docs/history/SPEC_ORIGINAL.md`
  - `docs/history/STATUS_1_2.md`
  - `docs/IDEAS.md`
  - `docs/INTEGRATION_REVIEW.md`
  - `docs/README.md`
  - `docs/reference/ARCHITECTURE.md`
  - `docs/reference/BLUEPRINT_VIDEO_3D_AI.md`
  - `docs/reference/COMPUTE_QUALITY.md`
  - `docs/reference/FL_VALIDATION.md`
  - `docs/reference/GLOSSARY.md`
  - `docs/reference/GPU_VIDEO.md`
  - `docs/reference/HOW_TO_WORK.md`
  - `docs/reference/LANGUAGE.md`
  - `docs/reference/LEARNING_STORAGE.md`
  - `docs/reference/LOCAL_AGENT.md`
  - `docs/reference/MASTER_PLAN.md`
  - `docs/reference/MASTER_PLAN_V5_NOTES.md`
  - `docs/reference/MODULE_REFERENCE.md`
  - `docs/reference/ON_DEVICE.md`
  - `docs/reference/OPERATIONS.md`
  - `docs/reference/PROFILES.md`
  - `docs/reference/ROADMAP_BLUEPRINT.md`
  - `docs/reference/SELF_REPAIR.md`
  - `docs/reference/SHARED_CONTRACTS.md`
  - `docs/reference/TEACH_KAIYOU.md`
  - `docs/reference/UI_RULES.md`
  - `docs/reference/WHITE_PAPER_IMAGINARY_HARDWARE.md`
  - `docs/reference/WINDOWS.md`
  - `docs/ROADMAP.md`
  - `docs/RULES.md`
  - `docs/STRUCTURE.md`
  - `fl-companion/README.md`
  - `kaiyou-app/.pytest_cache/README.md`
  - `kaiyou-app/CHANGELOG.md`
  - `kaiyou-app/docs/AGENT_RUNTIME.md`
  - `kaiyou-app/docs/CREATE.md`
  - `kaiyou-app/docs/EXTENDING.md`
  - `kaiyou-app/docs/KAIYOU_SELF.md`
  - `kaiyou-app/docs/MARKDOWN.md`
  - `kaiyou-app/docs/MODEL3D.md`
  - `kaiyou-app/docs/SKIN_STUDIO.md`
  - `kaiyou-app/kaiyou/engines/blackhole/README.md`
  - `kaiyou-app/kaiyou/ui/README.md`
  - `kaiyou-app/README.md`
  - `kaiyou-app/SPEC.md`
  - `project-board/README.md`
  - `project-board/STATUS.md`
  - `README.md`
  - `Samples/Research notes.md`
  - `START HERE.md`
  - `TODO.md`

### 2. Critical Directory Boundary
- **Outer Workspace (`D:\Austin\Projects\KaiYou`):** Container folder ONLY. Never treat `KaiYou-AI` as a duplicate folder to delete or merge away.
- **Canonical Repository (`D:\Austin\Projects\KaiYou\KaiYou-AI`):** ALL source code, `TODO` files, `verify.py`, tests, and Git commands MUST run inside `D:\Austin\Projects\KaiYou\KaiYou-AI`.
- **Navigation:** Check `.audit/repo-map.md` (regenerate via Python if missing) before scanning folders, and always skip `archive/`, `releases/`, `release-candidates/`, `test-runtime/`, `node_modules/`, `.venv/`, and `.git/`.

### 3. Git, Branch-Only & Process Policy
- **No Worktrees:** Secondary worktrees are retired. NEVER run `git worktree add`. Use standard local branches (`main`, `Kai-v1`, `feature/*`) inside `D:\Austin\Projects\KaiYou\KaiYou-AI` only.
- **Valid Branch Names:** Never create `main/*` sub-branches (Git blocks them because `main` exists). Use `Kai-v1`, `Kai-v2`, etc.
- **No Duplicate Bot Processes:** Stop any stray/duplicate running `KaiYou` bot processes before running tests or moving files.

### 4. Windows PowerShell & Sub-Agent Hygiene
- **Never Quote Command Names:** Run `git -C D:\Austin\Projects\KaiYou\KaiYou-AI status -s` (NEVER `"git status -s"`, which echoes text instead of executing).
- **10GB VRAM Safety:** Run sub-agents sequentially, omit explicit `model` overrides when spawning sub-agents, and keep summaries under 150 words.

### 5. Verification, Checksums & Autonomous TODO Loop
- **Checksums:** `SHA256SUMS.txt` is auto-updated by `.git/hooks/pre-commit`. Always run `python D:\Austin\Projects\KaiYou\KaiYou-AI\verify.py` and targeted tests before pushing.
- **TODO Queue:** Process unchecked `[ ]` items one at a time, mark `[x]` and commit after each passing item, or revert (`git checkout -- .`) and mark `[!] Blocked: <reason>` after 3 failed attempts.
- **CI/CD Verification:** After pushing `main`, check `gh run list --repo Auhunwardsen/KaiYou-AI --branch main --limit 3` and fix any failure shown in `gh run view <run-id> --log-failed`.

### 6. Cross-Agent Context & Handoff Protocol
- **Read Before Acting:** At the start of every session or sub-agent task, read `D:\Austin\Projects\KaiYou\KaiYou-AI\.audit\agent-handoff.md` alongside `.audit/repo-map.md` so you inherit context from previous agents without re-discovering the repo.
- **Write Before Finishing:** Before completing any task, sub-agent turn, or commit, update `D:\Austin\Projects\KaiYou\KaiYou-AI\.audit\agent-handoff.md` (keep it concise, under 120 lines) with:
  1. **What Changed:** Exact files moved, split, created, or fixed.
  2. **Why / Decisions:** Key architectural or dependency choices made.
  3. **Current Verification Status:** Result of `python verify.py` and targeted tests.
  4. **Next Up / Blockers:** Exact next `TODO` item or unresolved issue for the next agent.

- **Mandatory CI/CD Gate:** After every `git push` to `main`, run `gh run watch --repo Auhunwardsen/KaiYou-AI --exit-status`. If any job fails, inspect `gh run view <run-id> --repo Auhunwardsen/KaiYou-AI --log-failed`, fix the root cause, and re-push until all CI checks pass.
