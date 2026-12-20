# Next session: start here

Read this first. It is the short hand-off for whoever (person or AI) picks up KaiYou next.

## Where things are

One folder, one checkout: `KaiYou-AI/`. It is on `development`. Branches are just branches.

```
git switch development      # the active 1.6 line
git switch main             # what users get
```

There are no extra worktrees any more. `KaiYou-next/` and `work/` were removed; their branches are
still in `git branch` and on GitHub, so nothing was lost. If you want a second folder, do not make one:
switch branches in `KaiYou-AI/`.

## Branches

- `main` — what users get. `/update` reads it. Currently `af4f12e`.
- `development` — the active 1.6 line. **Ahead of `main`** (31 commits at this writing). This is where new work lands.
- `work-links` — merged into `development` (T-10, checkpoint 11); the branch is kept as a record only.
- `work-*` — one piece each, mostly WIP snapshots. See T-11.
- `work-ledger` — ledger and structure edits; its content is already in `development`.

To see them: `git branch` (local) and `git branch -r` (on GitHub). Nothing is hidden in other folders.

## What is done (ledger checkpoint 11, 16 tasks)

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

## First command tomorrow

```
cd D:/Austin/Projects/KaiYou/KaiYou-AI
git fetch && git pull --ff-only
git log --oneline -5
python dev/handoff.py     # on the owner's PC; writes dev/LIVE_HANDOFF.md
```
