# Working on KaiYou

## Current handoff

Main at b26e51f includes PRs #27 through #30. The stable checkout is `KaiYou-AI`.
Development resumed in `KaiYou-stability-work` on `work/resume-development`.
This batch restores exported HexStore record metadata and counts added and removed keys.
Lock recovery remains open for separate review under [T-11](../docs/ROADMAP.md).

## One pull request per batch

Use `KaiYou-stability-work` for current changes. `KaiYou-AI` holds the stable version on
`main`. A worktree gives a branch its own folder. Both folders share one Git history.
GitHub's **Compare & pull request** banner is optional. Repeated pushes update an open PR.

1. Check `git status -sb` and `git worktree list`. Commit the tested changes on the work branch.
2. Run `python dev/git_workflow/work_pr.py` for a preview, or choose **KaiYou Git - Preview** in VS Code.
3. Run `python dev/git_workflow/work_pr.py --publish` or choose **KaiYou Git - Publish draft** once.
   This pushes committed work and opens or finds the draft targeting main. GitHub CLI needs a signed-in account.
4. Keep pushing checkpoints to the same branch. Use the existing draft for the entire batch.
5. After owner approval and release checks, mark the PR ready. GitHub auto-merge can wait for
   required checks. If main moved, update the branch and rerun checks before merging.
6. After merge, run `git pull --ff-only` in the clean main checkout. Start new work from updated main
   or the applicable version branch. A closed PR never receives more commits.

Publishing fetches missing main history, skips identical file trees, then checks the returned draft URL and commit.
If verification fails after a push, check the linked PR before trying again.
The helper stops if a PR is already ready for review because pushing could trigger auto-merge.
The helper never merges, force-pushes, deletes branches or changes branch protection.
At b2b1034, main contained the previous stability batch through PR #26 and all of origin/development.
Check current history with `git fetch origin` and `git branch -r --no-merged origin/main`.
An unmerged commit can still have an equivalent patch on main. Inspect the diff before retiring a branch.
Track current progress in [the ledger](task_ledger.json) and [TODO](../TODO.md).

## Historical notes from checkpoint 11

- T-01 … T-08 done: baseline, module map, ledger, agent supervisor, delegation, capability registry,
  shared contracts, jobs panel.
- T-09 in progress: Skin Studio / Editor preview isolation. Fault tests for exports, thumbnails and
  mid-render hardware faults remain.
- T-10 done: `work-links` merged (explorer, media_text, readers and their tests).
- T-11 queued: review the saved `work-*` branches, keep what is better, delete the rest.
- T-12 in progress: permission tiers 0-3 and `/approvals`. The gate is wired (`commands._tier_gate`,
  `GATED_TIERS` is empty on purpose — the owner names which commands ask first).
- T-13 done: SQLite hygiene — WAL, `foreign_keys=ON`, `busy_timeout`, versioned migrations and a
  pre-migration backup in `store.py` and `learn.py`.
- T-14 done: embedding model identity — model name and measured vector size recorded; a change clears
  and re-embeds.
- T-15 done: `/diagnostics [folder]` writes a redacted ZIP; nothing is sent anywhere.
- T-16 done: parser fuzz tests and PSNR/SSIM golden checks in CI's preflight job.

`dev/task_ledger.json` is the source of truth. `docs/ROADMAP.md` is the order. `docs/FEATURES.md` is what
was asked for and its state. `docs/reference/MASTER_PLAN_V5_NOTES.md` says what in the v5 research is real.

## The `work-links` merge (done, T-10)

`work-links` was merged into `development` in checkpoint 11. What came across: `explorer.py`,
`media_text.py`, `readers.py` and their tests, plus the wiring in `brain.py`, `bandwidth.py`,
`learner.py`. What did not: the older docs and the `nova-ai/` leftovers — now archived under `archive/legacy/nova-ai/` — `development`'s docs and
1.6 code stayed. `commands.py` needed one hand resolution (both the explorer module and
approvals/diagnostics registered; explorer gets its own context when it runs in a thread).

The merge is committed (`820bea9`, then `f7c7f98` on `development`). Nothing else to do for it.

## Guard rails that must not change

From `AGENTS.md`, always: no web GUI (native tkinter only), never edit `kaiyou-app/kaiyou/engines/`,
works on any hardware, gaming first, every PC change journaled and undoable, smallest correct change,
standard library first, say what was tested, no secrets in the repo, Skin Studio is CS2 only.
Save first: `git fetch`, `git pull --ff-only`, commit and push after every finished step, never
force-push, never discard uncommitted work.

## Local status

Run `python dev/handoff.py` for a private status report. Keep LIVE_HANDOFF.md local.
