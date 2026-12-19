"""Data contracts for bounded agent tasks and shared context references."""

from dataclasses import dataclass, field
from enum import Enum

from .roles import AgentRole


class ContextKind(str, Enum):
    MEMORY = "memory"
    KNOWLEDGE = "knowledge"
    PROJECT = "project"
    ASSET = "asset"
    APPLICATION = "application"


@dataclass(frozen=True)
class ContextReference:
    """A pointer to shared data; task messages carry references, not copied stores."""

    kind: ContextKind
    identifier: str
    provenance: str | None = None
    digest: str | None = None


@dataclass(frozen=True)
class SharedContext:
    references: tuple[ContextReference, ...] = ()


@dataclass(frozen=True)
class TaskBudget:
    """Limits a future runtime must require before launching work.

    Unset values are deliberately not interpreted as unlimited; a runtime must
    validate and bound them before execution is implemented.
    """

    max_model_calls: int | None = None
    max_tool_calls: int | None = None
    max_context_tokens: int | None = None
    timeout_seconds: float | None = None
    max_parallel_agents: int = 1
    max_cpu_percent: int | None = None
    max_ram_mb: int | None = None
    max_vram_mb: int | None = None


class TaskStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskOutcome(str, Enum):
    COMPLETED = "completed"
    BLOCKED = "blocked"
    FAILED = "failed"
    CANCELLED = "cancelled"


@dataclass(frozen=True)
class AgentTask:
    task_id: str
    objective: str
    role: AgentRole
    dependencies: tuple[str, ...] = ()
    context: SharedContext = field(default_factory=SharedContext)
    permitted_capabilities: frozenset[str] = frozenset()
    budget: TaskBudget = field(default_factory=TaskBudget)
    parent_task_id: str | None = None


@dataclass(frozen=True)
class AgentPlan:
    plan_id: str
    objective: str
    tasks: tuple[AgentTask, ...] = ()
    additional_roles: tuple[AgentRole, ...] = ()
    budget: TaskBudget = field(default_factory=TaskBudget)


@dataclass(frozen=True)
class AgentResult:
    task_id: str
    outcome: TaskOutcome
    summary: str
    evidence: tuple[ContextReference, ...] = ()
    escalation_reason: str | None = None


@dataclass(frozen=True)
class TaskSnapshot:
    task_id: str
    status: TaskStatus
    result: AgentResult | None = None
