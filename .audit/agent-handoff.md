# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Application development remains paused. Reorganization at 63bdf02 preserved older work on retired at cdf2ae8. Keep that branch separate. T-22 has partial desktop adoption. Theme and scaling still need live review.

## Changes

- AGENTS.md, TODO.md, CHANGELOG.md and task_ledger.json define the shared workflow and correct the UI status.
- dev/validate_repo.py, dev/test_validate_repo.py and .github/workflows/ci.yml enforce checkpoint updates and allow an empty queue.
- .audit/agent-handoff.md and kaiyou-app/docs/KAIYOU_SELF.md share ledger-derived status. Only the self-guide enters automatic recall. kaiyou-app/tests/test_guide_workers.py checks real guide retrieval with an isolated store.
- Refreshed .audit/repo-map.md, .audit/feature-map.json and SHA256SUMS.txt.

## Verification

Local verify.py passed for 518 files. Both layouts, ledger validation and 1,660 command cases passed. Repository, board and guide tests passed (26 passed, one Windows symlink skip). Check GitHub Actions for the committed SHA before resuming.

<!-- tracking -->
## KaiYou project status at checkpoint 39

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

### Blocked work

None recorded.

### Open bugs

None recorded.

### Queued tasks

T-19, T-43, T-44, T-45, T-46, T-47, T-48
<!-- end tracking -->
