# Retirement inventory

Immutable source snapshot of main at `88d7dd6c3d5f8104aff7e0d18f17eef0258e9f78`. All original tracked files are present at their previous paths. This is a preservation branch. Do not merge it into main.

## Retired and relocated paths

| Original path | Replacement on main | Reason |
| --- | --- | --- |
| `AGENTS.md` | `AGENTS.md` | Replace duplicated and conflicting agent rules with a single policy and a pointer. |
| `CLAUDE.md` | `AGENTS.md` | Replace duplicated and conflicting agent rules with a single policy and a pointer. |
| `TODO.md` | `TODO.md` | Keep only active work on main. Completed and speculative items remain in this snapshot. |
| `dev/LIVE_HANDOFF.md` | `.audit/agent-handoff.md` | Consolidated overlapping specification or session guidance |
| `dev/LOCAL_MODELS.md` | `docs/evidence/LOCAL_MODELS.md` | One authoritative location and subject category |
| `dev/MODULE_MAP.md` | `docs/evidence/MODULE_MAP.md` | One authoritative location and subject category |
| `dev/NEXT_SESSION.md` | `dev/README.md` | Consolidated overlapping specification or session guidance |
| `dev/answer_eval.py` | `dev/evaluations/answer_eval.py` | Duplicate evaluation or measurement |
| `dev/compute_quality.json` | `dev/evaluations/compute_quality.json` | Duplicate evaluation or measurement |
| `dev/measure_compute.py` | `dev/evaluations/measure_compute.py` | Duplicate evaluation or measurement |
| `dev/task_ledger.json` | `task_ledger.json` | Preserve both T-18 entries and the old R-series planning snapshot here. Separate the two tasks on main. |
| `dev/test_answer_eval.py` | `dev/evaluations/test_answer_eval.py` | Duplicate evaluation or measurement |
| `docs/AI.md` | `docs/architecture/AI.md` | One authoritative location and subject category |
| `docs/FEATURES.md` | `FEATURES.md` | One authoritative location and subject category |
| `docs/IDEAS.md` | `DECISIONS.md and docs/research/IDEAS.md` | One authoritative location and subject category |
| `docs/INTEGRATION_REVIEW.md` | `docs/evidence/INTEGRATION_REVIEW.md` | One authoritative location and subject category |
| `docs/ROADMAP.md` | `ROADMAP.md` | One authoritative location and subject category |
| `docs/RULES.md` | `docs/architecture/PRODUCT_RULES.md` | One authoritative location and subject category |
| `docs/STRUCTURE.md` | `docs/development/STRUCTURE.md` | One authoritative location and subject category |
| `docs/reference/ARCHITECTURE.md` | `docs/architecture/ARCHITECTURE.md` | One authoritative location and subject category |
| `docs/reference/BLUEPRINT_VIDEO_3D_AI.md` | `docs/research/BLUEPRINT_VIDEO_3D_AI.md` | One authoritative location and subject category |
| `docs/reference/COMPUTE_QUALITY.md` | `docs/evidence/COMPUTE_QUALITY.md` | One authoritative location and subject category |
| `docs/reference/FL_VALIDATION.md` | `docs/evidence/FL_VALIDATION.md` | One authoritative location and subject category |
| `docs/reference/GLOSSARY.md` | `docs/user/GLOSSARY.md` | One authoritative location and subject category |
| `docs/reference/GPU_VIDEO.md` | `docs/evidence/GPU_VIDEO.md` | One authoritative location and subject category |
| `docs/reference/HOW_TO_WORK.md` | `docs/development/HOW_TO_WORK.md` | One authoritative location and subject category |
| `docs/reference/LANGUAGE.md` | `docs/architecture/LANGUAGE.md` | One authoritative location and subject category |
| `docs/reference/LEARNING_STORAGE.md` | `docs/architecture/LEARNING_STORAGE.md` | One authoritative location and subject category |
| `docs/reference/LOCAL_AGENT.md` | `docs/user/LOCAL_AGENT.md` | One authoritative location and subject category |
| `docs/reference/MASTER_PLAN.md` | `docs/research/MASTER_PLAN.md` | One authoritative location and subject category |
| `docs/reference/MASTER_PLAN_V5_NOTES.md` | `docs/research/MASTER_PLAN_V5_NOTES.md` | One authoritative location and subject category |
| `docs/reference/MODULE_REFERENCE.md` | `docs/development/MODULE_REFERENCE.md` | One authoritative location and subject category |
| `docs/reference/ON_DEVICE.md` | `docs/evidence/ON_DEVICE.md` | One authoritative location and subject category |
| `docs/reference/OPERATIONS.md` | `docs/development/OPERATIONS.md` | One authoritative location and subject category |
| `docs/reference/PROFILES.md` | `docs/user/PROFILES.md` | One authoritative location and subject category |
| `docs/reference/ROADMAP_BLUEPRINT.md` | `docs/research/ROADMAP_BLUEPRINT.md` | One authoritative location and subject category |
| `docs/reference/SELF_REPAIR.md` | `docs/user/SELF_REPAIR.md` | One authoritative location and subject category |
| `docs/reference/SHARED_CONTRACTS.md` | `docs/architecture/SHARED_CONTRACTS.md` | One authoritative location and subject category |
| `docs/reference/TEACH_KAIYOU.md` | `docs/user/TEACH_KAIYOU.md` | One authoritative location and subject category |
| `docs/reference/UI_RULES.md` | `docs/architecture/UI_RULES.md` | One authoritative location and subject category |
| `docs/reference/WHITE_PAPER_IMAGINARY_HARDWARE.md` | `docs/research/WHITE_PAPER_IMAGINARY_HARDWARE.md` | One authoritative location and subject category |
| `docs/reference/WINDOWS.md` | `docs/evidence/WINDOWS.md` | One authoritative location and subject category |
| `docs/reference/diagrams/architecture.svg` | `docs/history/diagrams/architecture.svg` | One authoritative location and subject category |
| `docs/reference/diagrams/command_flow.svg` | `docs/history/diagrams/command_flow.svg` | One authoritative location and subject category |
| `docs/reference/diagrams/hardware.svg` | `docs/history/diagrams/hardware.svg` | One authoritative location and subject category |
| `docs/reference/diagrams/learning_layers.svg` | `docs/history/diagrams/learning_layers.svg` | One authoritative location and subject category |
| `docs/reference/guides/KaiYou Project Guide.docx` | `docs/history/guides/KaiYou Project Guide.docx` | One authoritative location and subject category |
| `docs/reference/guides/MASTER_PLAN_V5.docx` | `docs/research/guides/MASTER_PLAN_V5.docx` | One authoritative location and subject category |
| `kaiyou-app/CHANGELOG.md` | `CHANGELOG.md` | One authoritative location and subject category |
| `kaiyou-app/SPEC.md` | `docs/history/SPEC_ORIGINAL.md` | Consolidated overlapping specification or session guidance |

