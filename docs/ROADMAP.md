# Roadmap

This is the order of work for the current checkout. See [features](FEATURES.md) for implementation evidence, [TODO](../TODO.md) for individual checks and [the AI design](AI.md) for the migration requirements. Version numbers in older plans are proposals.

## 1. Establish a knowledge and performance baseline

- Check recipe freshness and agent access before adding automatic context. Test corrections, conflicting sources, profile isolation, removed references and questions with no supporting evidence.
- Record answer quality, time to first token, cancellation and peak memory with the existing provider. Keep fixture results separate from live model results.
- Measure typing and redraw latency during streaming at 125% and 150% display scaling. Repeat during guide indexing and media generation. Check foreground audio on the 10 GB development GPU and record CPU fallback behavior.

## 2. Remove the Ollama dependency

Compare candidate local runtimes and models against that baseline. Test streaming, tools, shared access for `/team`, embedding replacement, setup, diagnostics, resource release and offline recovery. Validate both a fresh installation and an upgraded profile with Ollama absent. Keep a tested route back to the previous profile and runtime until migration passes.

## 3. Connect verified knowledge to actions

- Preserve provenance and check scope on every retrieval. Test a correction after restart and a repeat task after its inputs change.
- Compare linked retrieval with ordinary search. Require better answers without losing source traceability. Add import recovery and an explanation of which evidence supports each claim.
- Prefer existing tool integrations. Evaluate NOCA separately in an isolated VM. Require observable outcomes and an action record before considering a reusable procedure.
- Exercise [shared asset contracts](reference/SHARED_CONTRACTS.md) in two applications. Test duplicate notifications, interrupted delivery and recovery.

## 4. Optimize the parts users wait for

Profile the [language candidates](reference/LANGUAGE.md) separately. Compare full-frame times as well as raster timings, confirm visual parity, and keep a portable fallback. For T-09, test preview worker failure, cancellation and partial exports. Continue timeline, proxy, audio and asset exchange work against real projects.

## Reliability work throughout

Review undo gaps, cache and log bounds, shutdown of owned processes, agent budgets and resource contention. Keep old branch evidence until unique changes are understood. The [master plan](reference/MASTER_PLAN.md) and [v5 notes](reference/MASTER_PLAN_V5_NOTES.md) remain research references.

## Needs real hardware or the owner

Real text-to-video, a real GPU crash, AMD and Intel encoders, installers on a clean PC, compiling the Craft patches,
and the decisions listed in [IDEAS.md](IDEAS.md).

## Historical branch review notes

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

These were open at that checkpoint. Check the current queue before scheduling them.

1. **T-19 per-OS pools** - the slice policy must speak to Windows, Linux and macOS. Needs one decision first:
   where the pool definitions live.
2. **T-12 the gate** - the approval tiers exist and are wired; `commands.GATED_TIERS` stays empty until the owner
   names which commands must ask first.
3. **T-09 fault tests** - Interrupt a multi-file export and a live rendering device in a disposable profile.
   Mocked thumbnail, startup and scene recovery checks are in test_skins.py.
4. **T-11 branch review** - the remaining `work-*` branches: preserve unique work for owner review.
5. **T-22 the rest of the GUI** - `skeletons.py` is used in the dashboard only; the chat window and the other
   windows still to adopt it.
6. **Wire `video_plan.render_frame` to the real `videogen` pipeline** so `/makevideo` gains ask-first, per-frame
   resume and one-frame peak load.
7. **Feed researched PBR reference values into the generated Blender material script** (`BLENDER_MAKE_MATERIAL`).

Re-measure after any change to the invented layer: `python dev/evaluations/measure_compute.py`, and
commit `dev/evaluations/compute_quality.json` with the change.
