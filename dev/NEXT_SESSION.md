# Next session: start here

Read this first. It is the short hand-off for whoever (person or AI) picks up KaiYou next.

## Where things are

One folder, one checkout: `KaiYou-AI/`. It is on `development`. Branches are just branches.

```
git switch development      # the active 1.6 line
git switch main             # what users get
git switch work-links       # the one branch with big unmerged work
```

There are no extra worktrees any more. `KaiYou-next/` and `work/` were removed; their branches are
still in `git branch` and on GitHub, so nothing was lost. If you want a second folder, do not make one:
switch branches in `KaiYou-AI/`.

## Branches

- `main` — what users get. `/update` reads it. Currently `af4f12e`.
- `development` — the active 1.6 line. **Ahead of `main`** (31 commits at this writing). This is where new work lands.
- `work-links` — the one branch with big unmerged work (explorer, media-to-text, readers). Merge it (T-10).
- `work-*` — one piece each, mostly WIP snapshots. See T-11.
- `work-ledger` — ledger and structure edits; its content is already in `development`.

To see them: `git branch` (local) and `git branch -r` (on GitHub). Nothing is hidden in other folders.

## What is done (ledger checkpoint 10, 16 tasks)

- T-01 … T-08 done: baseline, module map, ledger, agent supervisor, delegation, capability registry,
  shared contracts, jobs panel.
- T-09 in progress: Skin Studio / Editor preview isolation. Fault tests for exports, thumbnails and
  mid-render hardware faults remain.
- T-10 queued: **merge `work-links`** (see below).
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

## The one merge that matters: `work-links`

`work-links` has 10 commits that no other branch has: `explorer.py`, `media_text.py`,
`readers.py` and their tests, plus small edits to `brain.py`, `commands.py`, `bandwidth.py`, `learner.py`.
A trial merge into `development` went through with **no conflicts** — but only because it was a
fast-forward-style merge that silently dropped `development`'s newer docs. Do not trust that.

Do it properly:

1. `git fetch origin`
2. `git switch -c merge/work-links development`
3. `git merge work-links`
4. Resolve conflicts **in favour of `development`** for docs that describe the newer behaviour:
   - `kaiyou-app/docs/KAIYOU_SELF.md` (development's tray/learning text is newer)
   - `docs/AI.md`, `docs/RULES.md`, `AGENTS.md` (the one-reasoning-model rule is newer)
   - `docs/STRUCTURE.md` (keep the branch table added in checkpoint 3)
   - `docs/reference/MODULE_REFERENCE.md`, `docs/reference/OPERATIONS.md`
5. Keep `work-links`' code changes to `brain.py`, `commands.py`, `bandwidth.py`, `learner.py` — they wire
   the three new modules in.
6. Drop `nova-ai/nova/appmenu.py` and `nova-ai/tests/test_appmenu.py` from the merge: they are leftovers
   from the old `nova-ai` name, not part of the app (see T-11).
7. Run from `kaiyou-app/`:
   `KAIYOU_HEADLESS_TESTS=1 PYTHONUTF8=1 python -m pytest -q -p no:cacheprovider tests`
8. `python dev/update_manifest.py` then `python verify.py`.
9. Commit, push the branch, open a PR to `development`, merge after CI.

Then update T-10 with the evidence and mark it done. T-11 (review the other `work-*` branches) can then
delete `work-links`, `work-media`, `work-readers`, `work-ui-layout`, `work-single-model-clarity`,
`restructure` and `work-menu` — all are merged or redundant.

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
