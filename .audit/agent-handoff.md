# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Planning only. Wait for owner direction. T-42 remains first in the existing queue. T-61 is the first visual milestone and covers the entire KaiYou Hub. T-56 and T-57 address command overload and all application surfaces. T-58 and T-59 put Game Maker inside the Hub with Unreal as the external target. T-60 tests storage, reuse and bounded concurrency.

## Changes

- README.md, PROJECT.md, ROADMAP.md, DECISIONS.md, FEATURES.md, TODO.md, task_ledger.json and CHANGELOG.md record objectives and distinguish them from the existing Godot starters and partial Unreal bridge.
- docs/architecture/{UI_RULES,AI,ARCHITECTURE,PRODUCT_RULES,SHARED_CONTRACTS}.md specify navigation, asset boundaries, resource comparisons and acceptance. Corrected palette shortcut against gui.py.
- Updated kaiyou-app/README.md, kaiyou-app/docs/KAIYOU_SELF.md, .audit/agent-handoff.md and SHA256SUMS.txt. No runtime changes.

## Verification

Local validation passed for 61 tasks, 87 catalog entries, 14 indexed guides, both layouts and 1,660 command cases. Focused tests had 171 passes and three skips (symlink and FFmpeg). Verify the matching GitHub Actions run after push. No live Unreal or performance results claimed.

<!-- tracking -->
## KaiYou project status at checkpoint 46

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

T-19, T-43, T-44, T-45, T-46, T-47, T-56, T-57, T-58, T-59, T-60, T-61
<!-- end tracking -->
