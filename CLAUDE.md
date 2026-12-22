@AGENTS.md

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
