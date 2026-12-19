"""Planning contracts for KaiYou's future local agent runtime.

This package currently defines structure only. It does not create workers,
dispatch tasks, call models, or execute application capabilities.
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
from .registry import AgentRoleRegistry
from .roles import AgentRole, RoleSpec

__all__ = [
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
