# Documentation index

[Start KaiYou](../README.md) · [First session](../START%20HERE.md) · [Desktop commands](../kaiyou-app/README.md) · [Catalog](catalog.json)

## Choose a starting point

- **Using KaiYou.** Start with [a first session](../START%20HERE.md), then check [features and limits](../FEATURES.md). For missing data, check the [selected profile](user/PROFILES.md) before importing anything again.
- **Understanding the project.** Read the [vision](../PROJECT.md), [current request path](architecture/ARCHITECTURE.md), [AI design](architecture/AI.md) and [language guide](architecture/LANGUAGE.md). The [roadmap](../ROADMAP.md) defines what remains to prove.
- **Changing the repository.** Read [AGENTS.md](../AGENTS.md), run `python dev/agent_scope.py` and inspect the [handoff](../.audit/agent-handoff.md). The board reports other work separately. Treat research and earlier release records as context.

## Authoritative documents

| Document | Responsibility |
| --- | --- |
| [README](../README.md) | Introduction and first run |
| [Project](../PROJECT.md) | Long-term vision |
| [Features](../FEATURES.md) | Implemented capabilities and verification limits |
| [Roadmap](../ROADMAP.md) | Approved development sequence |
| [Decisions](../DECISIONS.md) | Architectural decisions and boundaries |
| [TODO](../TODO.md) | Active work in order |
| [Task ledger](../task_ledger.json) | Task IDs, status and evidence |
| [Agents](../AGENTS.md) | Contributor and automation instructions |
| [Changelog](../CHANGELOG.md) | Changes and releases |

## How to read the catalog

**Current** describes the present product or workflow. **Approved** records a decision or direction that can precede implementation. **Proposed** is research. **Experimental** covers isolated trials and samples. **Historical** applies to the recorded revision or machine. **Deprecated** redirects to a maintained authority. **Generated** is output that can be replaced.

The `index` field explicitly selects a current user or application guide for both automatic retrieval and seeding. All other files are excluded by default. Manual imports are separate. Read the [storage guide](architecture/LEARNING_STORAGE.md) before migrating an existing profile.

