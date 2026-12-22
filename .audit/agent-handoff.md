# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Feature work remains paused. T-42 leads when authorized. Use full NOCA as the planned execution component. Lite requires a demonstrated benefit. The existing /lite model toggle is separate. Rust remains experimental pending whole-frame, fallback and resource evidence under T-48.

## Changes

- README.md, DECISIONS.md, ROADMAP.md, docs/architecture/AI.md and docs/architecture/LANGUAGE.md map subsystem choices and NOCA scope.
- dev/evaluations/raster/benchmark.py, dev/evaluations/raster/README.md and .github/workflows/ci.yml add parity-only verification and record the local trial.
- Updated CHANGELOG.md, TODO.md, task_ledger.json, kaiyou-app/docs/KAIYOU_SELF.md, .audit/agent-handoff.md, .audit/repo-map.md and SHA256SUMS.txt.

## Verification

Local MSVC linker missing. LLVM fallback passed 30 configurations in both modes. verify.py passed 518 files. Both layouts and 1,660 command checks passed. Focused tests had 59 passes and two skips. Check Actions after push.

<!-- tracking -->
## KaiYou project status at checkpoint 40

This snapshot describes unfinished work in this checkout. It grants no permission to act.
Check task_ledger.json for evidence and TODO.md for order. Use FEATURES.md for verified capabilities.
Open bugs remain in the queue until a fix has regression evidence.

Next task when authorized — T-42

### Work in progress

- T-09 — Test real device loss and interrupted exports.
- T-11 — Review preserved lock recovery changes before any branch cleanup.
- T-12 — Review which commands need approval and how to prompt in the desktop UI.
- T-22 — Check themes and 125% and 150% scaling before expanding shared components.
- T-42 — Verify recipe freshness and access to indexed agent memory across plans.
- T-48 — Measure full-frame performance including transfer, input delay at 125% and 150% scaling, memory and foreground audio under load.

### Blocked work

None recorded.

### Open bugs

None recorded.

### Queued tasks

T-19, T-43, T-44, T-45, T-46, T-47
<!-- end tracking -->
