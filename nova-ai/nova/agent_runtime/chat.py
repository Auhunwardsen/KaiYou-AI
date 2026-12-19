"""Foreground chat controls for a profile's bounded, read-only agent plans."""
from pathlib import Path
import threading
import uuid

from . import AgentPlan, AgentRole, AgentSupervisor, AgentTask, LLMAgentExecutor
from . import LocalModelPool, PlanError, ReadOnlyGateway, TaskBudget, TaskStore

HELP = ("Use /team run research,testing | question to queue two reviews and a synthesis. "
        "Use /team status [id] to read results or /team cancel <id> to stop a plan. "
        "Roles: " + ", ".join(r.value for r in AgentRole if r != AgentRole.SUPERVISOR) +
        ". Plans are saved in this profile. Agents can consult local Knowledge. They cannot change files.")


class Team:
    def __init__(self, brain):
        self.brain = brain
        self.pool = LocalModelPool(brain.llm)
        self.lock = threading.Lock()
        self.runtime = None
        self.closed = False

    def close(self):
        with self.lock:
            self.closed = True
            if self.runtime:
                self.runtime.shutdown()

    def command(self, args):
        action, _, rest = args.strip().partition(" ")
        if action not in ("run", "status", "cancel"):
            return HELP
        with self.lock:
            if self.closed:
                return "The agent supervisor is shutting down."
            if not self.runtime:
                path = Path(self.brain.store.path).with_name("agent_tasks.json")
                self.runtime = AgentSupervisor(LLMAgentExecutor(), self.pool,
                    gateway=ReadOnlyGateway(self.brain), store=TaskStore(str(path)), max_parallel=4)
            runtime = self.runtime
            if action == "run":
                return self._run(runtime, rest)
            pid = rest.strip()
            if action == "cancel":
                if not pid:
                    return HELP
                return "Cancellation requested." if runtime.cancel(pid) else "No active plan with that ID."
            if not pid:
                pid = runtime.latest_plan()
            if not pid:
                return "No team plans yet. " + HELP
            rows = [runtime.describe(tid) for tid in runtime.store.plan_task_ids(pid)]
            if not rows:
                return "Unknown plan ID."
            lines = [f"Plan {pid}"]
            for row in rows:
                result = row["result"] or {}
                note = result.get("summary") or row.get("waiting") or ""
                lines.append(f"**{row['role']}** · {row['status']}\n{note[:2500]}")
            if runtime.store.write_error:
                lines.append("Could not save this plan. Check profile permissions and free space.")
            return "\n\n".join(lines)

    def _run(self, runtime, rest):
        names, sep, objective = rest.partition("|")
        objective = objective.strip()
        if not sep or not objective or len(objective) > 4000:
            return HELP + " Use a question of up to 4,000 characters."
        try:
            roles = [AgentRole(n.strip().lower()) for n in names.split(",")]
        except ValueError:
            return HELP
        if AgentRole.SUPERVISOR in roles or len(set(roles)) != len(roles):
            return "Choose distinct roles. The supervisor is added automatically."
        pid = uuid.uuid4().hex[:12]
        budget = TaskBudget(max_model_calls=3, max_tool_calls=2, max_context_tokens=8192,
                            timeout_seconds=180, max_parallel_agents=4)
        tasks = [AgentTask(f"{pid}-{role.value}", objective, role,
                           permitted_capabilities=frozenset({"search_knowledge"})) for role in roles]
        if len(tasks) > 1:
            tasks.append(AgentTask(f"{pid}-summary", "Synthesize the reviews for this question: " + objective,
                                   AgentRole.SUPERVISOR, dependencies=tuple(t.task_id for t in tasks)))
        try:
            runtime.submit(AgentPlan(pid, objective, tuple(tasks), budget=budget))
        except PlanError as exc:
            return f"Could not queue plan. {exc}"
        self.brain.log_activity("Team", f"Queued {len(tasks)} tasks for plan {pid}")
        return f"Queued {len(tasks)} tasks. Read results with /team status {pid} or stop with /team cancel {pid}."
