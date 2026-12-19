"""Logical worker roles; these definitions do not launch agents or models."""

from dataclasses import dataclass
from enum import Enum


class AgentRole(str, Enum):
    SUPERVISOR = "supervisor"
    RESEARCH = "research"
    LEARNING = "learning"
    DEVELOPER = "developer"
    CREATIVE = "creative"
    OPTIMIZATION = "optimization"
    REPAIR = "repair"
    TESTING = "testing"
    DEPLOYMENT = "deployment"


@dataclass(frozen=True)
class RoleSpec:
    role: AgentRole
    purpose: str


DEFAULT_ROLE_SPECS = (
    RoleSpec(AgentRole.SUPERVISOR, "Coordinate work, dependencies, budgets, and review."),
    RoleSpec(AgentRole.RESEARCH, "Acquire and summarize relevant knowledge with provenance."),
    RoleSpec(AgentRole.LEARNING, "Evaluate outcomes and propose validated learning updates."),
    RoleSpec(AgentRole.DEVELOPER, "Develop code and application features."),
    RoleSpec(AgentRole.CREATIVE, "Create and integrate game, asset, and media work."),
    RoleSpec(AgentRole.OPTIMIZATION, "Measure and improve resource use and performance."),
    RoleSpec(AgentRole.REPAIR, "Diagnose faults and prepare bounded, reversible repairs."),
    RoleSpec(AgentRole.TESTING, "Validate outputs independently and report evidence."),
    RoleSpec(AgentRole.DEPLOYMENT, "Prepare, verify, and publish approved builds."),
)
