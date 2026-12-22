# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Feature work remains paused. T-42 leads when authorized. Use full NOCA as the planned execution component. Lite requires a demonstrated benefit. The existing /lite model toggle is separate. Rust remains experimental pending whole-frame, fallback and resource evidence under T-48.

## Changes

- Fixed T-53 in .github/workflows/ci.yml and dev/evaluations/raster/raster.rs. The default toolchain supplies the Windows runtime. The minimal LLVM fallback is explicit. Updated dev/README.md and dev/evaluations/raster/README.md.
- Refreshed task_ledger.json, .audit/agent-handoff.md, kaiyou-app/docs/KAIYOU_SELF.md, .audit/repo-map.md and SHA256SUMS.txt. Scope automation landed at cba4091.

## Verification

Run 50969250953 failed at MSVC linkage. Default object compilation and 30 LLVM comparisons passed locally. Both layouts and 11 policy tests passed. Confirm the linked MSVC DLL in the next Actions run.

<!-- tracking -->
## KaiYou project status at checkpoint 42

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
