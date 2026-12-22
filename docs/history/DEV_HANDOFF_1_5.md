# KaiYou Suite — Development Handoff

## Repository checkpoint

- Active branch: `development`
- Source baseline: KaiYou 1.5.1, copied from the supplied full-source live handoff archive.
- Provenance: the archive passed ZIP integrity checking and its extracted `SHA256SUMS.txt` verified 296 files.
- The supplied master plan describes a 1.5.2 development candidate and reports 51 targeted passes, but that candidate's source and evidence were not included. Do not treat those claims as verified or assume its changes are present here.
- The separate development handoff marked dependency mapping and checkpoint work complete, but the corresponding graph and snapshot artifacts were absent. Those items have been reopened for evidence-based completion.

## Verified baseline

The full test suite passed on Linux with Python 3.12 in an isolated environment: **644 passed, 11 skipped**. The extracted source manifest verified 296 files, and the core runtime dependencies imported successfully. See [BASELINE.md](BASELINE_1_5.md) for the exact command and limitations.

This is a source/test baseline, not a Windows portable release or real-device validation. GPU pipelines, Ollama inference, FL Studio, and Windows installers/watchers still require their documented platform-specific checks.

## Resume

The structure-only runtime-agent scaffold is in `kaiyou-app/kaiyou/agent_runtime/`, with its scope and intended implementation order in `kaiyou-app/docs/AGENT_RUNTIME.md`. A task plan can record user-added roles and requested resource ceilings, but this adds no task execution, model pooling, dynamic workers, or autonomy. Its three focused contract tests pass. `T-04` is in progress for architecture and contract work; the functional supervisor and delegation (`T-05`) remain queued. Preserve response time by treating requested parallelism as an upper bound and prioritizing foreground responsiveness.

`T-02` is done: see [MODULE_MAP.md](../evidence/MODULE_MAP.md). Continue with `T-06`, the capability registry. Checkpoint 1 is the development-branch source-baseline commit. The capability registry and shared application infrastructure (`T-06` and `T-07`) remain queued.

The [master plan](../research/MASTER_PLAN.md) informed this handoff. For current guidance use the [task ledger](../../task_ledger.json) and [approved roadmap](../../ROADMAP.md). The 1.5.2 statements and agent assignments in the original handoff are historical, user-reported context only.
