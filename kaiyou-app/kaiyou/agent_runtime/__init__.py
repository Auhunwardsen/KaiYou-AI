"""KaiYou local agent runtime: contracts plus a supervisor core.

The /team command starts work on demand through the profile service.
See docs/AGENT_RUNTIME.md for what works.
"""

from .contracts import (
    AgentPlan,
    AgentResult,
    AgentTask,
    ContextKind,
    ContextReference,
    SharedContext,
    TaskBudget,
    TaskOutcome,
    TaskSnapshot,
    TaskStatus,
)
from .engine import AgentSupervisor
from .gateway import CapabilityBlocked, ReadOnlyGateway
from .llm_executor import LLMAgentExecutor
from .neural import context_refs, recall_recent, recall_task, remember_task, shared_memory
from .pool import LocalModelPool
from .registry import AgentRoleRegistry
from .roles import AgentRole, RoleSpec
from .services import current_services
from .state import TaskStore
from .validation import PlanError, validate_plan

__all__ = [
    "context_refs",
    "recall_recent",
    "recall_task",
    "remember_task",
    "shared_memory",
    "AgentSupervisor",
    "CapabilityBlocked",
    "LLMAgentExecutor",
    "LocalModelPool",
    "PlanError",
    "ReadOnlyGateway",
    "TaskStore",
    "current_services",
    "validate_plan",
    "AgentPlan",
    "AgentResult",
    "AgentRole",
    "AgentRoleRegistry",
    "AgentTask",
    "ContextKind",
    "ContextReference",
    "RoleSpec",
    "SharedContext",
    "TaskBudget",
    "TaskOutcome",
    "TaskSnapshot",
    "TaskStatus",
]
