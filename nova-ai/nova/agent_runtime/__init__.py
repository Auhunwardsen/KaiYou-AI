"""KaiYou local agent runtime: contracts plus a supervisor core.

Nothing here is wired into the GUI, chat, idle loop or commands; nothing starts by itself.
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
from .pool import LocalModelPool
from .registry import AgentRoleRegistry
from .roles import AgentRole, RoleSpec
from .services import current_services
from .state import TaskStore
from .validation import PlanError, validate_plan

__all__ = [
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
