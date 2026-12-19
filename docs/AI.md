# AI structure

KaiYou is one AI. The roles, learners and tools below are parts of it, not separate assistants, and they share one
local model.

```mermaid
flowchart TD
  U[User] --> R[Routing<br/>commands.py, intent.py]
  R -->|clear command| T[Tool or studio]
  R -->|question| K[KaiYou<br/>brain.py]
  K --> MEM[(Memory)]
  K --> RO[Read-only tools<br/>agent_tools.py]
  K -->|/team| SUP[Supervisor<br/>agent_runtime/]
  SUP --> W[Roles: research, learning, developer, creative,<br/>optimization, repair, testing, deployment]
  W --> G{Permission gate}
  G -->|read-only| RO
  G -->|changes something| Y[Blocked: needs the user's yes]
  K --> L[Local model<br/>Ollama, one shared lease]
  W --> L
```

## Who decides what

1. **The user** approves anything that changes the PC, downloads something or changes KaiYou's code.
2. **KaiYou** answers, picks tools and supervises. Chat goes before background work.
3. **Roles** are bounded workers started by `/team`. They can read and advise. They cannot change files or start more
   work without limits: at most 15 tasks, 3 levels, and a budget of calls, context and time.
4. **Learners** run when the PC is idle and only add knowledge.

## What it remembers

| Layer | Holds | Where |
| --- | --- | --- |
| Preferences | What the user told it with `/teach`, and the inner prompt | `preferences.py`, `inner_prompt.py` |
| Knowledge | Chats, facts, notes, imported files, saved web articles | `store.py`, `absorb.py`, `web_index.py` |
| Behavior | Which settings worked or failed on this PC | `learn.py` |
| Archive | Compressed reference store | `engines/` (Blackhole / HexBin) |

Learning adds reference material and preferences. It does not retrain the model, and the docs must not claim it does.

## How it learns

| Source | When | Limits |
| --- | --- | --- |
| Conversation and corrections | During chat | Stays in the profile |
| Files and folders the user adds | On request, watched files when idle | Text up to 32 MiB a file |
| The web (subYous) | Idle and switched on, or `/learnweb focus` | 1% of the connection, daily cap, approved sources |
| Its own errors and slow commands | Idle | Testing copy only, applied on yes |

## Known gaps, in order

1. **Trust.** Facts need a source and trust level (user, file, web), and web text must not outrank the user.
2. **Why.** `/sources` lists references for an answer. It does not yet say which fact supports which claim.
3. **Undo for learning.** Take a snapshot before a large import or learning run.
4. **Not sure.** Say so when nothing relevant was found.
5. **Measured quality.** `dev/answer_eval.py` has six cases. It needs more before it can gate a release.
6. **Roles that plan.** The user picks roles now. Automatic planning waits until reviews prove useful.

## Agents that build KaiYou

These are development helpers, separate from the AI inside the app.

| Who | Does | Does not |
| --- | --- | --- |
| Lead (a strong model) | Plans, reviews every diff, runs the full tests, merges, pushes | Hand over design decisions |
| Helpers (at most 5, small models) | One clear task each, own branch and folder, own tests | Merge, push or touch another helper's files |
| Local open-source team | Small overnight tasks on `local-model` | Large or design work; anything unreviewed |

A task for a helper states the goal, the files it may change, the check that proves it and what to report. Details:
[runtime agents](../kaiyou-app/docs/AGENT_RUNTIME.md), [self-repair](reference/SELF_REPAIR.md),
[model setup](reference/LOCAL_AGENT.md), [storage](reference/LEARNING_STORAGE.md),
[local team](../dev/LOCAL_MODELS.md).
