# KaiYou runtime agents

The working core of KaiYou's own locally operated agents (tasks T-04 and T-05). It is separate from ChatGPT/Copilot development agents. It is NOT connected to the GUI, chat, idle loop or any command: nothing starts by itself, and the only way to run it today is from code or tests.

## What exists today

- `nova.agent_tools` provides native Ollama tool calling for bounded, read-only tools in KaiYou chat.
- `nova.study_team` runs a cooperative local analysis pass over study topics; it is not a model-backed agent team.
- `nova.jobs` provides background generation jobs; it does not delegate application tasks to agents.

These are useful foundations, not a supervisor, dynamic worker system, or multi-agent runtime.

## Scaffold map

| Module | Responsibility |
| --- | --- |
| `nova/agent_runtime/roles.py` | Logical supervisor and worker-role names and descriptions |
| `nova/agent_runtime/registry.py` | Static role catalog and lookup |
| `nova/agent_runtime/contracts.py` | Plans, user-added role selections, bounded task, outcome, status, budget, and shared-context reference records |
| `nova/agent_runtime/ports.py` | Future executor, shared-model-pool, and application-capability interfaces |
| `nova/agent_runtime/supervisor.py` | submit/cancel/snapshot protocol (implemented by `engine.py`) |

The eight worker roles are Research, Learning, Developer, Creative, Optimization, Repair, Testing, and Deployment. KaiYou remains the primary intelligence and supervisor role. These are logical roles, not separate resident models.

`AgentPlan.additional_roles` is the contract for adding logical agents to a task. It is not connected to the UI or executed yet. The future planner should only split work that can proceed independently, then cap actual concurrency by hardware and foreground load; the plan's requested parallelism is a ceiling, not a promise.

## What works now (tested with a fake executor and a fake model)

| Module | What it does |
| --- | --- |
| `validation.py` | `validate_plan`: unique ids, known roles, existing dependencies, no dependency or parent cycles, at most 32 tasks and 3 levels of parents, every budget filled in and bounded (hard ceilings per field). A task's unset budget field is inherited from its parent (or the plan); an unset plan field gets `DEFAULT_BUDGET` (8 model calls, 8 tool calls, 8192 context tokens, 300 s). A child may not exceed its parent's budget or hold a capability its parent lacks. A task repeating the objective and role of one of its ancestors is rejected. |
| `engine.py` | `AgentSupervisor` (submit, cancel, snapshot, plus `add_task`, `wait`, `describe`, `shutdown`). Dependency order, bounded parallelism (default 1, capped by the plan's `max_parallel_agents`). A failed, blocked or cancelled dependency blocks its dependents with the reason. Cancel works on queued and running tasks, a whole plan, and reaches children. Timeouts are enforced by the supervisor; a worker that ignores them is abandoned and its late result discarded. Waits while `polite.user_busy()` reports gaming, fullscreen or audio work. `submit` never blocks. |
| `services.py` | `TaskServices`, what a running task uses (`current_services()`): counted and bounded model calls, tool calls and context size; cancellation checks; owner-busy pause (waiting does not use the time budget, and a task paused over an hour is reported blocked); loop detection (the third identical tool call with identical arguments fails the task); `spawn_child`, which counts against the 32-task creation limit and is validated like any task. |
| `pool.py` | `LocalModelPool`: a lease on the one configured model (1 slot by default). `foreground()` is for the chat and goes before any waiting background lease. A model call already running cannot be interrupted, so the chat waits for it. |
| `state.py` | `TaskStore`: JSON file `data/agent_tasks.json` under the KaiYou home folder (atomic replace, like the journal). After a restart a running task is `failed` ("interrupted ... not rerun") and a queued one is `cancelled`; nothing is rerun. A corrupt file is set aside as `.corrupt`. |
| `gateway.py` | `ReadOnlyGateway`: calls only capabilities the task permits and only the read-only set from `agent_tools`. Everything else raises `CapabilityBlocked` ("blocked, needs the owner's yes") and the task is reported blocked. `lookup_capability()` is the single function to replace when the shared command list (T-06) lands. |
| `llm_executor.py` | `LLMAgentExecutor`: the real executor on the app's `llm.LLM` client; a chat and tool loop through the services, so every limit is enforced by the runtime. |

## Not implemented

No planner (plans are built by the caller), no GUI, chat, idle-loop or command wiring, no model or Ollama test (the real executor was only tested with a fake model), no write or risky capabilities and no approval flow, no inter-agent messaging, no independent review loop, no checkpoint/resume of a half-finished task (it is reported failed instead), no hardware-aware parallelism (the cap is fixed, not measured), no idle-worker cleanup beyond one thread per running task, no workflow-learning loop. Foreground chat priority exists in the pool but the chat does not use it yet. A timed-out or cancelled worker thread cannot be killed; it stops at its next model or tool call. Task ids are unique forever in the task file, so a plan must use fresh ids.

## Intended implementation order

1. Define task validation, durable lifecycle storage, budgets, cancellation, and dependency-cycle rejection.
2. Let users add logical roles to a task; only create workers for useful, sufficiently independent subtasks.
3. Implement a supervisor that starts with sequential execution and explicit bounded worker creation.
4. Add a shared local-model lease provider; keep model loading outside role definitions and reuse loaded sessions.
5. Route capabilities through existing safe application boundaries. Reject ungranted operations and require approval for risky effects.
6. Preserve foreground responsiveness: reserve resources for the desktop, adapt concurrency to CPU/RAM/VRAM and active workloads, and queue or reduce work when limits are reached.
7. Pass context references and provenance, not copied memory stores. Treat agent findings as proposals until validated.
8. Add independent testing, completion/idle cleanup, checkpoint/resume, and evidence-backed quality/cost evaluation.
9. Reuse the same runtime for Game Studio, learning, repair, and cross-app automation only after the core lifecycle is reliable.

The runtime must stay local-first, operate without subscription APIs, bound model/tool/context/time use, stop or resume safely, and record measurable outcomes before optimizing delegation. Adding agents is an optional way to improve production speed and quality, not a reason to make KaiYou or the computer unresponsive; run sequentially when concurrency would harm either.
