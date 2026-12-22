# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Feature work remains paused. T-42 leads when authorized. Use full NOCA as the planned execution component. Lite requires a demonstrated benefit. The existing /lite model toggle is separate. Rust remains experimental pending whole-frame, fallback and resource evidence under T-48.

## Changes

- Expanded docs/architecture/LANGUAGE.md with application-specific experiments after a read-only agent review. Keep Python host APIs, profile work by stage, and prioritize Skin Studio for the first native comparison. Craft patches target Rust upstream.
- Updated CHANGELOG.md and task_ledger.json (T-51 and verified T-53). Refreshed .audit/agent-handoff.md, kaiyou-app/docs/KAIYOU_SELF.md and SHA256SUMS.txt. No runtime or queue changes.

## Verification

All six jobs passed for 13d3f22 in run 50969755913, including hosted MSVC parity. Guide and package validation passed. Focused tests had 28 passes and one local symlink skip. verify.py runs in the commit hook.

<!-- tracking -->
## KaiYou project status at checkpoint 43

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
