# KaiYou project docs

Start here. Each question has one home; if two files disagree, the one listed first wins.

| Question | File |
| --- | --- |
| What must never be broken? | [RULES.md](RULES.md) |
| What is KaiYou made of, and where does new code go? | [STRUCTURE.md](STRUCTURE.md) |
| How do the AI, its learning and its agents fit together? | [AI.md](AI.md) |
| What is KaiYou for, and what has been decided? | [IDEAS.md](IDEAS.md) (the universal-application idea, decisions, the layer table) |
| What was asked for, and is it done? | [FEATURES.md](FEATURES.md) |
| What gets built next, in what order? | [ROADMAP.md](ROADMAP.md) |
| Research and performance ideas (v5, reference only, not a task list) | [reference/guides/MASTER_PLAN_V5.docx](reference/guides/MASTER_PLAN_V5.docx) · [what it means for KaiYou](reference/MASTER_PLAN_V5_NOTES.md) |
| The invention in one document (ask before computing, imaginary hardware, compute fabric, one entry point) | [reference/WHITE_PAPER_IMAGINARY_HARDWARE.md](reference/WHITE_PAPER_IMAGINARY_HARDWARE.md) |
| What ideas are waiting, parked or declined? | [IDEAS.md](IDEAS.md) |
| How does the studio loop work (research -> plan -> measure -> act -> record -> remember)? | [IDEAS.md](IDEAS.md) "The studio loop" and `kaiyou-app/docs/KAIYOU_SELF.md` |
| What must a change update before it counts as finished? | [RULES.md](RULES.md) "Docs must evolve with the code" |
| Small open work items | [../TODO.md](../TODO.md) |
| Task state and evidence for coding agents | [../dev/task_ledger.json](../dev/task_ledger.json) |
| Start of a session: folders, branches, the next merge | [../dev/NEXT_SESSION.md](../dev/NEXT_SESSION.md) |

- `reference/` explains how one part works in detail. Still maintained.
- `history/` holds old plans, release notes and test reports. Do not update it or treat it as current. KaiYou does
  not index it, so it does not learn outdated statements about itself.
- User guides live in `../kaiyou-app/docs/`. `KAIYOU_SELF.md` there is what KaiYou knows about itself.
- `reference/guides/` holds the tour and research Word documents; keep them linked rather than loose at the root.

## Keeping it organized

1. A new idea goes in IDEAS.md. When the owner says yes, it becomes a row in FEATURES.md.
2. When it is scheduled, it gets a place in ROADMAP.md, and small steps go in TODO.md.
3. When it is built, update the FEATURES.md status with how it was checked, and `KAIYOU_SELF.md`, in the same commit.
4. Do not add another status or plan file. Extend one of the files above.
5. A decision, a refusal, a layering split or a concept goes in IDEAS.md under the section it belongs to, so the next
   agent does not have to re-derive it. Record the reason, not just the choice.
6. The `T-##` ledger (`dev/task_ledger.json`) is the only place task state and evidence live; the docs above
   describe intent and behaviour, never the status of a task.
| `reference/COMPUTE_QUALITY.md` | Speed and cost measurements that back the invented layer; how to re-run them |
