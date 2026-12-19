"""Interfaces for future agent execution, shared models, and app capabilities."""

from contextlib import AbstractContextManager
from typing import Mapping, Protocol, TypeVar

from .contracts import AgentResult, AgentTask, SharedContext
from .roles import AgentRole


class AgentExecutor(Protocol):
    def execute(self, task: AgentTask, context: SharedContext) -> AgentResult:
        """Run one bounded task; no implementation is wired in yet."""
        ...


ModelT = TypeVar("ModelT")


class SharedModelPool(Protocol[ModelT]):
    def acquire(self, task_id: str, role: AgentRole) -> AbstractContextManager[ModelT]:
        """Lease a reusable local model session and release it when work ends."""
        ...


class CapabilityGateway(Protocol):
    def invoke(
        self,
        task: AgentTask,
        capability: str,
        arguments: Mapping[str, object],
    ) -> object:
        """Route one explicitly permitted app capability; not implemented yet."""
        ...
