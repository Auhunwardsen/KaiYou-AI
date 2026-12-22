# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Application development is paused pending owner direction. T-42 leads when authorized. Use the project authorities at startup. Keep current Ollama behavior distinct from independent inference and full NOCA. Preserve Blackhole, profile data and review boundaries. T-22 and T-48 require live device checks.

## Changes

- .github/workflows/ci.yml isolates each Windows desktop case in a fresh interpreter and profile and adds a Tk startup probe after failures in run 50975019887. Original cases retained. The exact cause of intermittent Tcl file access is unconfirmed.
- Updated docs/development/HOW_TO_WORK.md, dev/README.md, CHANGELOG.md, task_ledger.json, .audit/agent-handoff.md, kaiyou-app/docs/KAIYOU_SELF.md and SHA256SUMS.txt.
- Project authority and guide refresh at 7f59167. See `git show --stat 7f59167` for the document inventory. T-42 is still next.

## Verification

All 12 selected desktop tests passed locally with zero skips using the CI isolation strategy. Both package layouts passed. Check hosted results for the pushed SHA.

<!-- tracking -->
## KaiYou project status at checkpoint 45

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
