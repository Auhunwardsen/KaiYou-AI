# How KaiYou uses models, knowledge and tools

KaiYou should be able to pick up a project later, explain what it remembers, carry out authorized work and check the result. Changing the model should preserve the user's notes, preferences and verified procedures. This page separates what runs today from the approved direction. Specific runtime candidates remain under evaluation.

## What runs today

Chat and in-app review roles share a configured reasoning model. A shared pool gives foreground chat priority between calls. Image, video and 3D generation use separate specialist tools. Commands, saved preferences and local search can still be useful when the model is unavailable.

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
  G -->|changes something| Y[Blocked by the read-only gateway]
  K --> L[Local model<br/>Ollama, one shared lease]
  W --> L
```

## Removing the Ollama dependency

**Current implementation.** [KaiYouService](../../kaiyou-app/kaiyou/service.py) accepts an [InferenceProvider](../../kaiyou-app/kaiyou/inference.py). It defaults to [LLM](../../kaiyou-app/kaiyou/llm.py), which speaks Ollama's API. The default configuration uses `qwen3.5:9b`, `qwen3.5:4b` in lite mode and `nomic-embed-text` for embeddings. Hardware recommendations and saved profiles may differ. See [current model setup](../user/LOCAL_AGENT.md).

**Approved architecture.** Retire Ollama completely. KaiYou will manage models, reasoning, knowledge and orchestration and provide independent inference for its own workflows and NOCA. See [D-01 through D-04](../../DECISIONS.md). The local inference runtime, model distribution method and embedding replacement remain open. NVIDIA Nemotron 3 Nano 4B is a candidate for comparison. Model selection and computer interaction are separate decisions.

| Responsibility | What needs to survive migration |
| --- | --- |
| Chat and reviews | Stream tokens, cancel during load and generation, handle structured output and tool calls, and share one reasoning lease. |
| Knowledge | Preserve original records and source IDs. Check embedding identity and dimensions before reuse. Rebuild incompatible vectors from source and verify recall. |
| Setup and diagnostics | Replace provider-specific discovery, downloads, settings, health probes, errors and status keys. Check first run, upgrades, offline startup and older clients. |
| Resource management | Release owned resources, respect games and audio work, and recover from insufficient memory. Keep useful paths for CPU and non-NVIDIA systems. |
| Evaluation | Use identical prompts, documents and disposable profiles. Compare correct answers, unsupported claims, tool refusals, first-token delay, peak RAM/VRAM and cancellation. Record failures and a rollback procedure. |

The interface alone does not complete the migration. `brain.py` still handles `OllamaError`, `service.py` exposes an `ollama` status field and `pctools.py` probes the local server directly. The [six-case answer evaluation](../../dev/evaluations/README.md) currently exercises the existing provider. Repeat it with a candidate before changing defaults.

## NVIDIA NOCA and application interaction

[NVIDIA Open Computer Agent](https://github.com/NVIDIA/NOCA) is the approved core computer-interaction and execution component. The full integration will use KaiYou’s independent model endpoint. NOCA Lite is optional under [D-03](../../DECISIONS.md). KaiYou currently has no live NOCA integration.

Prefer a direct command or API when available. For an unfamiliar interface, the proposed flow is to identify the goal, check permission, try a bounded interaction, verify the resulting application state, then record a reusable procedure with its prerequisites. Check the application version and permissions each time. A successful run never grants future authority.

The [synthetic transcript fixture](../../dev/evaluations/noca/README.md) exercises KaiYou rendering only. A first computer-use trial would inspect wide and narrow tables in a disposable VM with fabricated data, no personal credentials or shared drives, and no shell or live desktop access. Compare observations with the expected rows and review the action log. No trial result is claimed.

## What it means to remember a task

Suppose a user asks KaiYou to improve video generation while a music project is playing. A useful answer needs the user's priority, the current audio workload, earlier timings and the outcome of a comparable job. A saved benchmark alone cannot establish current free memory.

| Information | Current evidence | Next check |
| --- | --- | --- |
| Preferences and facts | `/teach`, `/preferences` and profile records | Correct a preference, relaunch and check another profile cannot retrieve it through the app. |
| Project history and sources | Stored conversations, indexed files, references and `/sources` | Distinguish a cited passage from a model inference. Replace or remove a source and retest. |
| Procedures and results | Recipes, behavioral events and versioned HexStore records | Check freshness, input versions, scope and successful output before reuse. |
| Live conditions | Hardware probes, resource checks and job status | Recheck before starting work. Defer or stop if the foreground workload changes. |
| Mistakes and uncertainty | Corrections, recorded failures and missing-evidence evaluation cases | Reject stale advice, report unknowns and verify a correction on a repeat task. |

The longer-term goal is to connect these records across authorized tasks. Preserve origin, revision, scope, timestamp and verification evidence. A retrieved note can inform a decision. It cannot authorize a command. See the [storage guide](LEARNING_STORAGE.md) and [integration roadmap](../../ROADMAP.md).

## Connecting records across tasks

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
[master plan](../research/MASTER_PLAN.md).

One research proposal would add a small `links` table in the existing database (from, to, weight, last used).
A link grows when two items help the same accepted answer or task, fades when unused, is removed when weak, and has a
size limit. Search follows strong links one step. It ships only if `dev/evaluations/answer_eval.py` scores better with links than
without, at no noticeable cost in speed. Web items may not strengthen links by themselves, so a bad page cannot spread.

## Blackhole and HexBin in the network

The owner's engine is the network's long-term memory, not an extra. New parts build on it and do not replace it.

| Part | Job | State |
| --- | --- | --- |
| Blackhole (`absorb.py`) | Takes in inbox files, stores each once, compressed and checked, and keeps tested recipes for this PC | Runs by itself when idle, while the Hub is open |
| HexBin (`webmind.py`) | Fetches approved pages within the daily limit and keeps verified monthly files | Runs when web learning is on |
| HexStore (`hexstore.py`) | Stores versioned records, including agent outcomes. `agent_runtime/neural.py` can return references to related records. | Implemented. Verify access and freshness before expanding automatic context. |
| Links table | A possible reference between records, with origin and revision | Proposed. No production dependency. |

Rule for the links: they point to what the engine stores and never copy it. The engine files stay unedited; KaiYou adds
to them from `absorb.py` and `webmind.py`.

## Experimental objective for imaginary compute

T-60 tests how much real work can be avoided. Blackhole can deduplicate stored input. HexStore can retain versioned results. Virtual compute can derive or retrieve some answers before dispatch. The shared slices policy currently permits one heavy lease across participating paths. These are distinct mechanisms.

For Game Maker, start with a dependency graph for each scene. When a texture changes, invalidate derived material previews and affected builds while retaining unrelated audio. Check origin, permission, version, settings and output integrity before reuse. Reserve actual resources for each runnable step, prioritize foreground input and audio, and pause or serialize work under pressure. The [roadmap comparison](../../ROADMAP.md) must show whether overlap helps after accounting for storage, retrieval, compression and transfer costs.

## When it runs

| State | What runs |
| --- | --- |
| Open and in use | Chat first. Background work waits |
| Open and idle | One learning step at a time, if the PC is free |
| Game, audio work, battery or busy PC | Background work can defer. The app can request a model unload. Actual resource release depends on the backend. |
| Closed | The Hub stops its workers and starts no learner, including for older profiles. |

## Who decides what

1. **The user** controls consent for consequential actions. Check each command’s confirmation path. The tier registry alone does not enforce a prompt for every operation.
2. **KaiYou** answers, picks tools and supervises. Chat goes before background work.
3. **Roles** are bounded workers started by `/team`. They can read and advise. They cannot change files or start more
   work without limits: at most 15 tasks, 3 levels, and a budget of calls, context and time.
4. **Learners** can index approved sources during idle time. Candidate code changes have a separate review process.

## What it remembers

| Layer | Holds | Where |
| --- | --- | --- |
| Preferences | What the user told it with `/teach`, and the inner prompt | `preferences.py`, `inner_prompt.py` |
| Knowledge | Chats, facts, notes, imported files, saved web articles | `store.py`, `absorb.py`, `web_index.py` |
| Behavior | Which settings worked or failed on this PC | `learn.py` |
| Archive | Compressed reference store | `engines/` (Blackhole / HexBin) |
| Agent results | Review status and shared outcome records | `data/agent_tasks.json` and `data/hexstore.khs` |

Learning adds reference material and preferences. It does not retrain the model, and the docs must not claim it does.

## How it learns

| Source | When | Limits |
| --- | --- | --- |
| Conversation and corrections | During chat | Stays in the profile |
| Files and folders the user adds | On request, watched files when idle | Text up to 32 MiB a file |
| The web (subYous) | Idle and switched on, or `/learnweb focus` | Configured bandwidth limit, daily cap and approved sources |
| Its own errors and slow commands | Idle | Testing copy only, applied on yes |

## Open knowledge questions

1. **Trust.** Built: every passage is marked you, file, learned or web, in that order, and web text cannot push out the
   user's own. Next: check with a real model, and languages other than English.
2. **Why.** `/sources` lists references for an answer. It does not yet say which fact supports which claim.
3. **Undo for learning.** Take a snapshot before a large import or learning run.
4. **Not sure.** Say so when nothing relevant was found.
5. **Measured quality.** `dev/evaluations/answer_eval.py` has six cases. It needs more before it can gate a release.
6. **Roles that plan.** The user picks roles now. Automatic planning waits until reviews prove useful.

## Which guides can inform automatic recall?

The Hub and Blackhole seeder read [the catalog](../catalog.json). Both use explicitly selected current user and application documents. Plans, research, evidence, history and generated reports stay outside automatic selection. Manual imports are a separate user choice. See [knowledge storage](LEARNING_STORAGE.md) for upgrade behavior.
