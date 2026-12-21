# AI structure

KaiYou is one AI. The roles, learners and tools below are parts of it, not separate assistants. Chat and every runtime
agent role use the same configured local reasoning model through one shared pool; roles never launch or select
separate models. Image, video and other specialist generation backends are feature tools, not worker agents.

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

## NVIDIA NOCA evaluation

[NVIDIA Labs Open Computer Agent](https://github.com/NVIDIA/NOCA) runs computer-use experiments.
Its Go CLI manages a Python agent in OpenShell and a separate desktop target. It needs a model
endpoint. Keep the existing Ollama pool and use NOCA only as an optional external test harness.
No agent services are installed by KaiYou.

A first trial could use a disposable VM with a fake service, synthetic chat data and no personal
credentials. Ask the agent to inspect a streaming table at two window widths. Compare the visible
headings and row cards against test_transcript.py. Review approvals and recorded actions before
discarding the VM. Keep terminal access and live desktop control out of this trial.

## Local model evaluation

[NVIDIA Nemotron 3 Nano 4B](https://huggingface.co/nvidia/NVIDIA-Nemotron-3-Nano-4B-BF16)
is an open-weight text model under the NVIDIA Nemotron Open Model License.
[Ollama lists the local 4B tag](https://ollama.com/library/nemotron-3-nano:4b).
In a disposable profile, record the original model and lite setting. With download approval,
use `/model pull nemotron-3-nano:4b` and then `/model nemotron-3-nano:4b`.
Switching writes the chat setting and clears lite mode. Keep embeddings and graphics backends unchanged.

Compare first-token delay, peak memory and tool-call accuracy with the current model on the same
prompts. Check cancellation during load, shared access from /team, offline use, permission prompts
and fallback under memory pressure. Restore the original profile after testing. Live evaluation is pending.

## The idea: one connected network

The owner's goal is for KaiYou to work like a neural network: every part is connected, what one part learns helps the
others, and useful connections get stronger. In KaiYou that means:

| In a neural network | In KaiYou | State |
| --- | --- | --- |
| Neurons | Facts, files, preferences, commands and results | Built |
| Signals | Events each part reports when something works or fails (`learn.note`) | Built, not in every part |
| Weights | How strongly an item counts: use and confirmation raise it, time lowers it (`store.strength`) | Built for facts |
| Connections | Links between items that are used together, such as a song, its export preset and a note about it | Planned |
| Activation | A question wakes the closest items, then follows their links | Partial: closest items only |
| Learning from error | Corrections and failures lower what caused them | Partial |

This is a network of knowledge around the language model. It is not training the language model itself, which needs a
far larger computer than most users have. Small, optional fine-tuning is a later research item in the
[master plan](reference/MASTER_PLAN.md).

The missing piece is the links. Plan: one small `links` table in the existing database (from, to, weight, last used).
A link grows when two items help the same accepted answer or task, fades when unused, is removed when weak, and has a
size limit. Search follows strong links one step. It ships only if `dev/answer_eval.py` scores better with links than
without, at no noticeable cost in speed. Web items may not strengthen links by themselves, so a bad page cannot spread.

## Blackhole and HexBin in the network

The owner's engine is the network's long-term memory, not an extra. New parts build on it and do not replace it.

| Part | Job | State |
| --- | --- | --- |
| Blackhole (`absorb.py`) | Takes in inbox files, stores each once, compressed and checked, and keeps tested recipes for this PC | Runs by itself when idle, in the Hub and after closing |
| HexBin (`webmind.py`) | Fetches approved pages within the daily limit and keeps verified monthly files | Runs when web learning is on |
| Links table | Connects items by their Blackhole or HexBin source, so a link always leads back to stored, checked content | Planned |

Rule for the links: they point to what the engine stores and never copy it. The engine files stay unedited; KaiYou adds
to them from `absorb.py` and `webmind.py`.

## When it runs

| State | What runs |
| --- | --- |
| Open and in use | Chat first. Background work waits |
| Open and idle | One learning step at a time, if the PC is free |
| Game, audio work, battery or busy PC | Learning pauses and the model leaves graphics memory |
| Closed | Nothing, unless the user switched on **View > Keep learning after closing** (Windows) |
| Closed, switch on | One small process (`learner.py`, about 36 MB) with a tray icon: Open, Pause, Quit. Same idle steps and the same waiting for games. It never starts Ollama, so steps that need a model wait until one runs. It does not start with Windows |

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

1. **Trust.** Built: every passage is marked you, file, learned or web, in that order, and web text cannot push out the
   user's own. Next: check with a real model, and languages other than English.
2. **Why.** `/sources` lists references for an answer. It does not yet say which fact supports which claim.
3. **Undo for learning.** Take a snapshot before a large import or learning run.
4. **Not sure.** Say so when nothing relevant was found.
5. **Measured quality.** `dev/answer_eval.py` has six cases. It needs more before it can gate a release.
6. **Roles that plan.** The user picks roles now. Automatic planning waits until reviews prove useful.

## Development workflow roles

These roles describe the external development process, not models or processes KaiYou launches. They do not change
the single-model rule for the app's runtime.

| Who | Does | Does not |
| --- | --- | --- |
| Lead | Plans, reviews diffs, runs tests, integrates and approves releases | Hand over owner decisions |
| Optional helpers | One bounded task each, own branch and tests, report evidence | Merge to a release branch or overlap another helper's files |

A task for a helper states the goal, the files it may change, the check that proves it and what to report. Development
helpers are not bundled with or started by KaiYou. Details:
[runtime agents](../kaiyou-app/docs/AGENT_RUNTIME.md), [self-repair](reference/SELF_REPAIR.md),
[model setup](reference/LOCAL_AGENT.md), [storage](reference/LEARNING_STORAGE.md),
[local team](../dev/LOCAL_MODELS.md).