## Preserved branch history

Each SHA is a direct parent of this inventory commit. Use `git show <sha>:<path>` to read a file at its original path. The snapshot tree deliberately excludes unreviewed changes from these parents. No original branch was deleted.

| Local and remote names | Preserved tip | Commits outside main |
| --- | --- | --- |
| work-fix-agents, origin/work-fix-agents | `1193ff340264d7f61f6a7ce375fbf8e9ae84d39b` | 1 |
| work-fix-ui, origin/work-fix-ui | `9ed152c5b5c23d3bbdca16eef9a9ee370a244d13` | 1 |
| work-fl, origin/work-fl | `3856bdad297e233e0da208a826952e3f51fe3274` | 1 |
| work-hub, origin/work-hub | `12e013ea4e54be6a98ecfb6bfd3a67a42700c213` | 1 |
| work-integration-audit, origin/work-integration-audit | `5e89c449d5fde05716ba9b5cf6cdfefa4c1f4e6e` | 3 |
| work-ledger, origin/work-ledger | `66effaedc9554a448373b97be804ae0544a1be93` | 2 |
| work-single-model-clarity, origin/work-single-model-clarity | `91347fdf37ca67ee8981126802bab168c18b46ad` | 2 |
| work-system, origin/work-system | `bc6ec905ade57d565e7a70ca6f71b02f2f51603e` | 1 |
| work-tools, origin/work-tools | `3b445bed849d0195b613b1e1d9925d36a2f71b6c` | 1 |
| work-ui-layout, origin/work-ui-layout | `085956b34681b363ccc3d849c559d9dcf56bbb5b` | 5 |
| work/context-and-layout | `9edc4be84ad493acfc37aed1f550bd3abf391c24` | 1 |
| work/layout-cleanup, origin/work/layout-cleanup | `5888fe5c458934ec1cc0f21bea4b6c25fb54d335` | 1 |
| origin/fix/refresh-integrity-manifest | `94d9e4d692dd5417c7fbbf4f34bd21d548535adc` | 1 |
| origin/work/context-and-layout | `97113ceabedf7de84ee3040dd79f8aff6eab17fd` | 2 |
| origin/work/integrated-development | `65d169265a243f4c63acfdbc0e8866a2eab97068` | 2 |
| origin/work/workspace-cleanup | `8fbf0b3190516c29faec962add997a841fa73d97` | 2 |

Future retirements must append an inventory entry and preserve any conflicting path under a new snapshot directory. Do not replace existing material.
