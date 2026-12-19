"""Supervisor contract only; scheduling and task orchestration are future work."""

from typing import Protocol

from .contracts import AgentPlan, TaskSnapshot


class RuntimeSupervisor(Protocol):
    def submit(self, plan: AgentPlan) -> str:
        """Accept a bounded plan, including any user-selected additional roles."""
        ...

    def cancel(self, task_id: str) -> bool:
        """Request cancellation of active or queued work."""
        ...

    def snapshot(self, task_id: str) -> TaskSnapshot:
        """Return persisted task status and evidence."""
        ...