When adding or moving a document, update its catalog entry, category links and references. Stage new paths, refresh the manifest as described in the [test guide](development/HOW_TO_WORK.md) and run `python dev/validate_repo.py`. Keep only one home for each subject. See the [retired inventory](https://github.com/Auhunwardsen/KaiYou-AI/blob/retired/RETIREMENT.md) for replaced material.

## User

- [Quick Start](../QUICK%20START.txt) · current
- [Your first session with KaiYou](../START%20HERE.md) · current
- [Glossary](user/GLOSSARY.md) · current
- [Current local model setup and tool calling](user/LOCAL_AGENT.md) · current
- [Local KaiYou profiles](user/PROFILES.md) · current
- [Self-repair and self-build (kaiyou/selfrepair.py, added 2026-12-18)](user/SELF_REPAIR.md) · current
- [Teach KaiYou your preferences](user/TEACH_KAIYOU.md) · current

## Application

- [Music production notebook](../Samples/Research%20notes.md) · experimental
- [FL Companion 1.2](../fl-companion/README.md) · current
- [KaiYou desktop guide](../kaiyou-app/README.md) · current
- [KaiYou runtime agents](../kaiyou-app/docs/AGENT_RUNTIME.md) · current
- [KaiYou Create - local pictures (and the setup for video and 3D)](../kaiyou-app/docs/CREATE.md) · current
- [Extend KaiYou without changing the core](../kaiyou-app/docs/EXTENDING.md) · current
- [KaiYou self guide](../kaiyou-app/docs/KAIYOU_SELF.md) · current
- [Markdown learning and local research](../kaiyou-app/docs/MARKDOWN.md) · current
- [/model3d](../kaiyou-app/docs/MODEL3D.md) · current
- [Skin Studio (CS2 weapon skins)](../kaiyou-app/docs/SKIN_STUDIO.md) · current
- [KaiYou application package](../kaiyou-app/kaiyou/README.md) · current
- [Blackhole experimental SDK](../kaiyou-app/kaiyou/engines/blackhole/README.md) · current
- [Desktop UI](../kaiyou-app/kaiyou/ui/README.md) · current

## Architecture

- [How KaiYou uses models, knowledge and tools](architecture/AI.md) · approved
- [Architecture](architecture/ARCHITECTURE.md) · current
- [Choosing a language for a subsystem](architecture/LANGUAGE.md) · approved
- [Knowledge and learning storage](architecture/LEARNING_STORAGE.md) · current
- [Product requirements](architecture/PRODUCT_RULES.md) · approved
- [Shared suite contracts](architecture/SHARED_CONTRACTS.md) · current
- [Desktop UI rules](architecture/UI_RULES.md) · approved

## Development

- [KaiYou-AI agent handoff](../.audit/agent-handoff.md) · current
- [Cross-platform source map](../.audit/repo-map.md) · generated
- [Claude policy pointer](../CLAUDE.md) · deprecated
- [Developing KaiYou](../dev/README.md) · current
- [Draft pull requests](../dev/git_workflow/README.md) · current
- [Test and extend KaiYou](development/HOW_TO_WORK.md) · current
- [Module reference](development/MODULE_REFERENCE.md) · current
- [Operating, backing up and packaging KaiYou](development/OPERATIONS.md) · current
- [Structure](development/STRUCTURE.md) · current
- [KaiYou production monitor](../project-board/README.md) · current
- [KaiYou production](../project-board/STATUS.md) · generated

## Research

- [Next-Gen Video Editing, VFX, & 3D Software Architecture Blueprint](research/BLUEPRINT_VIDEO_3D_AI.md) · proposed
- [Research notebook](research/IDEAS.md) · proposed
- [KaiYou Suite: Master Development Plan](research/MASTER_PLAN.md) · proposed
- [Master plan v5: what it means for KaiYou](research/MASTER_PLAN_V5_NOTES.md) · proposed
- [Blueprint plan: what the video / VFX / 3D blueprint means for KaiYou](research/ROADMAP_BLUEPRINT.md) · proposed
- [Imaginary hardware: answering before computing](research/WHITE_PAPER_IMAGINARY_HARDWARE.md) · proposed
- [Master Plan V5](research/guides/MASTER_PLAN_V5.docx) · proposed

## Evidence

- [Comparing implementations](../dev/evaluations/README.md) · experimental
- [Compute Quality](../dev/evaluations/compute_quality.json) · generated
- [NOCA synthetic transcript fixture](../dev/evaluations/noca/README.md) · experimental
- [CPU rasterizer benchmark](../dev/evaluations/raster/README.md) · experimental
- [Compute quality: speed, cost and what backs the claim](evidence/COMPUTE_QUALITY.md) · historical
- [FL Companion and FL Studio validation](evidence/FL_VALIDATION.md) · historical
- [Windows GPU video verification](evidence/GPU_VIDEO.md) · historical
- [KaiYou integration review](evidence/INTEGRATION_REVIEW.md) · historical
- [Local coding model experiments](evidence/LOCAL_MODELS.md) · historical
- [Module map and duplicates (T-02)](evidence/MODULE_MAP.md) · historical
- [On-device verification](evidence/ON_DEVICE.md) · historical
- [Windows verification and handoff](evidence/WINDOWS.md) · historical

## History

- [FilmCraft changes (branch kaiyou-content, base cc68f986)](../Craft%20Patches/filmcraft/CHANGES.md) · historical
- [PhotoCraft changes (branch kaiyou-content, base c0686f6b8)](../Craft%20Patches/photocraft/CHANGES.md) · historical
- [Development baseline](history/BASELINE_1_5.md) · historical
- [KaiYou Suite — Development Handoff](history/DEV_HANDOFF_1_5.md) · historical
- [KaiYou Suite: handoff for other AIs](history/HANDOFF_1_2.md) · historical
- [Verified improvements and open checks](history/IMPROVEMENTS.md) · historical
- [KaiYou next steps (git plus development)](history/NEXT_STEPS_1_5.md) · historical
- [Windows regression verification](history/REGRESSION.md) · historical
- [KaiYou 1.3 release handoff](history/RELEASE_1_3.md) · historical
- [KaiYou 1.5.1 source stability handoff](history/RELEASE_1_5_1.md) · historical
- [KaiYou 1.3.0 candidate handoff](history/RELEASE_CANDIDATE.md) · historical
- [Remaining work on development](history/REMAINING.md) · historical
- [Standing rules and decisions](history/RULES_AND_DECISIONS_1_2.md) · historical
- [KaiYou — personal local AI (shared spec for all builders)](history/SPEC_ORIGINAL.md) · historical
- [Status, unfinished work and ideas (2026-12-18, version 1.2.0)](history/STATUS_1_2.md) · historical
- [Earlier architecture diagram](history/diagrams/architecture.svg) · historical
- [Command Flow](history/diagrams/command_flow.svg) · historical
- [Hardware](history/diagrams/hardware.svg) · historical
- [Learning Layers](history/diagrams/learning_layers.svg) · historical
- [Kaiyou Project Guide](history/guides/KaiYou%20Project%20Guide.docx) · historical
