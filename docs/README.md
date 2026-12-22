# KaiYou documentation

[Project overview](../README.md) · [First session](../START%20HERE.md) · [Desktop command guide](../kaiyou-app/README.md) · [Glossary](reference/GLOSSARY.md)

## Use the app

| I want to… | Guide |
| --- | --- |
| Separate users or test a change safely | [Profiles](reference/PROFILES.md) and [backups and operations](reference/OPERATIONS.md) |
| Teach preferences and import notes | [Preferences](reference/TEACH_KAIYOU.md), [Markdown study](../kaiyou-app/docs/MARKDOWN.md) and [what is stored](reference/LEARNING_STORAGE.md) |
| Run a local model or review | [Current setup](reference/LOCAL_AGENT.md), [review roles](../kaiyou-app/docs/AGENT_RUNTIME.md) and [self-repair](reference/SELF_REPAIR.md) |
| Create media | [Pictures and video](../kaiyou-app/docs/CREATE.md), [3D](../kaiyou-app/docs/MODEL3D.md), [Skin Studio](../kaiyou-app/docs/SKIN_STUDIO.md) and [FL Companion](../fl-companion/README.md) |
| Track a job or project | Use `/jobs` for generation, `/team status` for reviews and the [board](../project-board/README.md) for reported tasks. |

## Understand the system

- [Features](FEATURES.md) separates implemented behavior, simulations and open work. [KaiYou's self guide](../kaiyou-app/docs/KAIYOU_SELF.md) describes the capabilities it can report.
- [AI and knowledge](AI.md) covers current retrieval, planned Ollama removal, model evaluation and NOCA's proposed role. [Architecture](reference/ARCHITECTURE.md) traces an actual request.
- [Source structure](STRUCTURE.md) locates subsystems. The [module reference](reference/MODULE_REFERENCE.md) pairs each workflow with a test. [Shared contracts](reference/SHARED_CONTRACTS.md) define application and asset exchange.
- [Language choices](reference/LANGUAGE.md), [compute measurements](reference/COMPUTE_QUALITY.md) and [integration review](INTEGRATION_REVIEW.md) describe tradeoffs and limits. See the [compute design paper](reference/WHITE_PAPER_IMAGINARY_HARDWARE.md) for the underlying proposal.
- [Roadmap](ROADMAP.md) gives the current order. [TODO](../TODO.md) lists checks. [Ideas and decisions](IDEAS.md) records alternatives and rationale.

## Contribute and verify

Start with [project instructions](../AGENTS.md), [rules](RULES.md) and [session checklist](../dev/NEXT_SESSION.md). Follow the [test guide](reference/HOW_TO_WORK.md) and [evaluation instructions](../dev/evaluations/README.md). Look up numbered work in the [task ledger](../dev/task_ledger.json).

Update the relevant guide when behavior changes. Record the evidence in Features and describe user-visible behavior in the self guide. Put proposed changes in Ideas, scheduled work in Roadmap and specific checks in TODO. Keep dated measurements with their device and test conditions.

## Reading older material

The [master plan](reference/MASTER_PLAN.md), [v5 notes](reference/MASTER_PLAN_V5_NOTES.md), [project tour](reference/guides/KaiYou%20Project%20Guide.docx) and [v5 proposal](reference/guides/MASTER_PLAN_V5.docx) provide context. Use the current roadmap for priorities. Files under `history/` preserve earlier releases and test reports. Leave them unchanged. Generated board snapshots describe the last recorded update.
