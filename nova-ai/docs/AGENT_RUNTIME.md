# KaiYou runtime-agent scaffold

This is a structure-only foundation for KaiYou's own locally operated agents. It is separate from ChatGPT/Copilot development agents and does not add autonomous behavior to the application.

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
| `nova/agent_runtime/supervisor.py` | Future submit/cancel/snapshot interface |

The eight worker roles are Research, Learning, Developer, Creative, Optimization, Repair, Testing, and Deployment. KaiYou remains the primary intelligence and supervisor role. These are logical roles, not separate resident models.

`AgentPlan.additional_roles` is the contract for adding logical agents to a task. It is not connected to the UI or executed yet. The future planner should only split work that can proceed independently, then cap actual concurrency by hardware and foreground load; the plan's requested parallelism is a ceiling, not a promise.

## Not implemented

There is no task planner, DAG scheduler, dynamic agent creation, model lease/pool implementation, concurrent execution, permission enforcement for agent tasks, inter-agent messaging, independent review loop, persistence/resume implementation, cross-application dispatcher, idle-worker cleanup, foreground responsiveness controls, or workflow-learning loop. No existing chat, background job, study, repair, or application path is wired to this scaffold.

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
