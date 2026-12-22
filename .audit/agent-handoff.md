# KaiYou-AI agent handoff

Read [agent instructions](../AGENTS.md) and [active work](../TODO.md). Use the single checkout on main.

## Context

Application development is paused pending owner direction. T-42 leads when authorized. Use the project authorities at startup. Keep current Ollama behavior distinct from independent inference and full NOCA. Preserve Blackhole, profile data and review boundaries. T-22 and T-48 require live device checks.

## Changes

- README.md, PROJECT.md, FEATURES.md, DECISIONS.md, ROADMAP.md, TODO.md, CHANGELOG.md, START HERE.md and QUICK START.txt reconcile present behavior, vision, requirements and setup.
- AGENTS.md, dev/README.md, dev/agent_scope.py, dev/validate_repo.py, dev/test_validate_repo.py and .github/workflows/ci.yml add startup context, guide coverage and full push comparison.
- docs/README.md, docs/architecture/{AI,ARCHITECTURE,LEARNING_STORAGE,PRODUCT_RULES,SHARED_CONTRACTS,UI_RULES}.md and docs/development/{HOW_TO_WORK,MODULE_REFERENCE,OPERATIONS,STRUCTURE}.md align architecture, usage and tests.
- docs/user/{GLOSSARY,LOCAL_AGENT,PROFILES,SELF_REPAIR,TEACH_KAIYOU}.md and kaiyou-app/docs/{AGENT_RUNTIME,CREATE,EXTENDING,KAIYOU_SELF,MARKDOWN,MODEL3D,SKIN_STUDIO}.md correct permissions, defaults, limits and tools.
- Updated README.md in fl-companion, project-board, kaiyou-app, kaiyou-app/kaiyou and kaiyou-app/kaiyou/ui. Updated only the docstring in kaiyou-app/kaiyou/__init__.py.
- Refreshed task_ledger.json, .audit/agent-handoff.md, .audit/repo-map.md and SHA256SUMS.txt. No runtime behavior changes.

## Verification

Local checks passed for 519 manifest files, 87 catalog entries, 14 indexed guides, 54 ledger tasks, both package layouts and 1,660 command cases. Focused tests had 235 passes and five Windows skips (symlink and process fixtures). Check Actions for the matching SHA. Full live desktop, model and device validation remain outside this documentation pass.

<!-- tracking -->
## KaiYou project status at checkpoint 44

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
