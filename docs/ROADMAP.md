# Roadmap

Order, not dates. One stage is finished before the next becomes the focus. Status per feature: [FEATURES.md](FEATURES.md).

Research and performance ideas from the v5 plan, and what is real in them: [MASTER_PLAN_V5_NOTES.md](reference/MASTER_PLAN_V5_NOTES.md).

## Now: 1.6, organized and trustworthy

1. KaiYou name everywhere, one docs folder, save-first Git rule.
2. Finish T-09: fault tests for Skin Studio and Editor previews (worker death, timeout, out of memory, closing
   mid-render).
3. Undo gaps: `/clean` and the Chrome cache clear are recorded now. Audit the remaining commands.
4. Closed means closed: built, also after a crash. Try it with a real Ollama and on macOS.
5. Check that every cache, log, backup and test copy has a size limit. Record idle processor and memory use.
6. First right-panel layout slice: the Hub has a resizable, saved details panel; keep the shared design adaptable as more windows adopt it.
7. Review the saved branches below, keep what is better, delete the rest.

## Next: 1.7, a brain you can trust

1. Trust levels are built; check them with a real model.
2. "Why did you say that" on top of `/sources`.
3. Snapshot and undo for learning.
4. "I am not sure" when nothing relevant was found.
5. Larger answer evaluation, run before each release. It comes first, because item 6 is judged by it.
6. Links between related items, built on what Blackhole and HexBin store, so memory works as one connected network
   ([AI.md](AI.md)).
7. Keep learning inside the open Hub. Verify exit on older profiles with the former tray option enabled.

## Then: 1.8, studios

1. Exact frame timing everywhere, then proxies, then a simple multi-clip timeline.
2. CS2: seed preview, smoother surfaces, knives and gloves.
3. Music and sound from a description, through the same worker, queue and memory checks as pictures.
4. Coding help that reads a project folder and proposes changes as a diff.
5. Extend the collapsible right-hand panel consistently across the creative studios.

## Later: 2.0, Game Studio

Find Unreal, create and open projects, exchange assets, build and test. It starts after the shared project format is
used by two real apps. Full checklists: [master plan](reference/MASTER_PLAN.md).

## Needs real hardware or the owner

Real text-to-video, a real GPU crash, AMD and Intel encoders, installers on a clean PC, compiling the Craft patches,
and the decisions listed in [IDEAS.md](IDEAS.md).

## Saved branches to review

At b2b1034 the old menu branch was merged. Review the remaining patches against current main.
Check work-fix-agents, work-fix-ui, work-integration-audit, work-ledger, work-single-model-clarity,
work-ui-layout and work/layout-cleanup as well as the branches below. Preserve unique work.

| Branch | Contains |
| --- | --- |
| `work-system` | File drop and desktop modules, smaller `gui.py` |
| `work-hub` | Dashboard changes |
| `work-tools` | Editor changes |
| `work-fl` | FL Companion layout and shared UI helpers |

### T-11 branch comparison after PR #27

- **Reproduced** at c52bb77 in a temporary profile. Open two HexStore handles on a missing
  file. After the first writes one record, the second returns no value at revision zero. A fresh handle
  reads the record. The read fix on work-shared-memory checks file identity before using cached records.
  Restore now applies exported record metadata even when values match and keeps local revision history.
  Lock recovery from `1193ff3` still needs separate review.
- **Overlapping** — 27 of 31 changed GUI functions on work-ui-layout have identical syntax trees
  in the current GUI. The details panel and capability tests already exist. Review the other four
  before retiring the branch. Work-fix-ui changes WorldTree in `9ed152c`.
- **Preserve for review** — work-fl adds ui_common.py, work-hub adds dashboard table menus,
  work-system adds a portable file-drop module and work-tools changes editor controls.
  Compare individual behaviors against current paths before porting anything from Nova.
- **History** — work-ledger contains older planning notes. Compare documents and binary assets on
  work-single-model-clarity and work/layout-cleanup separately. No branches or worktrees were removed.

## What is next, in order (historical checkpoint 28)

Finished and in git: T-18 (one slice policy), T-22 (partial - dashboard adopted the craft layer), T-23 (Studio
Bridge), T-32 (one entry point), T-33 (video as atoms), T-34 (interconnection + white paper), T-35 (the neural
system wired to the shared memory and the one slice).

Still open, most useful first:

1. **T-19 per-OS pools** - the slice policy must speak to Windows, Linux and macOS. Needs one decision first:
   where the pool definitions live.
2. **T-12 the gate** - the approval tiers exist and are wired; `commands.GATED_TIERS` stays empty until the owner
   names which commands must ask first.
3. **T-09 fault tests** - Interrupt a multi-file export and a live rendering device in a disposable profile.
   Mocked thumbnail, startup and scene recovery checks are in test_skins.py.
4. **T-11 branch review** - the remaining `work-*` branches: keep what is better, delete the rest.
5. **T-22 the rest of the GUI** - `skeletons.py` is used in the dashboard only; the chat window and the other
   windows still to adopt it.
6. **Wire `video_plan.render_frame` to the real `videogen` pipeline** so `/makevideo` gains ask-first, per-frame
   resume and one-frame peak load.
7. **Feed researched PBR reference values into the generated Blender material script** (`BLENDER_MAKE_MATERIAL`).

Re-measure after any change to the invented layer: `python dev/evaluations/measure_compute.py`, and
commit `dev/evaluations/compute_quality.json` with the change.
