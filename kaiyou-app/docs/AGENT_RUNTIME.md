# KaiYou runtime agents

Use `/team run research,testing | How should I check a mix for clipping?` to queue two local reviews and a supervisor summary. Use `/team status` for the latest plan, `/team status <id>` for an older one and `/team cancel <id>` to stop work. Open `/team` for role names.

Plans start on request. Up to 15 unfinished tasks share four worker slots and one model lease per running service. Chat takes priority between calls. Workers may consult local Knowledge. Reviews are suggestions and cannot change files. Objectives and results stay under the profile in data/agent_tasks.json. A restart preserves results and marks unfinished tasks interrupted.

## Which agent is involved?

| Entry point | Responsibility | Where to check |
| --- | --- | --- |
| `/workers` | Model-free inspection, indexing and summaries | Worker findings in the profile’s HexStore |
| `/team` | Read-only specialist reviews and a supervisor summary | `/team status` and the profile task file |
| `/jobs` | Generation and rendering work | Job panel and actual output files |
| Contributor agent | Repository changes under [AGENTS.md](../../AGENTS.md) | Git diff, task ledger, verification and handoff |

The runtime enforces at most 15 tasks created per plan including children, plus a limit of 15 queued or running tasks across the service. See [validation](../kaiyou/agent_runtime/validation.py) and [engine](../kaiyou/agent_runtime/engine.py). Four worker slots can share one model lease. A running call may delay other requests.

The proposed full NOCA execution path is outside this review runtime. Team membership grants no desktop control.

## Choose the right workflow

Use `/team` for review, `/jobs` for generation and the [project board](../../project-board/README.md) for externally reported work. A review can recommend an action. Its result does not grant permission to perform that action. This runtime has no live NOCA control.

## What exists today

- `kaiyou.agent_tools` provides native Ollama tool calling for bounded, read-only tools in KaiYou chat.
- `kaiyou.study_team` runs a cooperative local analysis pass over study topics; it is not a model-backed agent team.
- `kaiyou.jobs` provides background generation jobs; it does not delegate application tasks to agents.

The profile service provides the supervisor in addition to these components.

## Runtime map

| Module | Responsibility |
| --- | --- |
| `kaiyou/agent_runtime/roles.py` | Logical supervisor and worker-role names and descriptions |
| `kaiyou/agent_runtime/registry.py` | Static role catalog and lookup |
| `kaiyou/agent_runtime/contracts.py` | Plans, user-added role selections, bounded task, outcome, status, budget, and shared-context reference records |
| `kaiyou/agent_runtime/ports.py` | Executor, shared-model-pool and application-capability interfaces |
| `kaiyou/agent_runtime/supervisor.py` | submit/cancel/snapshot protocol (implemented by `engine.py`) |

The eight worker roles are Research, Learning, Developer, Creative, Optimization, Repair, Testing, and Deployment. KaiYou remains the primary intelligence and supervisor role. These are logical roles, not separate resident models.
Chat and all `/team` roles use the same configured local model client through one pool; roles cannot select or launch another model. The default pool has one lease, so model calls are serialized while the foreground chat takes priority between calls.

`AgentPlan.additional_roles` is the contract for adding logical agents to a task. It is not connected to the UI or executed yet. The future planner should only split work that can proceed independently, then cap actual concurrency by hardware and foreground load; the plan's requested parallelism is a ceiling, not a promise.

## What works now (tested with a fake executor and a fake model)

| Module | What it does |
| --- | --- |
| `validation.py` | `validate_plan`: unique ids, known roles, existing dependencies, no dependency or parent cycles, at most 15 tasks and 3 levels of parents, every budget filled in and bounded (hard ceilings per field). A task's unset budget field is inherited from its parent (or the plan); an unset plan field gets `DEFAULT_BUDGET` (8 model calls, 8 tool calls, 8192 context tokens, 300 s). A child may not exceed its parent's budget or hold a capability its parent lacks. A task repeating the objective and role of one of its ancestors is rejected. |
| `engine.py` | `AgentSupervisor` (submit, cancel, snapshot, plus `add_task`, `wait`, `describe`, `shutdown`). Dependency order, bounded parallelism (default 1, capped by the plan's `max_parallel_agents`). A failed, blocked or cancelled dependency blocks its dependents with the reason. Cancel works on queued and running tasks, a whole plan, and reaches children. Timeouts are enforced by the supervisor; a worker that ignores them is abandoned and its late result discarded. Waits while `polite.user_busy()` reports gaming, fullscreen or audio work. `submit` never blocks. |
| `services.py` | `TaskServices`, what a running task uses (`current_services()`): counted and bounded model calls, tool calls and context size; cancellation checks; owner-busy pause (waiting does not use the time budget, and a task paused over an hour is reported blocked); loop detection (the third identical tool call with identical arguments fails the task); `spawn_child`, which counts against the 15-task per-plan limit, including children and is validated like any task. |
| `pool.py` | `LocalModelPool`: a lease on the one configured model (1 slot by default). `foreground()` is for the chat and goes before any waiting background lease. A model call already running cannot be interrupted, so the chat waits for it. |
| `state.py` | `TaskStore`: JSON file `data/agent_tasks.json` under the KaiYou home folder (atomic replace, like the journal). After a restart a running task is `failed` ("interrupted ... not rerun") and a queued one is `cancelled`; nothing is rerun. A corrupt file is set aside as `.corrupt`. |
| `gateway.py` | `ReadOnlyGateway`: calls only capabilities the task permits and only the read-only set from `agent_tools`. Everything else raises `CapabilityBlocked` ("blocked, needs the owner's yes") and the task is reported blocked. Command tools also require a read-only entry in the T-06 registry. |
| `llm_executor.py` | `LLMAgentExecutor`: the real executor on the app's `llm.LLM` client; a chat and tool loop through the services, so every limit is enforced by the runtime. |

## Remaining limits

Users choose the worker roles. The supervisor combines reviews through dependencies. There is no automatic role planner, write permission or background self-deployment. Cancellation cannot interrupt an already running Ollama request. Each worker has three model calls, two tools, an estimated 8192 context tokens and a 180-second time budget. Results can be imperfect. Verify suggestions before applying them.
