# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Feature work remains paused. T-42 leads when authorized. Use full NOCA as the planned execution component. Lite requires a demonstrated benefit. The existing /lite model toggle is separate. Rust remains experimental pending whole-frame, fallback and resource evidence under T-48.

## Changes

- AGENTS.md and dev/README.md require startup scope checks and documentation review. dev/agent_scope.py reports the current checkout and related guides. dev/validate_repo.py and dev/test_validate_repo.py check coverage and fresh review explanations.
- Updated task_ledger.json, CHANGELOG.md, .audit/agent-handoff.md, kaiyou-app/docs/KAIYOU_SELF.md, .audit/repo-map.md and SHA256SUMS.txt. TODO order unchanged.
- Prior commit d656bfc records the subsystem language decisions, optional NOCA Lite and Windows CI parity check. See `git show --stat d656bfc` for paths.

## Verification

Language pilot passed all 30 comparisons. Scope and package checks passed for both commits. verify.py passed 519 files and 1,660 command cases passed. Focused tests had 62 passes and one Windows symlink skip. Confirm Actions for the pushed SHA.

<!-- tracking -->
## KaiYou project status at checkpoint 41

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
